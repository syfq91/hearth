"""Administrator controls, system diagnostics, and audit logs."""

import asyncio
import logging
import os
import platform
import resource
import shutil
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, cast

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.api.v1.jobs import JobResponse, cancel_job
from app.core.deps import RequireAdmin, SettingsDep
from app.core.errors import ForbiddenError, NotFoundError, PayloadTooLargeError, ValidationError
from app.core.logging import get_recent_logs
from app.db.base import utcnow
from app.db.models import AuditLog, Job, Library, MediaFile, MediaItem, User
from app.db.session import SessionDep
from app.services.audit import record_audit
from app.services.backup import create_backup, restore_backup
from app.services.media.titles import sort_title
from app.services.playback_sessions import (
    PlaybackSessionState,
    PlayMethod,
    get_playback_session_registry,
)
from app.services.runtime_settings import (
    apply_runtime_settings,
    save_runtime_settings,
)
from app.services.scanner.jobs import enqueue_metadata_refresh, enqueue_scan
from app.services.transcode.capabilities import (
    ServerTranscodeCapabilities,
    probe_transcode_capabilities,
)
from app.services.transcode.session import get_session_manager

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["admin"])


class AuditEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    actor_id: str | None
    action: str
    target_type: str | None
    target_id: str | None
    details: dict[str, Any]
    created_at: datetime

    @classmethod
    def from_row(cls, row: AuditLog) -> "AuditEntry":
        return cls(
            id=row.id,
            actor_id=row.actor_id,
            action=row.action,
            target_type=row.target_type,
            target_id=row.target_id,
            details=row.details,
            created_at=row.created_at,
        )


class ActiveSessionResponse(BaseModel):
    """An active playback session enriched with user, media, device, and transcode info."""

    model_config = ConfigDict(extra="forbid")

    session_key: str
    user_id: str
    username: str
    item_id: str
    library_id: str
    item_type: str
    title: str
    subtitle: str | None = None
    image_id: str | None = None
    position_ms: int
    duration_ms: int | None = None
    state: PlaybackSessionState
    play_method: PlayMethod
    device_id: str
    device_name: str
    client_name: str
    started_at: datetime
    last_activity_at: datetime
    transcode_session_id: str | None = None
    transcode_mode: str | None = None
    is_hardware: bool = False
    fps: float | None = None
    speed: str | None = None


class TranscodeSessionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    user_id: str
    item_id: str
    file_id: str
    mode: str
    is_hardware: bool
    hwaccel: str
    fps: float | None = None
    speed: str | None = None
    frame: int | None = None
    uptime_seconds: float
    created_at: datetime
    last_activity_at: datetime
    cmd: list[str] = Field(default_factory=list)


class TranscodeLogsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str
    lines: list[str]


class UnmatchedItemResponse(BaseModel):
    """An item needing provider matching or with a match error."""

    model_config = ConfigDict(extra="forbid")

    id: str
    library_id: str
    type: str
    title: str
    year: int | None = None
    match_state: str
    match_attempts: int
    match_error: str | None = None
    added_at: datetime
    file_paths: list[str] = Field(default_factory=list)


class MissingFileResponse(BaseModel):
    """A file the scanner soft-deleted because it vanished from disk."""

    model_config = ConfigDict(extra="forbid")

    id: str
    path: str
    missing_since: datetime
    item_id: str
    item_title: str
    item_type: str
    library_id: str
    library_name: str | None = None


class MissingFilePage(BaseModel):
    """A page of soft-deleted files for the admin catalog view."""

    model_config = ConfigDict(extra="forbid")

    items: list[MissingFileResponse]
    total: int
    limit: int
    offset: int


def unmatched_file_paths(item: MediaItem) -> list[str]:
    """Full paths of the files that make up an unmatched item.

    Movies, artists, albums and episodes own their files directly. A series or
    season does not, so fall back to the paths of its child episodes (including
    multi-episode files referenced through ``Episode.file``).
    """
    paths = {media_file.path for media_file in item.files}
    if not paths:
        series = item.series
        if series is not None:
            episodes = series.episodes
        else:
            season = item.season
            episodes = season.episodes if season is not None else []
        for episode in episodes:
            paths.update(media_file.path for media_file in episode.item.files)
            if episode.file is not None:
                paths.add(episode.file.path)
    return sorted(paths)


