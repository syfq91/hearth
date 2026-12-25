"""Scan job handler and the helper used to enqueue targeted scans."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Job, Library, MediaItem
from app.services.events import publish_event
from app.services.jobs.types import JobCancelled, JobContext
from app.services.metadata.factory import build_metadata_matcher
from app.services.metadata.matching import MetadataMatcher
from app.services.notifications.dispatch import enqueue_notification_events
from app.services.scanner.scanner import LibraryScanner, ScanCancelled

logger = logging.getLogger("hearth.scanner.jobs")

SCAN_JOB_TYPE = "scan.library"
REFRESH_METADATA_JOB_TYPE = "metadata.refresh"
_REFRESHABLE_ITEM_TYPES = ("movie", "series", "artist", "album", "book")


def build_scanner(context: JobContext, matcher: MetadataMatcher) -> LibraryScanner:
    """Build the scanner for a job; overridable in tests."""
    return LibraryScanner(context.settings, context.sessionmaker, matcher=matcher)


async def enqueue_scan(
    session: AsyncSession,
    library_id: str,
    *,
    targets: list[str] | None = None,
) -> tuple[Job, bool]:
    """Queue one scan per library, returning ``(job, created)``.

    If a scan for the library is already pending or running, its job is returned
    with ``created=False``. Callers own the transaction so a manual scan can be
    audited atomically with the job row.
    """
    active = await session.scalars(
        select(Job).where(
            Job.type == SCAN_JOB_TYPE,
            Job.status.in_(("pending", "running")),
        )
    )
    for existing in active:
        if (existing.payload or {}).get("library_id") == library_id:
            return existing, False

    payload: dict[str, Any] = {"library_id": library_id}
    if targets:
        payload["targets"] = sorted({str(target) for target in targets})
    job = Job(type=SCAN_JOB_TYPE, payload=payload)
    session.add(job)
    await session.flush()
    return job, True


async def scan_library_job(context: JobContext) -> dict[str, Any]:
    """Scan one library, optionally limited to watcher-reported targets."""
    library_id = context.payload.get("library_id")
    if not isinstance(library_id, str) or not library_id:
        raise ValueError("scan.library requires a string library_id")

    raw_targets = context.payload.get("targets")
    targets: list[str] | None = None
    if raw_targets is not None:
        if not isinstance(raw_targets, list) or not all(
            isinstance(target, str) for target in raw_targets
        ):
            raise ValueError("scan.library targets must be a list of paths")
        targets = [str(target) for target in raw_targets]

    matcher = build_metadata_matcher(context.settings, context.sessionmaker, context.plugin_manager)
    scanner = build_scanner(context, matcher)
    try:
        stats = await scanner.scan_library(
            library_id,
            targets=targets,
            progress=context.report_progress,
            is_cancelled=context.is_cancelled,
        )
    except ScanCancelled as exc:
        raise JobCancelled from exc
    finally:
        await matcher.close()

    result = stats.to_dict()
    async with context.sessionmaker() as session:
        library_name = await session.scalar(select(Library.name).where(Library.id == library_id))
        await enqueue_notification_events(
            session,
            context.plugin_manager,
            event_type="scan.completed",
            data={
                "job_id": context.job_id,
                "library_id": library_id,
                "library_name": library_name,
                "result": result,
            },
        )
        if stats.added_items > 0 or stats.added > 0:
            await publish_event(
                "media.added",
                {
                    "library_id": library_id,
                    "library_name": library_name,
                    "job_id": context.job_id,
                    "added": stats.added,
                    "added_items": stats.added_items,
                },
                context.plugin_manager,
                session=session,
            )
        if session.new:
            await session.commit()

    logger.info("scan job completed", extra=result)
    return result


async def enqueue_metadata_refresh(
    session: AsyncSession,
    library_id: str,
) -> tuple[Job, bool]:
    """Queue one metadata refresh per library, returning ``(job, created)``.

    If a refresh for the library is already pending or running, its job is
    returned with ``created=False``. Callers own the transaction.
    """
    active = await session.scalars(
        select(Job).where(
            Job.type == REFRESH_METADATA_JOB_TYPE,
            Job.status.in_(("pending", "running")),
        )
    )
    for existing in active:
        if (existing.payload or {}).get("library_id") == library_id:
            return existing, False

    job = Job(type=REFRESH_METADATA_JOB_TYPE, payload={"library_id": library_id})
    session.add(job)
    await session.flush()
    return job, True


async def refresh_metadata_job(context: JobContext) -> dict[str, Any]:
    """Force-refresh metadata and artwork for all items in one library."""
    library_id = context.payload.get("library_id")
    if not isinstance(library_id, str) or not library_id:
        raise ValueError("metadata.refresh requires a string library_id")

    async with context.sessionmaker() as session:
        item_ids = list(
            await session.scalars(
                select(MediaItem.id)
                .where(
                    MediaItem.library_id == library_id,
                    MediaItem.type.in_(_REFRESHABLE_ITEM_TYPES),
                )
                .order_by(MediaItem.added_at.desc(), MediaItem.id.desc())
            )
        )

    total = len(item_ids)
    matched = 0
    unmatched = 0
    images_stored = 0
    errors = 0

    if total == 0:
        await context.report_progress(1.0)
        return {
            "library_id": library_id,
            "total": 0,
            "refreshed": 0,
            "matched": 0,
            "unmatched": 0,
            "images_stored": 0,
            "errors": 0,
        }

    matcher = build_metadata_matcher(context.settings, context.sessionmaker, context.plugin_manager)
    try:
        for index, item_id in enumerate(item_ids, start=1):
            if await context.is_cancelled():
                raise JobCancelled
            try:
                outcome = await matcher.match_item(item_id, force=True)
                images_stored += outcome.images
                if outcome.state == "matched":
                    matched += 1
                elif outcome.state == "unmatched":
                    unmatched += 1
            except Exception:  # noqa: BLE001 - continue refreshing remaining items
                errors += 1
                logger.warning(
                    "metadata refresh failed for item",
                    extra={"library_id": library_id, "item_id": item_id},
                    exc_info=True,
                )
            await context.report_progress(index / total)
    finally:
        await matcher.close()

    result = {
        "library_id": library_id,
        "total": total,
        "refreshed": matched + unmatched + errors,
        "matched": matched,
        "unmatched": unmatched,
        "images_stored": images_stored,
        "errors": errors,
    }
    logger.info("metadata refresh job completed", extra=result)
    return result
