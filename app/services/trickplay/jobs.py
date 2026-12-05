"""Lazy, bounded trickplay sprite generation job."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Job, LibraryPath, MediaFile, MediaItem
from app.services.jobs.types import JobCancelled, JobContext
from app.services.libraries import path_is_within_roots
from app.services.trickplay.sprites import (
    frame_count,
    is_within,
    sprite_dir,
    sprite_rows,
)

logger = logging.getLogger("hearth.trickplay.jobs")

TRICKPLAY_JOB_TYPE = "trickplay.generate"
_GENERATION_TIMEOUT_SECONDS = 120

_SEMAPHORES: dict[int, asyncio.Semaphore] = {}


def _semaphore(limit: int) -> asyncio.Semaphore:
    semaphore = _SEMAPHORES.get(limit)
    if semaphore is None:
        semaphore = asyncio.Semaphore(limit)
        _SEMAPHORES[limit] = semaphore
    return semaphore


async def enqueue_trickplay(
    session: AsyncSession,
    *,
    file_id: str,
    partial_hash: str | None,
    interval_seconds: int,
) -> tuple[Job, bool]:
    """Queue one sprite job per file/hash/interval; return ``(job, created)``."""
    active = await session.scalars(
        select(Job).where(
            Job.type == TRICKPLAY_JOB_TYPE,
            Job.status.in_(("pending", "running")),
        )
    )
    for existing in active:
        payload = existing.payload or {}
        if (
            payload.get("file_id") == file_id
            and payload.get("partial_hash") == partial_hash
            and payload.get("interval_seconds") == interval_seconds
        ):
            return existing, False

    job = Job(
        type=TRICKPLAY_JOB_TYPE,
        payload={
            "file_id": file_id,
            "partial_hash": partial_hash,
            "interval_seconds": interval_seconds,
        },
    )
    session.add(job)
    await session.flush()
    return job, True


def _directory_size(root: Path) -> int:
    if not root.exists():
        return 0
    return sum(path.stat().st_size for path in root.rglob("*") if path.is_file())


def _publish(temp_dir: Path, target_dir: Path, metadata: dict[str, Any]) -> None:
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    (temp_dir / "meta.json").write_text(json.dumps(metadata), encoding="utf-8")
    if target_dir.exists():
        shutil.rmtree(target_dir)
    os.replace(temp_dir, target_dir)


async def trickplay_generate_job(context: JobContext) -> dict[str, Any]:
    """Generate one sprite sheet and its metadata from a registered media file."""
    payload = context.payload
    file_id = payload.get("file_id")
    if not isinstance(file_id, str) or not file_id:
        raise ValueError("trickplay.generate requires a file_id")
    interval = int(payload.get("interval_seconds", context.settings.trickplay_interval_seconds))
    if interval <= 0:
        raise ValueError("trickplay.generate requires a positive interval")

    settings = context.settings
    async with _semaphore(max(1, settings.trickplay_concurrency)):
        async with context.sessionmaker() as session:
            media_file = await session.get(MediaFile, file_id)
            if media_file is None or media_file.missing_since is not None:
                return {"status": "file_missing", "file_id": file_id}
            if payload.get("partial_hash") not in (None, media_file.partial_hash):
                return {"status": "stale", "file_id": file_id}

            item = await session.get(MediaItem, media_file.item_id)
            if item is None:
                return {"status": "item_missing", "file_id": file_id}
            roots = list(
                await session.scalars(
                    select(LibraryPath.path).where(LibraryPath.library_id == item.library_id)
                )
            )
            source = Path(media_file.path)
            if not path_is_within_roots(source, roots):
                return {"status": "outside_library", "file_id": file_id}

            partial_hash = media_file.partial_hash
            duration_seconds = media_file.duration_seconds or 0.0

        frames = frame_count(
            duration_seconds,
            interval,
            settings.trickplay_max_frames,
        )
        if frames <= 0:
            return {"status": "frame_cap", "file_id": file_id, "frames": frames}

        target = sprite_dir(
            settings.transcode_dir,
            file_id,
            partial_hash,
            interval,
        )
        sprite_root = settings.transcode_dir / "trickplay"
        if not is_within(sprite_root, target):
            return {"status": "invalid_target", "file_id": file_id}
        sprite_path = target / "sprite.jpg"
        meta_path = target / "meta.json"
        if await asyncio.to_thread(sprite_path.is_file) and await asyncio.to_thread(
            meta_path.is_file
        ):
            return {"status": "cached", "file_id": file_id}

        budget_bytes = settings.trickplay_disk_budget_mb * 1024 * 1024
        used = await asyncio.to_thread(_directory_size, sprite_root)
        if used > budget_bytes:
            return {"status": "budget_exceeded", "file_id": file_id, "used_bytes": used}

        columns = max(1, settings.trickplay_columns)
        rows = sprite_rows(frames, columns)
        width = settings.trickplay_frame_width
        height = settings.trickplay_frame_height
        temp_dir = sprite_root / f".tmp-{context.job_id}"
        await asyncio.to_thread(temp_dir.mkdir, parents=True, exist_ok=True)
        output = temp_dir / "sprite.jpg"
        video_filter = (
            f"fps=1/{interval},"
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,"
            f"tile={columns}x{rows}"
        )
        command = [
            settings.ffmpeg_binary,
            "-y",
            "-v",
            "error",
            "-i",
            str(source),
            "-vf",
            video_filter,
            "-frames:v",
            "1",
            "-q:v",
            "5",
            "-update",
            "1",
            str(output),
        ]
        try:
            if await context.is_cancelled():
                raise JobCancelled
            process = await asyncio.create_subprocess_exec(
                *command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                _, stderr = await asyncio.wait_for(
                    process.communicate(), timeout=_GENERATION_TIMEOUT_SECONDS
                )
            except (TimeoutError, asyncio.CancelledError):
                process.kill()
                await process.wait()
                raise
            if await context.is_cancelled():
                raise JobCancelled
            if process.returncode != 0 or not await asyncio.to_thread(output.is_file):
                raise RuntimeError(
                    f"ffmpeg trickplay generation failed: {stderr.decode(errors='replace').strip()}"
                )

            metadata: dict[str, Any] = {
                "interval_seconds": interval,
                "columns": columns,
                "rows": rows,
                "frame_width": width,
                "frame_height": height,
                "count": frames,
                "partial_hash": partial_hash,
            }
            await asyncio.to_thread(_publish, temp_dir, target, metadata)
        finally:
            await asyncio.to_thread(shutil.rmtree, temp_dir, True)
        await context.report_progress(1.0)
        logger.info(
            "trickplay sprite generated",
            extra={"file_id": file_id, "frames": frames, "interval": interval},
        )
        return {"status": "generated", "file_id": file_id, "frames": frames}