def unmatched_response(item: MediaItem) -> UnmatchedItemResponse:
    """Build the admin response for one unmatched/pending item."""
    return UnmatchedItemResponse(
        id=item.id,
        library_id=item.library_id,
        type=item.type,
        title=item.title,
        year=item.year,
        match_state=item.match_state,
        match_attempts=item.match_attempts,
        match_error=item.match_error,
        added_at=item.added_at,
        file_paths=unmatched_file_paths(item),
    )


class RematchRequest(BaseModel):
    """Force rematching with optional manual metadata hints."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = None
    year: int | None = None
    provider_id: str | None = None


class DiskUsage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_bytes: int
    used_bytes: int
    free_bytes: int


class AdminSystemInfoResponse(BaseModel):
    """Host environment, resource metrics, and storage diagnostics."""

    model_config = ConfigDict(extra="forbid")

    os_platform: str
    os_release: str
    python_version: str
    sqlite_version: str
    pid: int
    memory_rss_bytes: int
    cpu_count: int
    media_disk: DiskUsage
    data_disk: DiskUsage
    transcode_disk: DiskUsage
    transcode_capabilities: ServerTranscodeCapabilities


class LogEntryResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    timestamp: str
    level: str
    logger: str
    message: str
    request_id: str | None = None
    exception: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class TranscodeSettingsResponse(BaseModel):
    """Active runtime transcode and trickplay parameters."""

    model_config = ConfigDict(extra="forbid")

    force_software: bool
    transcode_complex_subtitles: bool
    max_hw_sessions: int
    max_sw_sessions: int
    idle_timeout_seconds: float
    segment_duration_seconds: int
    audio_bitrate_kbps: int
    trickplay_enabled: bool
    trickplay_interval_seconds: int
    trickplay_max_frames: int
    trickplay_disk_budget_mb: int


class UpdateTranscodeSettingsRequest(BaseModel):
    """Update runtime transcode and trickplay settings."""

    model_config = ConfigDict(extra="forbid")

    force_software: bool | None = None
    transcode_complex_subtitles: bool | None = None
    max_hw_sessions: int | None = Field(default=None, ge=1, le=32)
    max_sw_sessions: int | None = Field(default=None, ge=1, le=32)
    idle_timeout_seconds: float | None = Field(default=None, ge=10.0, le=600.0)
    audio_bitrate_kbps: int | None = Field(default=None, ge=64, le=512)
    trickplay_enabled: bool | None = None
    trickplay_interval_seconds: int | None = Field(default=None, ge=1, le=120)
    trickplay_max_frames: int | None = Field(default=None, ge=1, le=1000)
    trickplay_disk_budget_mb: int | None = Field(default=None, ge=16, le=8192)


class AdminRestoreResponse(BaseModel):
    """Response returned after restoring a database snapshot."""

    model_config = ConfigDict(extra="forbid")

    status: str
    schema_version: str
    created_at: str
    hearth_version: str


class TranscodeStopResponse(BaseModel):
    """Response returned after terminating an active transcode session."""

    model_config = ConfigDict(extra="forbid")

    status: str
    session_id: str


class ScannerSettingsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scan_interval_hours: float
    scan_scheduler_enabled: bool
    scan_watch_enabled: bool
    scan_missing_grace_hours: float
    scan_mass_delete_threshold: float


class UpdateScannerSettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scan_interval_hours: float | None = Field(
        default=None,
        gt=0,
        le=720,
        description="Scan interval in hours",
    )
    scan_scheduler_enabled: bool | None = None
    scan_watch_enabled: bool | None = None
    scan_missing_grace_hours: float | None = Field(default=None, ge=0, le=720)
    scan_mass_delete_threshold: float | None = Field(default=None, ge=0, le=1)


class GeneralSettingsResponse(BaseModel):
    """Active runtime general and metadata settings."""

    model_config = ConfigDict(extra="forbid")

    watched_threshold: float
    metadata_match_threshold: float
    listenbrainz_enabled: bool
    music_genre_source: Literal["provider", "file", "prefer_file"]


class UpdateGeneralSettingsRequest(BaseModel):
    """Update runtime general and metadata settings."""

    model_config = ConfigDict(extra="forbid")

    watched_threshold: float | None = Field(default=None, ge=0.5, le=1.0)
    metadata_match_threshold: float | None = Field(default=None, ge=0.1, le=1.0)
    listenbrainz_enabled: bool | None = None
    music_genre_source: Literal["provider", "file", "prefer_file"] | None = None


@router.get("/audit", response_model=list[AuditEntry])
async def list_audit(
    _actor: RequireAdmin,
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=200),
    action: str | None = Query(default=None, max_length=64),
) -> list[AuditEntry]:
    """Return the most recent administrative actions, newest first."""
    query = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    if action is not None:
        query = query.where(AuditLog.action == action)
    rows = (await session.scalars(query)).all()
    return [AuditEntry.from_row(row) for row in rows]


# ------------------------------------------------------------- library scan controls


@router.post(
    "/libraries/{library_id}/scan",
    response_model=JobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def scan_single_library(
    library_id: str,
    actor: RequireAdmin,
    session: SessionDep,
) -> JobResponse:
    """Trigger an immediate scan of a specific library."""
    library = await session.get(Library, library_id)
    if library is None:
        raise NotFoundError("Library not found", code="library_not_found")

    job, created = await enqueue_scan(session, library.id)
    if created:
        record_audit(
            session,
            actor_id=actor.id,
            action="library.scan",
            target_type="library",
            target_id=library.id,
            details={"name": library.name, "job_id": job.id},
        )
    await session.commit()
    return JobResponse.from_row(job)


@router.post(
    "/libraries/scan",
    response_model=list[JobResponse],
    status_code=status.HTTP_202_ACCEPTED,
)
async def scan_all_libraries(
    actor: RequireAdmin,
    session: SessionDep,
) -> list[JobResponse]:
    """Trigger an immediate scan across all libraries."""
    libraries = list((await session.scalars(select(Library))).all())
    job_responses: list[JobResponse] = []

    for library in libraries:
        job, created = await enqueue_scan(session, library.id)
        if created:
            record_audit(
                session,
                actor_id=actor.id,
                action="library.scan",
                target_type="library",
                target_id=library.id,
                details={"name": library.name, "job_id": job.id},
            )
        job_responses.append(JobResponse.from_row(job))

    await session.commit()
    return job_responses


@router.post(
    "/libraries/{library_id}/refresh-metadata",
    response_model=JobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def refresh_single_library_metadata(
    library_id: str,
    actor: RequireAdmin,
    session: SessionDep,
) -> JobResponse:
    """Queue a forced metadata and artwork refresh for a specific library."""
    library = await session.get(Library, library_id)
    if library is None:
        raise NotFoundError("Library not found", code="library_not_found")

    job, created = await enqueue_metadata_refresh(session, library.id)
    if created:
        record_audit(
            session,
            actor_id=actor.id,
            action="library.refresh_metadata",
            target_type="library",
            target_id=library.id,
            details={"name": library.name, "job_id": job.id},
        )
    await session.commit()
    return JobResponse.from_row(job)


@router.post(
    "/libraries/refresh-metadata",
    response_model=list[JobResponse],
    status_code=status.HTTP_202_ACCEPTED,
)
async def refresh_all_libraries_metadata(
    actor: RequireAdmin,
    session: SessionDep,
) -> list[JobResponse]:
    """Queue a forced metadata and artwork refresh across all libraries."""
    libraries = list((await session.scalars(select(Library))).all())
    job_responses: list[JobResponse] = []

    for library in libraries:
        job, created = await enqueue_metadata_refresh(session, library.id)
        if created:
            record_audit(
                session,
                actor_id=actor.id,
                action="library.refresh_metadata",
                target_type="library",
                target_id=library.id,
                details={"name": library.name, "job_id": job.id},
            )
        job_responses.append(JobResponse.from_row(job))

    await session.commit()
    return job_responses


def _scanner_settings_response(settings: SettingsDep) -> ScannerSettingsResponse:
    return ScannerSettingsResponse(
        scan_interval_hours=settings.scan_interval_hours,
        scan_scheduler_enabled=settings.scan_scheduler_enabled,
        scan_watch_enabled=settings.scan_watch_enabled,
        scan_missing_grace_hours=settings.scan_missing_grace_hours,
        scan_mass_delete_threshold=settings.scan_mass_delete_threshold,
    )


@router.get("/scanner/settings", response_model=ScannerSettingsResponse)
async def get_scanner_settings(
    _actor: RequireAdmin,
    settings: SettingsDep,
    session: SessionDep,
) -> ScannerSettingsResponse:
    """Return runtime scanner settings."""
    await apply_runtime_settings(settings, session)
    return _scanner_settings_response(settings)


@router.put("/scanner/settings", response_model=ScannerSettingsResponse)
async def update_scanner_settings(
    body: UpdateScannerSettingsRequest,
    actor: RequireAdmin,
    settings: SettingsDep,
    session: SessionDep,
) -> ScannerSettingsResponse:
    """Update runtime scanner settings and persist to database."""
    updates = body.model_dump(exclude_none=True)
    await save_runtime_settings(settings, session, updates)
    record_audit(
        session,
        actor_id=actor.id,
        action="scanner.settings_updated",
        target_type="system",
        target_id="scanner",
        details=updates,
    )
    await session.commit()
    return _scanner_settings_response(settings)


def _general_settings_response(settings: SettingsDep) -> GeneralSettingsResponse:
    return GeneralSettingsResponse(
        watched_threshold=settings.watched_threshold,
        metadata_match_threshold=settings.metadata_match_threshold,
        listenbrainz_enabled=settings.listenbrainz_enabled,
        music_genre_source=settings.music_genre_source,
    )


@router.get("/settings", response_model=GeneralSettingsResponse)
async def get_general_settings(
    _actor: RequireAdmin,
    settings: SettingsDep,
    session: SessionDep,
) -> GeneralSettingsResponse:
    """Return runtime general and metadata settings."""
    await apply_runtime_settings(settings, session)
    return _general_settings_response(settings)


@router.put("/settings", response_model=GeneralSettingsResponse)
async def update_general_settings(
    body: UpdateGeneralSettingsRequest,
    actor: RequireAdmin,
    settings: SettingsDep,
    session: SessionDep,
) -> GeneralSettingsResponse:
    """Update runtime general and metadata settings and persist to database."""
    updates = body.model_dump(exclude_none=True)
    await save_runtime_settings(settings, session, updates)
    record_audit(
        session,
        actor_id=actor.id,
        action="system.settings_updated",
        target_type="system",
        target_id="general",
        details=updates,
    )
    await session.commit()
    return _general_settings_response(settings)


# ------------------------------------------------------------- unmatched queue & rematch


@router.get("/unmatched", response_model=list[UnmatchedItemResponse])
async def list_unmatched_items(
    _actor: RequireAdmin,
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[UnmatchedItemResponse]:
    """List media items pending match or with match errors."""
    query = (
        select(MediaItem)
        .where(MediaItem.match_state.in_(("unmatched", "pending")))
        .order_by(MediaItem.added_at.desc())
        .limit(limit)
    )
    items = list((await session.scalars(query)).all())
    return [unmatched_response(item) for item in items]


@router.get("/missing-files", response_model=MissingFilePage)
async def list_missing_files(
    _actor: RequireAdmin,
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> MissingFilePage:
    """List files the scanner marked missing, newest first.

    Soft-deleted files stay in the catalog until the grace period expires and a
    later scan removes them. This view lets an admin inspect what is pending
    removal without exposing those items to regular users.
    """
    total = int(
        (
            await session.scalar(
                select(func.count())
                .select_from(MediaFile)
                .where(MediaFile.missing_since.is_not(None))
            )
        )
        or 0
    )
    rows = (
        await session.execute(
            select(MediaFile, MediaItem, Library.name)
            .join(MediaItem, MediaItem.id == MediaFile.item_id)
            .outerjoin(Library, Library.id == MediaItem.library_id)
            .where(MediaFile.missing_since.is_not(None))
            .order_by(MediaFile.missing_since.desc(), MediaFile.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return MissingFilePage(
        items=[
            MissingFileResponse(
                id=media_file.id,
                path=media_file.path,
                missing_since=cast(datetime, media_file.missing_since),
                item_id=item.id,
                item_title=item.title,
                item_type=item.type,
                library_id=item.library_id,
                library_name=library_name,
            )
            for media_file, item, library_name in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/items/{item_id}/rematch", response_model=UnmatchedItemResponse)
async def rematch_item(
    item_id: str,
    body: RematchRequest,
    actor: RequireAdmin,
    session: SessionDep,
) -> UnmatchedItemResponse:
    """Reset item match state with optional manual hints to force immediate matching."""
    item = await session.get(MediaItem, item_id)
    if item is None:
        raise NotFoundError("Item not found", code="item_not_found")

    if body.title is not None:
        clean = body.title.strip()
        if clean:
            item.title = clean
            item.sort_title = sort_title(clean)
    if body.year is not None:
        item.year = body.year
    if body.provider_id is not None:
        clean_pid = body.provider_id.strip()
        provider_ids = dict(item.provider_ids or {})
        provider_ids["tmdb"] = clean_pid
        item.provider_ids = provider_ids

    now = utcnow()
    item.match_state = "pending"
    item.match_attempts = 0
    item.match_error = None
    item.next_match_at = now
    item.updated_at = now

    record_audit(
        session,
        actor_id=actor.id,
        action="item.rematch",
        target_type="item",
        target_id=item.id,
        details={"title": item.title, "hints": body.model_dump(exclude_none=True)},
    )
    await session.commit()

    return unmatched_response(item)


# ------------------------------------------------------------- jobs & diagnostics


@router.get("/jobs", response_model=list[JobResponse])
async def list_admin_jobs(
    _actor: RequireAdmin,
    session: SessionDep,
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[JobResponse]:
    """List background jobs with status filter."""
    query = select(Job).order_by(Job.created_at.desc()).limit(limit)
    if status_filter:
        query = query.where(Job.status == status_filter)
    rows = (await session.scalars(query)).all()
    return [JobResponse.from_row(job) for job in rows]


@router.post("/jobs/{job_id}/cancel", response_model=JobResponse)
async def cancel_admin_job(
    job_id: str,
    actor: RequireAdmin,
    session: SessionDep,
) -> JobResponse:
    """Request cancellation of an active or pending background job."""
    return await cancel_job(job_id=job_id, actor=actor, session=session)


def _get_disk_usage(path: str | os.PathLike[str]) -> DiskUsage:
    try:
        usage = shutil.disk_usage(path)
        return DiskUsage(
            total_bytes=usage.total,
            used_bytes=usage.used,
            free_bytes=usage.free,
        )
    except Exception:  # noqa: BLE001 - best-effort disk-usage probe degrades to zeroes
        return DiskUsage(total_bytes=0, used_bytes=0, free_bytes=0)


@router.get("/system/info", response_model=AdminSystemInfoResponse)
async def get_admin_system_info(
    _actor: RequireAdmin,
    settings: SettingsDep,
) -> AdminSystemInfoResponse:
    """Comprehensive host environment, memory, disk, and transcoding telemetry."""
    # Process memory
    rss_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    rss_bytes = int(rss_kb * 1024)

    caps = await probe_transcode_capabilities(settings)

    return AdminSystemInfoResponse(
        os_platform=platform.system(),
        os_release=platform.release(),
        python_version=platform.python_version(),
        sqlite_version=sqlite3.sqlite_version,
        pid=os.getpid(),
        memory_rss_bytes=rss_bytes,
        cpu_count=os.cpu_count() or 1,
        media_disk=_get_disk_usage(settings.media_dir),
        data_disk=_get_disk_usage(settings.data_dir),
        transcode_disk=_get_disk_usage(settings.transcode_dir),
        transcode_capabilities=caps,
    )


@router.get("/logs", response_model=list[LogEntryResponse])
async def list_admin_logs(
    _actor: RequireAdmin,
    limit: int = Query(default=100, ge=1, le=500),
    level: str | None = Query(default=None, max_length=16),
    search: str | None = Query(default=None, max_length=128),
    category: str | None = Query(default=None, max_length=32),
) -> list[LogEntryResponse]:
    """Tail recent in-memory log entries in reverse chronological order."""
    entries = get_recent_logs(limit=limit, level=level, search=search, category=category)
    standard_keys = {"timestamp", "level", "logger", "message", "request_id", "exception"}
    return [
        LogEntryResponse(
            timestamp=str(e.get("timestamp", "")),
            level=str(e.get("level", "")),
            logger=str(e.get("logger", "")),
            message=str(e.get("message", "")),
            request_id=e.get("request_id"),
            exception=e.get("exception"),
            extra={k: v for k, v in e.items() if k not in standard_keys and k != "extra"},
        )
        for e in entries
    ]


# ------------------------------------------------------------- transcode settings


def _transcode_settings_response(settings: SettingsDep) -> TranscodeSettingsResponse:
    return TranscodeSettingsResponse(
        force_software=settings.transcode_force_software,
        transcode_complex_subtitles=settings.transcode_complex_subtitles,
        max_hw_sessions=settings.transcode_max_hw_sessions,
        max_sw_sessions=settings.transcode_max_sw_sessions,
        idle_timeout_seconds=settings.transcode_idle_timeout_seconds,
        segment_duration_seconds=settings.transcode_segment_duration_seconds,
        audio_bitrate_kbps=settings.transcode_audio_bitrate_kbps,
        trickplay_enabled=settings.trickplay_enabled,
        trickplay_interval_seconds=settings.trickplay_interval_seconds,
        trickplay_max_frames=settings.trickplay_max_frames,
        trickplay_disk_budget_mb=settings.trickplay_disk_budget_mb,
    )


@router.get("/transcoding/settings", response_model=TranscodeSettingsResponse)
async def get_transcode_settings(
    _actor: RequireAdmin,
    settings: SettingsDep,
    session: SessionDep,
) -> TranscodeSettingsResponse:
    """Return runtime transcoding and trickplay parameters."""
    await apply_runtime_settings(settings, session)
    return _transcode_settings_response(settings)


@router.put("/transcoding/settings", response_model=TranscodeSettingsResponse)
async def update_transcode_settings(
    body: UpdateTranscodeSettingsRequest,
    actor: RequireAdmin,
    request: Request,
    settings: SettingsDep,
    session: SessionDep,
) -> TranscodeSettingsResponse:
    """Update runtime transcoding and trickplay parameters and persist to database."""
    field_map = {
        "force_software": "transcode_force_software",
        "transcode_complex_subtitles": "transcode_complex_subtitles",
        "max_hw_sessions": "transcode_max_hw_sessions",
        "max_sw_sessions": "transcode_max_sw_sessions",
        "idle_timeout_seconds": "transcode_idle_timeout_seconds",
        "audio_bitrate_kbps": "transcode_audio_bitrate_kbps",
    }
    raw_updates = body.model_dump(exclude_none=True)
    updates = {field_map.get(k, k): v for k, v in raw_updates.items()}
    await save_runtime_settings(settings, session, updates)

    record_audit(
        session,
        actor_id=actor.id,
        action="transcoding.settings_updated",
        target_type="system",
        target_id="transcode",
        details=raw_updates,
    )
    await session.commit()

    return _transcode_settings_response(settings)


# ------------------------------------------------------------- transcode diagnostics


@router.get("/transcoding/capabilities")
async def get_transcoding_capabilities(
    _actor: RequireAdmin,
    settings: SettingsDep,
) -> ServerTranscodeCapabilities:
    """Return hardware and software transcoding capabilities."""
    return await probe_transcode_capabilities(settings)


@router.get("/sessions", response_model=list[ActiveSessionResponse])
async def list_active_sessions(
    _actor: RequireAdmin,
    settings: SettingsDep,
) -> list[ActiveSessionResponse]:
    """List currently active playback sessions enriched with transcoding metrics."""
    registry = get_playback_session_registry()
    transcode_manager = get_session_manager(settings)
    sessions = registry.list_active(transcode_manager)
    return [
        ActiveSessionResponse(
            session_key=s.session_key,
            user_id=s.user_id,
            username=s.username,
            item_id=s.item_id,
            library_id=s.library_id,
            item_type=s.item_type,
            title=s.title,
            subtitle=s.subtitle,
            image_id=s.image_id,
            position_ms=s.position_ms,
            duration_ms=s.duration_ms,
            state=s.state,
            play_method=s.play_method,
            device_id=s.device_id,
            device_name=s.device_name,
            client_name=s.client_name,
            started_at=s.started_at,
            last_activity_at=s.last_activity_at,
            transcode_session_id=s.transcode_session_id,
            transcode_mode=s.transcode_mode,
            is_hardware=s.is_hardware,
            fps=s.fps,
            speed=s.speed,
        )
        for s in sessions
    ]


@router.get("/transcoding/sessions", response_model=list[TranscodeSessionResponse])
async def list_transcoding_sessions(
    _actor: RequireAdmin,
    settings: SettingsDep,
) -> list[TranscodeSessionResponse]:
    """List active transcoding sessions with current progress metrics."""
    manager = get_session_manager(settings)
    sessions = manager.list_sessions()
    return [
        TranscodeSessionResponse(
            id=s.id,
            user_id=s.user_id,
            item_id=s.item_id,
            file_id=s.file_id,
            mode=s.plan.mode,
            is_hardware=s.is_hardware,
            hwaccel=s.plan.hwaccel,
            fps=s.fps,
            speed=s.speed,
            frame=s.frame,
            uptime_seconds=s.uptime_seconds,
            created_at=s.created_at,
            last_activity_at=s.last_activity_at,
            cmd=s.cmd,
        )
        for s in sessions
    ]


@router.post(
    "/transcoding/sessions/{session_id}/stop",
    response_model=TranscodeStopResponse,
)
@router.delete(
    "/transcoding/sessions/{session_id}",
    response_model=TranscodeStopResponse,
)
async def stop_transcoding_session(
    session_id: str,
    _actor: RequireAdmin,
    settings: SettingsDep,
) -> TranscodeStopResponse:
    """Stop and terminate an active transcoding session."""
    manager = get_session_manager(settings)
    stopped = await manager.stop_session(session_id)
    if not stopped:
        raise NotFoundError(message="Transcode session not found")
    return TranscodeStopResponse(status="stopped", session_id=session_id)


@router.get("/transcoding/sessions/{session_id}/logs", response_model=TranscodeLogsResponse)
async def get_transcoding_session_logs(
    session_id: str,
    _actor: RequireAdmin,
    settings: SettingsDep,
) -> TranscodeLogsResponse:
    """Return the recent stderr log lines for an active transcoding session."""
    manager = get_session_manager(settings)
    session = manager.get_session(session_id)
    if not session:
        raise NotFoundError(message="Transcode session not found")
    return TranscodeLogsResponse(
        session_id=session.id,
        lines=list(session.stderr_buffer),
    )


# ------------------------------------------------------------- backup & restore


@router.post(
    "/backup",
    response_class=FileResponse,
    responses={
        200: {
            "description": "Gzipped tar archive with the database snapshot",
            "content": {
                "application/gzip": {"schema": {"type": "string", "format": "binary"}},
            },
        },
    },
)
async def create_database_backup(
    actor: RequireAdmin,
    settings: SettingsDep,
    session: SessionDep,
) -> FileResponse:
    """Trigger an online database backup and download the archive."""
    archive_path = await asyncio.to_thread(create_backup, settings)

    record_audit(
        session,
        actor_id=actor.id,
        action="system.backup",
        target_type="system",
        target_id="database",
        details={"path": str(archive_path), "filename": archive_path.name},
    )
    await session.commit()

    return FileResponse(
        path=str(archive_path),
        media_type="application/gzip",
        filename=archive_path.name,
    )


@router.post(
    "/restore",
    response_model=AdminRestoreResponse,
    openapi_extra={
        "requestBody": {
            "required": True,
            "description": "Gzipped tar archive containing database snapshot and metadata.",
            "content": {
                "application/gzip": {
                    "schema": {
                        "type": "string",
                        "format": "binary",
                    }
                },
                "application/octet-stream": {
                    "schema": {
                        "type": "string",
                        "format": "binary",
                    }
                },
            },
        }
    },
)
async def restore_database_backup(
    request: Request,
    actor: RequireAdmin,
    settings: SettingsDep,
    session: SessionDep,
    force: bool = Query(default=False),
) -> AdminRestoreResponse:
    """Restore database from an uploaded tar.gz archive stream."""
    with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as tmp_file:
        tmp_path = Path(tmp_file.name)
        try:
            total_bytes = 0
            async for chunk in request.stream():
                total_bytes += len(chunk)
                if total_bytes > settings.max_request_body_bytes:
                    raise PayloadTooLargeError(
                        "Backup archive exceeds maximum allowed size of "
                        f"{settings.max_request_body_bytes} bytes",
                        details={"max_bytes": settings.max_request_body_bytes},
                    )
                await asyncio.to_thread(tmp_file.write, chunk)
            await asyncio.to_thread(tmp_file.flush)
            metadata = await asyncio.to_thread(
                restore_backup,
                tmp_path,
                settings,
                force=force,
            )
        finally:
            await asyncio.to_thread(tmp_path.unlink, missing_ok=True)

    # The restore may have replaced the users table with a snapshot that does
    # not contain the acting account (for example, restoring an archive from a
    # different installation). Re-resolve the actor against the restored
    # database; when the account no longer exists the audit entry is recorded
    # as a system action with no actor so the foreign key still holds.
    restored_actor = await session.get(User, actor.id, populate_existing=True)

    record_audit(
        session,
        actor_id=restored_actor.id if restored_actor is not None else None,
        action="system.restore",
        target_type="system",
        target_id="database",
        details={
            "schema_version": metadata.get("schema_version"),
            "hearth_version": metadata.get("hearth_version"),
        },
    )
    await session.commit()

    return AdminRestoreResponse(
        status="restored",
        schema_version=str(metadata.get("schema_version", "unknown")),
        created_at=str(metadata.get("created_at", "")),
        hearth_version=str(metadata.get("hearth_version", "")),
    )


class FilesystemEntry(BaseModel):
    name: str
    path: str
    has_children: bool = False


class FilesystemBrowseResponse(BaseModel):
    current_path: str
    parent_path: str | None = None
    entries: list[FilesystemEntry] = Field(default_factory=list)


def _scan_filesystem_dir(media_root: Path, raw_path: str | None) -> FilesystemBrowseResponse:
    resolved_root = media_root.resolve()
    if not resolved_root.exists():
        return FilesystemBrowseResponse(
            current_path=str(resolved_root), parent_path=None, entries=[]
        )

    if raw_path is None or not raw_path.strip():
        target = resolved_root
    else:
        candidate = Path(raw_path.strip())
        target = (
            (resolved_root / candidate).resolve()
            if not candidate.is_absolute()
            else candidate.resolve()
        )

    if not target.is_relative_to(resolved_root):
        raise ValidationError(
            f"Path is outside the media directory {resolved_root}: {raw_path}",
            code="path_outside_media",
            details={"path": raw_path},
        )

    if not target.exists():
        raise NotFoundError("Directory not found", code="directory_not_found")

    if not target.is_dir():
        raise ValidationError(
            f"Path is not a directory: {raw_path}",
            code="not_a_directory",
            details={"path": raw_path},
        )

    parent_path: str | None = None
    if target != resolved_root:
        parent = target.parent.resolve()
        if parent.is_relative_to(resolved_root):
            parent_path = str(parent)

    entries: list[FilesystemEntry] = []
    try:
        for item in target.iterdir():
            if item.name.startswith("."):
                continue
            try:
                if not item.is_dir():
                    continue
                resolved_item = item.resolve()
                if not resolved_item.is_relative_to(resolved_root):
                    continue
                has_children = False
                try:
                    for child in resolved_item.iterdir():
                        if not child.name.startswith(".") and child.is_dir():
                            has_children = True
                            break
                except (OSError, PermissionError):
                    pass

                entries.append(
                    FilesystemEntry(
                        name=item.name,
                        path=str(resolved_item),
                        has_children=has_children,
                    )
                )
            except (OSError, PermissionError):
                continue
    except (OSError, PermissionError) as exc:
        logger.warning(
            "Filesystem browse permission denied",
            extra={"path": str(target), "error": str(exc)},
        )
        raise ForbiddenError("Directory is not accessible", code="permission_denied") from exc

    entries.sort(key=lambda e: e.name.lower())
    return FilesystemBrowseResponse(
        current_path=str(target),
        parent_path=parent_path,
        entries=entries,
    )


@router.get("/filesystem", response_model=FilesystemBrowseResponse)
async def browse_filesystem(
    _actor: RequireAdmin,
    settings: SettingsDep,
    path: str | None = None,
) -> FilesystemBrowseResponse:
    """Browse server directories within the configured media mount for library folder selection."""
    return await asyncio.to_thread(_scan_filesystem_dir, settings.media_dir, path)
