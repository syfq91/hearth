"""Playback progress, watched flags, favorites and ratings for the current user.

The auto-watched decision lives in :mod:`app.services.playback_state`; these
routes only load the item, enforce library access and persist the result.
"""

import asyncio
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.v1.items import (
    SubtitleResponse,
    WatchStateResponse,
    subtitle_responses,
    watch_state_response,
)
from app.core.config import Settings
from app.core.deps import (
    KeysDep,
    PluginManagerDep,
    RequireUser,
    SettingsDep,
    user_can_access_library,
)
from app.core.errors import NotFoundError
from app.core.locks import LoopAwareLock
from app.core.tokens import create_media_token
from app.db.base import utcnow
from app.db.models import (
    Episode,
    LibraryPath,
    MediaFile,
    MediaItem,
    Season,
    Track,
    User,
    UserItemState,
)
from app.db.models import (
    Image as ImageModel,
)
from app.db.session import SessionDep
from app.services.events import publish_event
from app.services.libraries import path_is_within_roots
from app.services.media.attachments import ensure_attachments
from app.services.media.probe import ProbeResult, ProbeStream
from app.services.media.segments import MediaSegmentType, segments_from_chapters
from app.services.playback_sessions import (
    PlaybackSessionState,
    enrich_session,
    get_playback_session_registry,
    parse_user_agent,
)
from app.services.playback_state import chapters_from_streams, resolve_watch_state
from app.services.ratings import is_rating_permitted
from app.services.scrobbling.dispatch import enqueue_watch_events
from app.services.scrobbling.listenbrainz import enqueue_scrobble
from app.services.subtitles import (
    decode_subtitle_id,
    discover_subtitles,
    embedded_subtitle_cache_dir,
    ensure_embedded_subtitles,
    matches_language,
    text_subtitle_tracks,
)
from app.services.transcode.capabilities import (
    ServerTranscodeCapabilities,
    probe_transcode_capabilities,
)
from app.services.transcode.decision import (
    BITMAP_SUBTITLE_CODECS,
    COMPLEX_SUBTITLE_CODECS,
    PlaybackOptions,
    TranscodePlan,
    TranscodeReason,
    UserLimits,
    evaluate_playback_plan,
)
from app.services.transcode.profile import (
    ClientCapabilities,
    QualityLevel,
    detect_preset_from_user_agent,
)
from app.services.transcode.session import get_session_manager
from app.services.trickplay.jobs import enqueue_trickplay
from app.services.trickplay.sprites import frame_count, sprite_dir

router = APIRouter(tags=["playback"])
logger = logging.getLogger("app.api.v1.playback")

PlayState = Literal["playing", "paused", "stopped"]


class ProgressRequest(BaseModel):
    """A playback checkpoint from the client."""

    position_ms: int = Field(ge=0)
    duration_ms: int | None = Field(default=None, gt=0)
    state: PlayState | None = None
    device_id: str | None = Field(default=None, max_length=128)
    device_name: str | None = Field(default=None, max_length=128)
    client_name: str | None = Field(default=None, max_length=128)


class ProgressResponse(WatchStateResponse):
    """The stored watch state plus whether this report finished the item."""

    auto_watched: bool = False
    watched_reason: str | None = None


class WatchedRequest(BaseModel):
    """Mark an item watched or unwatched."""

    watched: bool = True


class FavoriteRequest(BaseModel):
    """Set or clear the favorite flag."""

    favorite: bool = True


PlaybackMode = Literal["direct_play", "remux_hls", "transcode_hls"]


class PlaybackInfoRequest(BaseModel):
    """A playback-info request; omitting it asks for defaults."""

    model_config = ConfigDict(extra="ignore")

    file_id: str | None = Field(default=None, max_length=36)
    capabilities: ClientCapabilities | None = None
    audio_track_index: int | None = None
    subtitle_track_index: int | None = None
    subtitle_id: str | None = Field(default=None, max_length=512)
    start_time_offset_seconds: float = 0.0
    target_max_bitrate: int | None = Field(default=None, gt=0)
    force_burn_in_subtitles: bool = False
    quality: QualityLevel = "auto"


def _log_playback_decision(
    *,
    item_id: str,
    file_id: str,
    user_id: str,
    request_obj: PlaybackInfoRequest,
    user_agent: str | None,
    server_caps: ServerTranscodeCapabilities,
    plan: TranscodePlan,
    url: str,
    session_id: str | None,
) -> None:
    """Log the inputs and result of a negotiation together (report lesson 11).

    The decision engine itself stays pure; observable logging happens here,
    after the plan and the final URL are known.
    """
    raw = request_obj.capabilities
    if raw is not None:
        source = "request"
        preset = raw.preset or detect_preset_from_user_agent(user_agent) or "unknown"
    elif user_agent:
        source = "user_agent"
        preset = detect_preset_from_user_agent(user_agent)
    else:
        source = "default"
        preset = "unknown"

    logger.info(
        "playback decision: mode=%s item=%s file=%s",
        plan.mode,
        item_id,
        file_id,
        extra={
            "event": "playback_decision",
            "item_id": item_id,
            "file_id": file_id,
            "user_id": user_id,
            "capability_source": source,
            "preset": preset,
            "quality": request_obj.quality,
            "mode": plan.mode,
            "reasons": plan.reasons,
            "video_action": plan.video_action,
            "video_codec": plan.video_codec,
            "audio_action": plan.audio_action,
            "audio_codec": plan.audio_codec,
            "audio_channels": plan.audio_channels,
            "target_width": plan.target_width,
            "target_height": plan.target_height,
            "target_bitrate": plan.target_bitrate,
            "hwaccel": plan.hwaccel,
            "tonemap_hdr": plan.tonemap_hdr,
            "server_hw_available": server_caps.available,
            "force_software": server_caps.force_software,
            "target_fallback": TranscodeReason.TranscodeTargetNotSupported in plan.reasons,
            "session_id": session_id,
            "url": url,
        },
    )


class AttachmentResponse(BaseModel):
    """An embedded container attachment (e.g. font) that can be downloaded."""

    index: int
    filename: str | None = None
    mime_type: str | None = None
    url: str


class PlaybackFileResponse(BaseModel):
    """The selected playable file."""

    id: str
    container: str | None = None
    duration_seconds: float | None = None
    size_bytes: int


class EmbeddedSubtitleUrl(BaseModel):
    """A client-renderable URL for one embedded subtitle stream."""

    # Container stream index, matching the client's ``emb:<index>`` selector.
    index: int
    url: str
    format: str


class TrickplayInfo(BaseModel):
    """A ready sprite sheet for hover previews on the seekbar."""

    url: str
    interval_seconds: int
    columns: int
    rows: int
    frame_width: int
    frame_height: int
    count: int


class MediaSegmentResponse(BaseModel):
    """A classified time range derived from embedded chapter markers."""

    type: MediaSegmentType
    start_seconds: float
    end_seconds: float
    title: str | None = None


class PlaybackInfoResponse(BaseModel):
    """A playback decision plus URLs the client can use directly.

    ``url`` is set for direct play. ``hls_url`` and ``session_id`` are populated
    for the HLS modes so clients can stream fMP4 live transcoding.
    """

    mode: PlaybackMode
    url: str | None = None
    hls_url: str | None = None
    session_id: str | None = None
    file: PlaybackFileResponse
    # Container start offset in seconds. The player subtracts it from raw media
    # timestamps so the seekbar shows presentation time rather than file time.
    start_time_seconds: float = 0.0
    subtitles: list[SubtitleResponse] = Field(default_factory=list)
    video_stream: ProbeStream | None = None
    audio_streams: list[ProbeStream] = Field(default_factory=list)
    embedded_subtitles: list[ProbeStream] = Field(default_factory=list)
    # Text tracks a client can mount itself, so embedded subtitles can be
    # switched mid-playback without renegotiating the stream.
    embedded_subtitle_urls: list[EmbeddedSubtitleUrl] = Field(default_factory=list)
    attachments: list[AttachmentResponse] = Field(default_factory=list)
    embedded_subtitle_url: str | None = None
    embedded_subtitle_format: str | None = None
    burn_in_complex_subtitles: bool = False
    reasons: list[str] = Field(default_factory=list)
    expires_at: datetime | None = None
    plan: TranscodePlan | None = None
    command: list[str] | None = None
    chapters: list[dict[str, Any]] = Field(default_factory=list)
    segments: list[MediaSegmentResponse] = Field(default_factory=list)
    trickplay: TrickplayInfo | None = None


@router.post("/items/{item_id}/progress")
async def report_progress(
    item_id: str,
    body: ProgressRequest,
    request: Request,
    user: RequireUser,
    settings: SettingsDep,
    session: SessionDep,
    manager: PluginManagerDep,
) -> ProgressResponse:
    """Store a playback position and auto-mark the item watched when finished.

    Watched when the position reaches a labelled credits chapter or
    ``settings.watched_threshold`` of the known duration. A new playback session
    (and therefore one more ``play_count``) starts when the client reports
    ``playing`` after at least ``settings.playback_session_gap_seconds`` without
    any progress report.
    """
    async with _STATE_LOCK:
        # Drop the read transaction opened before the lock: a snapshot taken
        # while waiting would not see the row a concurrent report just
        # committed, and under WAL that transaction could not insert either.
        # The rollback also expires the auth-loaded user and anything else read
        # earlier, so refresh the user and read the item here, inside the lock.
        await session.rollback()
        await session.refresh(user)
        item = await _load_item(session, user, item_id)
        state = await _load_state(session, user.id, item.id)

        now = utcnow()
        if body.state == "playing" and _is_new_session(state, now, settings):
            state.play_count += 1

        was_played = state.played
        decision = resolve_watch_state(
            position_ms=body.position_ms,
            duration_ms=body.duration_ms or _duration_ms(item),
            chapters=_chapters(item),
            threshold=settings.watched_threshold,
        )
        state.position_ms = decision.position_ms
        if decision.watched:
            state.played = True
        if body.state is not None or decision.position_ms > 0:
            state.last_played_at = now

        if decision.watched and not was_played:
            await enqueue_watch_events(
                session,
                manager,
                user_id=user.id,
                item_ids=[item.id],
                watched=True,
                watched_at=now,
                source="playback",
            )
            if item.type == "track" and settings.listenbrainz_enabled:
                await enqueue_scrobble(session, user.id, item.id)

        if item.type == "track" and item.track and item.track.album_id:
            alb_state = await _load_state(session, user.id, item.track.album_id)
            if body.state is not None or decision.position_ms > 0:
                alb_state.last_played_at = now
            if decision.watched and not was_played:
                track_ids = list(
                    await session.scalars(
                        select(Track.item_id).where(Track.album_id == item.track.album_id)
                    )
                )
                if track_ids:
                    played_count = (
                        await session.scalar(
                            select(func.count(UserItemState.item_id)).where(
                                UserItemState.user_id == user.id,
                                UserItemState.item_id.in_(track_ids),
                                UserItemState.played.is_(True),
                            )
                        )
                        or 0
                    )
                    if played_count + 1 >= len(track_ids):
                        alb_state.played = True
                        alb_state.play_count += 1

        await _persist(session, state)

    if body.state in {"playing", "paused", "stopped"}:
        event_name = "playback.active" if body.state == "playing" else f"playback.{body.state}"
    elif body.position_ms > 0:
        event_name = "playback.progress"
    else:
        event_name = None

    if event_name is not None:
        user_agent = request.headers.get("user-agent")
        ua_client, ua_device = parse_user_agent(user_agent)
        device_id = (body.device_id or "").strip() or (user_agent or "default")[:128]
        client_name = (body.client_name or "").strip() or ua_client
        device_name = (body.device_name or "").strip() or ua_device
        duration_ms = body.duration_ms or _duration_ms(item)
        registry = get_playback_session_registry()

        if body.state == "stopped":
            removed = registry.remove(user.id, item.id, device_id)
            session_key = removed.session_key if removed else f"{user.id}:{item.id}:{device_id}"
            event_payload: dict[str, Any] = {
                "session_key": session_key,
                "user_id": user.id,
                "username": user.username,
                "item_id": item.id,
                "library_id": item.library_id,
                "position_ms": state.position_ms,
                "duration_ms": duration_ms,
                "title": item.title,
                "type": item.type,
                "state": body.state,
                "device_id": device_id,
                "device_name": device_name,
                "client_name": client_name,
            }
        else:
            subtitle, image_id = await _resolve_session_display_context(session, item)
            session_state: PlaybackSessionState = "paused" if body.state == "paused" else "playing"
            active = registry.upsert(
                user_id=user.id,
                username=user.username,
                item_id=item.id,
                library_id=item.library_id,
                item_type=item.type,
                title=item.title,
                subtitle=subtitle,
                image_id=image_id,
                position_ms=state.position_ms,
                duration_ms=duration_ms,
                state=session_state,
                device_id=device_id,
                device_name=device_name,
                client_name=client_name,
            )
            transcode_mgr = get_session_manager(settings)
            matching_tc = next(
                (
                    ts
                    for ts in transcode_mgr.list_sessions()
                    if ts.user_id == user.id and ts.item_id == item.id
                ),
                None,
            )
            enriched = enrich_session(active, matching_tc)
            event_payload = {
                "session_key": enriched.session_key,
                "user_id": enriched.user_id,
                "username": enriched.username,
                "item_id": enriched.item_id,
                "library_id": enriched.library_id,
                "item_type": enriched.item_type,
                "title": enriched.title,
                "subtitle": enriched.subtitle,
                "image_id": enriched.image_id,
                "position_ms": enriched.position_ms,
                "duration_ms": enriched.duration_ms,
                "type": enriched.item_type,
                "state": enriched.state,
                "play_method": enriched.play_method,
                "device_id": enriched.device_id,
                "device_name": enriched.device_name,
                "client_name": enriched.client_name,
                "started_at": enriched.started_at.isoformat(),
                "last_activity_at": enriched.last_activity_at.isoformat(),
                "transcode_session_id": enriched.transcode_session_id,
                "transcode_mode": enriched.transcode_mode,
                "is_hardware": enriched.is_hardware,
                "fps": enriched.fps,
                "speed": enriched.speed,
            }

        await publish_event(event_name, event_payload, manager, session=session)
        if session.new:
            await session.commit()

    return ProgressResponse(
        **watch_state_response(state).model_dump(),
        auto_watched=decision.watched and not was_played,
        watched_reason=decision.reason,
    )


async def _resolve_session_display_context(
    session: AsyncSession,
    item: MediaItem,
) -> tuple[str | None, str | None]:
    """Resolve a human-readable subtitle and best artwork image id for a playing item."""
    subtitle: str | None = None
    parent_item_id: str | None = None
    lookup_ids: list[str] = []

    if item.type == "episode" and item.episode is not None:
        ep = item.episode
        parent_item_id = ep.series_id
        if ep.series_id:
            lookup_ids.append(ep.series_id)
    elif item.type == "track" and item.track is not None:
        tr = item.track
        parent_item_id = tr.album_id
        if tr.artist_id:
            lookup_ids.append(tr.artist_id)
        if tr.album_id:
            lookup_ids.append(tr.album_id)

    titles_by_id: dict[str, str] = {}
    if lookup_ids:
        title_rows = (
            await session.execute(
                select(MediaItem.id, MediaItem.title).where(MediaItem.id.in_(lookup_ids))
            )
        ).all()
        titles_by_id = {row.id: row.title for row in title_rows}

    if item.type == "episode" and item.episode is not None:
        ep = item.episode
        series_title = titles_by_id.get(ep.series_id) if ep.series_id else None
        ep_code = (
            f"S{ep.season_number:02d}E{ep.episode_number:02d}"
            if ep.season_number is not None and ep.episode_number is not None
            else None
        )
        parts = [p for p in (series_title, ep_code) if p]
        subtitle = " · ".join(parts) if parts else None
    elif item.type == "track" and item.track is not None:
        tr = item.track
        artist_name = titles_by_id.get(tr.artist_id) if tr.artist_id else None
        album_title = titles_by_id.get(tr.album_id) if tr.album_id else None
        parts = [p for p in (artist_name, album_title) if p]
        subtitle = " · ".join(parts) if parts else None
    elif item.year is not None:
        subtitle = str(item.year)

    candidate_ids = [item.id]
    if parent_item_id and parent_item_id != item.id:
        candidate_ids.append(parent_item_id)

    rows = (
        await session.execute(
            select(ImageModel.id, ImageModel.item_id, ImageModel.kind, ImageModel.is_primary).where(
                ImageModel.item_id.in_(candidate_ids)
            )
        )
    ).all()

    kind_rank = {"backdrop": 0, "thumb": 1, "primary": 2}
    image_id: str | None = None
    if rows:
        best = min(
            rows,
            key=lambda r: (
                kind_rank.get(r.kind, 9),
                0 if r.item_id == item.id else 1,
                0 if r.is_primary else 1,
            ),
        )
        image_id = best.id

    return subtitle, image_id


def _load_stored_probe(media_file: MediaFile) -> ProbeResult:
    """Parse the probe JSON stored by the current scanner.

    Rows written before font attachments were persisted are not repaired here;
    playback uses the columns stored on the media file for those rows.
    """
    stored = media_file.streams_json
    if isinstance(stored, dict) and "container" in stored:
        return ProbeResult.model_validate(stored)
    return ProbeResult(
        container=media_file.container or "mp4",
        duration_seconds=media_file.duration_seconds,
        size_bytes=media_file.size_bytes,
    )


@router.post("/items/{item_id}/playback-info")
async def playback_info(
    item_id: str,
    user: RequireUser,
    settings: SettingsDep,
    keys: KeysDep,
    session: SessionDep,
    request: Request,
    body: PlaybackInfoRequest | None = None,
) -> PlaybackInfoResponse:
    """Return how the client should play an item.

    Evaluates client capabilities against media streams, user bitrate/transcode
    limits, and server hardware capabilities. Returns either direct play or an
    HLS stream session.
    """
    request_obj = body.model_copy() if body is not None else PlaybackInfoRequest()

    item = await _load_item(session, user, item_id)
    media_file = _select_file(item, request_obj.file_id)
    await _require_inside_library(session, item, media_file)

    token, expires_at = create_media_token(
        user_id=user.id,
        token_version=user.token_version,
        settings=settings,
        key=keys.media,
        item_id=item.id,
    )
    encoded_token = quote(token, safe="")
    await _maybe_enqueue_trickplay(session, settings, media_file)
    trickplay = await _trickplay_response(settings, media_file, encoded_token)

    # Parse stored streams
    probe_res = _load_stored_probe(media_file)

    # Evaluate decision engine
    if request_obj.audio_track_index is None and user.preferred_audio_language:
        for s in probe_res.streams:
            if s.codec_type == "audio" and matches_language(
                s.language, s.title, user.preferred_audio_language
            ):
                request_obj.audio_track_index = s.index
                break

    server_caps = await probe_transcode_capabilities(settings)
    user_limits = UserLimits(
        max_bitrate=user.max_bitrate,
        allow_transcode=user.allow_transcode,
    )
    sidecar_format, sidecar_path = _resolve_sidecar_subtitle(media_file, request_obj.subtitle_id)
    playback_options = PlaybackOptions(
        audio_track_index=request_obj.audio_track_index,
        subtitle_track_index=request_obj.subtitle_track_index,
        subtitle_id=request_obj.subtitle_id if sidecar_path is not None else None,
        subtitle_format=sidecar_format,
        target_max_bitrate=request_obj.target_max_bitrate,
        force_burn_in_subtitles=request_obj.force_burn_in_subtitles,
        burn_in_complex_subtitles=settings.transcode_complex_subtitles,
        quality=request_obj.quality,
    )
    user_agent = request.headers.get("user-agent")
    plan = evaluate_playback_plan(
        probe_res,
        request_obj.capabilities,
        user_limits,
        server_caps,
        playback_options,
        user_agent=user_agent,
        file_extension=Path(media_file.path).suffix,
    )

    file_resp = PlaybackFileResponse(
        id=media_file.id,
        container=media_file.container,
        duration_seconds=media_file.duration_seconds,
        size_bytes=media_file.size_bytes,
    )
    subtitles = subtitle_responses(media_file.id, media_file.path, token=token)
    audio_streams = [s for s in probe_res.streams if s.codec_type == "audio"]
    source_audio = next(
        (s for s in audio_streams if s.index == plan.audio_stream_index),
        None,
    ) or (audio_streams[0] if audio_streams else None)
    embedded_subtitles = [s for s in probe_res.streams if s.codec_type == "subtitle"]
    attachments = [
        AttachmentResponse(
            index=att.index,
            filename=att.filename,
            mime_type=att.mime_type,
            url=f"/api/v1/media/{media_file.id}/attachments/{att.index}?token={encoded_token}",
        )
        for att in probe_res.font_attachments
    ]

    embedded_url, embedded_format = _embedded_subtitle_delivery(plan, media_file, encoded_token)
    embedded_subtitle_urls = _embedded_subtitle_urls(
        embedded_subtitles,
        media_file,
        encoded_token,
        burn_in_complex_subtitles=settings.transcode_complex_subtitles,
    )
    _prewarm_embedded_subtitles(media_file, probe_res, settings)
    _prewarm_font_attachments(media_file, probe_res, settings)

    if plan.mode == "direct_play":
        url = f"/api/v1/stream/{media_file.id}?token={encoded_token}"
        _log_playback_decision(
            item_id=item.id,
            file_id=media_file.id,
            user_id=user.id,
            request_obj=request_obj,
            user_agent=user_agent,
            server_caps=server_caps,
            plan=plan,
            url=url,
            session_id=None,
        )
        return PlaybackInfoResponse(
            mode="direct_play",
            url=url,
            file=file_resp,
            start_time_seconds=probe_res.start_time_seconds,
            subtitles=subtitles,
            video_stream=probe_res.primary_video,
            audio_streams=audio_streams,
            embedded_subtitles=embedded_subtitles,
            embedded_subtitle_urls=embedded_subtitle_urls,
            attachments=attachments,
            embedded_subtitle_url=embedded_url,
            embedded_subtitle_format=embedded_format,
            burn_in_complex_subtitles=settings.transcode_complex_subtitles,
            reasons=plan.reasons,
            expires_at=expires_at,
            plan=plan,
            chapters=_chapters(item),
            segments=_segments(item, media_file.duration_seconds or probe_res.duration_seconds),
            trickplay=trickplay,
        )

    source_subtitle = (
        embedded_subtitles[plan.subtitle_stream_index]
        if plan.subtitle_stream_index is not None
        and 0 <= plan.subtitle_stream_index < len(embedded_subtitles)
        else None
    )

    # Launch or get HLS transcoding session
    manager = get_session_manager(settings)
    transcode_session = await manager.create_session(
        user_id=user.id,
        item_id=item.id,
        file_id=media_file.id,
        input_path=Path(media_file.path),
        plan=plan,
        start_offset=request_obj.start_time_offset_seconds,
        duration_seconds=media_file.duration_seconds or probe_res.duration_seconds or 0.0,
        source_video=probe_res.primary_video,
        source_audio=source_audio,
        source_subtitle=source_subtitle,
        font_attachments=probe_res.font_attachments,
        subtitle_sidecar_path=sidecar_path if plan.subtitle_sidecar_id else None,
    )

    url = f"/api/v1/hls/{transcode_session.id}/master.m3u8?token={encoded_token}"
    _log_playback_decision(
        item_id=item.id,
        file_id=media_file.id,
        user_id=user.id,
        request_obj=request_obj,
        user_agent=user_agent,
        server_caps=server_caps,
        plan=plan,
        url=url,
        session_id=transcode_session.id,
    )
    return PlaybackInfoResponse(
        mode=plan.mode,
        hls_url=url,
        session_id=transcode_session.id,
        file=file_resp,
        start_time_seconds=probe_res.start_time_seconds,
        subtitles=subtitles,
        video_stream=probe_res.primary_video,
        audio_streams=audio_streams,
        embedded_subtitles=embedded_subtitles,
        embedded_subtitle_urls=embedded_subtitle_urls,
        attachments=attachments,
        embedded_subtitle_url=embedded_url,
        embedded_subtitle_format=embedded_format,
        burn_in_complex_subtitles=settings.transcode_complex_subtitles,
        reasons=plan.reasons,
        expires_at=expires_at,
        plan=plan,
        command=transcode_session.cmd,
        chapters=_chapters(item),
        segments=_segments(item, media_file.duration_seconds or probe_res.duration_seconds),
        trickplay=trickplay,
    )


@router.post("/items/{item_id}/watched")
async def set_watched(
    item_id: str,
    user: RequireUser,
    session: SessionDep,
    body: WatchedRequest,
    manager: PluginManagerDep,
) -> WatchStateResponse:
    """Mark an item watched or unwatched.

    Marking unwatched also clears the stored position so the item starts from
    the beginning next time.
    """
    now = utcnow()
    async with _STATE_LOCK:
        # Rollback drops the pre-lock read snapshot and expires objects read
        # before it, so refresh the user and load the item inside the lock.
        await session.rollback()
        await session.refresh(user)
        item = await _load_item(session, user, item_id)
        if item.type == "season":
            episodes = list(
                await session.scalars(select(Episode).where(Episode.season_id == item.id))
            )
            for ep in episodes:
                ep_state = await _load_state(session, user.id, ep.item_id)
                ep_state.played = body.watched
                if body.watched:
                    ep_state.position_ms = 0
                    ep_state.last_played_at = now
                    ep_state.play_count = max(ep_state.play_count, 1)
                else:
                    ep_state.position_ms = 0
        elif item.type == "series":
            episodes = list(
                await session.scalars(select(Episode).where(Episode.series_id == item.id))
            )
            for ep in episodes:
                ep_state = await _load_state(session, user.id, ep.item_id)
                ep_state.played = body.watched
                if body.watched:
                    ep_state.position_ms = 0
                    ep_state.last_played_at = now
                    ep_state.play_count = max(ep_state.play_count, 1)
                else:
                    ep_state.position_ms = 0
            seasons = list(await session.scalars(select(Season).where(Season.series_id == item.id)))
            for s in seasons:
                s_state = await _load_state(session, user.id, s.item_id)
                s_state.played = body.watched
                if body.watched:
                    s_state.position_ms = 0
                    s_state.last_played_at = now
                    s_state.play_count = max(s_state.play_count, 1)
                else:
                    s_state.position_ms = 0
        elif item.type == "album":
            tracks = list(await session.scalars(select(Track).where(Track.album_id == item.id)))
            for tr in tracks:
                tr_state = await _load_state(session, user.id, tr.item_id)
                tr_state.played = body.watched
                if body.watched:
                    tr_state.position_ms = 0
                    tr_state.last_played_at = now
                    tr_state.play_count = max(tr_state.play_count, 1)
                else:
                    tr_state.position_ms = 0

        state = await _load_state(session, user.id, item.id)
        status_changed = state.played != body.watched
        state.played = body.watched
        if not body.watched:
            state.position_ms = 0
        elif body.watched:
            state.last_played_at = now
            state.play_count = max(state.play_count, 1)
        if status_changed:
            await enqueue_watch_events(
                session,
                manager,
                user_id=user.id,
                item_ids=[item.id],
                watched=body.watched,
                watched_at=now,
            )
        await _persist(session, state)
    return watch_state_response(state)


@router.post("/items/{item_id}/favorite")
async def set_favorite(
    item_id: str,
    user: RequireUser,
    session: SessionDep,
    body: FavoriteRequest,
) -> WatchStateResponse:
    """Add or remove an item from the current user's favorites."""
    async with _STATE_LOCK:
        await session.rollback()
        await session.refresh(user)
        item = await _load_item(session, user, item_id)
        state = await _load_state(session, user.id, item.id)
        state.favorite = body.favorite
        await _persist(session, state)
    return watch_state_response(state)


# ------------------------------------------------------------------- helpers


async def _load_item(session: AsyncSession, user: User, item_id: str) -> MediaItem:
    res = await session.execute(
        select(MediaItem).options(selectinload(MediaItem.files)).where(MediaItem.id == item_id)
    )
    item = res.scalar_one_or_none()
    if (
        item is None
        or not await user_can_access_library(session, user, item.library_id)
        or not is_rating_permitted(item.content_rating, user.max_rating)
    ):
        raise NotFoundError("Item not found", code="item_not_found")
    return item


async def _load_state(session: AsyncSession, user_id: str, item_id: str) -> UserItemState:
    state = await session.get(UserItemState, (user_id, item_id))
    if state is None:
        state = UserItemState(
            user_id=user_id,
            item_id=item_id,
            played=False,
            position_ms=0,
            favorite=False,
            play_count=0,
            last_played_at=None,
        )
        session.add(state)
    return state


# Progress reports are read-modify-write on one row, and a client fires several
# at once (checkpoint + pause + unload), so two requests could both read "no row
# yet" and both INSERT — a UNIQUE violation. SQLite is single-writer, so one
# module lock serializing every state write covers both that race and the WAL
# read-to-write upgrade failure a concurrent writer would otherwise cause (an
# INSERT variant cannot help: a transaction that has already read cannot take
# the write lock once another writer commits). Each section drops its pre-lock
# read snapshot first so it sees what the previous writer committed.
# LoopAwareLock keeps the lock usable if the ASGI lifespan restarts on a new
# event loop; a plain asyncio.Lock binds to the first loop that contends on it.
_STATE_LOCK = LoopAwareLock()


_PREWARM_TASKS: set[asyncio.Task[None]] = set()


def _prewarm_embedded_subtitles(
    media_file: MediaFile,
    probe_res: ProbeResult,
    settings: Settings,
) -> None:
    """Start background extraction of text subtitles so they are cached before fetch."""
    tracks = text_subtitle_tracks(probe_res.streams)
    if not tracks:
        return
    video_path = Path(media_file.path)
    if not video_path.is_file():
        return
    cache_dir = embedded_subtitle_cache_dir(
        Path(settings.transcode_dir) / "subtitles",
        media_file.id,
        media_file.mtime,
        media_file.size_bytes,
    )
    task = asyncio.create_task(
        ensure_embedded_subtitles(
            video_path,
            tracks,
            cache_dir,
            ffmpeg_binary=settings.ffmpeg_binary,
        )
    )
    _PREWARM_TASKS.add(task)
    task.add_done_callback(_PREWARM_TASKS.discard)


def _prewarm_font_attachments(
    media_file: MediaFile,
    probe_res: ProbeResult,
    settings: Settings,
) -> None:
    """Start single-pass extraction of font attachments so JASSUB hits warm cache."""
    fonts = probe_res.font_attachments
    if not fonts:
        return
    video_path = Path(media_file.path)
    if not video_path.is_file():
        return
    fonts_dir = Path(settings.transcode_dir) / "fonts"
    task = asyncio.create_task(
        ensure_attachments(
            video_path,
            fonts,
            fonts_dir,
            media_file.id,
            ffmpeg_binary=settings.ffmpeg_binary,
        )
    )
    _PREWARM_TASKS.add(task)
    task.add_done_callback(_PREWARM_TASKS.discard)


def _embedded_subtitle_delivery(
    plan: TranscodePlan, media_file: MediaFile, encoded_token: str
) -> tuple[str | None, str | None]:
    """Return a URL for the selected embedded subtitle when the server does not
    deliver it inside the HLS manifest.

    ``external_ass`` is always rendered client-side (JASSUB), so it is served
    raw for both direct play and HLS. ``sidecar_vtt`` is only served directly
    during direct play; HLS delivery is advertised in the master playlist.
    """
    if plan.subtitle_stream_index is None:
        return None, None
    if plan.subtitle_action == "external_ass":
        fmt = "ass"
    elif plan.subtitle_action == "sidecar_vtt" and plan.mode == "direct_play":
        fmt = "vtt"
    else:
        return None, None
    url = (
        f"/api/v1/media/{media_file.id}/subtitles/"
        f"{plan.subtitle_stream_index}.{fmt}?token={encoded_token}"
    )
    return url, fmt


def _resolve_sidecar_subtitle(
    media_file: MediaFile, subtitle_id: str | None
) -> tuple[str | None, Path | None]:
    """Validate an opaque sidecar subtitle id against live sidecar files."""
    if not subtitle_id:
        return None, None
    ref = decode_subtitle_id(subtitle_id)
    if ref is None or ref.file_id != media_file.id:
        return None, None
    for path in discover_subtitles(media_file.path):
        if path.name == ref.name:
            return path.suffix.casefold().lstrip("."), path
    return None, None


def _embedded_subtitle_urls(
    embedded_subtitles: list[ProbeStream],
    media_file: MediaFile,
    encoded_token: str,
    *,
    burn_in_complex_subtitles: bool = False,
) -> list[EmbeddedSubtitleUrl]:
    """Describe the client-renderable text tracks of a file.

    The ordinal in the URL matches ``0:s:<n>`` (subtitle streams only), while
    ``index`` stays the container stream index the client uses in ``emb:<n>``.
    """
    excluded = COMPLEX_SUBTITLE_CODECS if burn_in_complex_subtitles else BITMAP_SUBTITLE_CODECS
    urls: list[EmbeddedSubtitleUrl] = []
    for ordinal, stream in enumerate(embedded_subtitles):
        codec = (stream.codec_name or "").lower()
        if codec in excluded:
            continue
        fmt = "ass" if codec in {"ass", "ssa"} else "vtt"
        urls.append(
            EmbeddedSubtitleUrl(
                index=stream.index,
                url=(
                    f"/api/v1/media/{media_file.id}/subtitles/{ordinal}.{fmt}?token={encoded_token}"
                ),
                format=fmt,
            )
        )
    return urls


def _select_file(item: MediaItem, file_id: str | None) -> MediaFile:
    """Pick the requested file, or the first playable version."""
    candidates = [file for file in item.files if file.missing_since is None]
    if (
        not candidates
        and item.episode
        and item.episode.file
        and item.episode.file.missing_since is None
    ):
        candidates = [item.episode.file]
    if not candidates and item.track and item.track.file and item.track.file.missing_since is None:
        candidates = [item.track.file]
    if file_id is not None:
        candidates = [file for file in candidates if file.id == file_id]
    if not candidates:
        raise NotFoundError("Media file not found", code="file_not_found")
    return sorted(candidates, key=lambda file: file.path)[0]


async def _require_inside_library(
    session: AsyncSession, item: MediaItem, media_file: MediaFile
) -> None:
    """Reject a file row that no longer resolves inside the library roots."""
    roots = list(
        await session.scalars(
            select(LibraryPath.path).where(LibraryPath.library_id == item.library_id)
        )
    )
    if not path_is_within_roots(Path(media_file.path), roots):
        raise NotFoundError("Media file not found", code="file_not_found")


async def _persist(session: AsyncSession, state: UserItemState) -> None:
    await session.commit()


def _is_new_session(state: UserItemState, now: datetime, settings: Settings) -> bool:
    if state.last_played_at is None:
        return True
    idle = (now - state.last_played_at).total_seconds()
    return idle > settings.playback_session_gap_seconds


def _duration_ms(item: MediaItem) -> int | None:
    """Prefer the catalog runtime, then the longest probed file."""
    if item.runtime_seconds:
        return int(item.runtime_seconds * 1000)
    durations = [file.duration_seconds for file in item.files if file.duration_seconds]
    if not durations and item.episode and item.episode.file and item.episode.file.duration_seconds:
        durations = [item.episode.file.duration_seconds]
    if not durations and item.track and item.track.duration_seconds:
        durations = [item.track.duration_seconds]
    return int(max(durations) * 1000) if durations else None


def _chapters(item: MediaItem) -> list[dict[str, Any]]:
    """Return chapters from the longest probed file that has any."""
    files = sorted(item.files, key=lambda file: file.duration_seconds or 0, reverse=True)
    if not files and item.episode and item.episode.file:
        files = [item.episode.file]
    for media_file in files:
        chapters = chapters_from_streams(media_file.streams_json)
        if chapters:
            return chapters
    return []


def _segments(item: MediaItem, duration_seconds: float | None) -> list[MediaSegmentResponse]:
    """Classify embedded chapter markers for ``item`` into typed segments."""
    return [
        MediaSegmentResponse(
            type=seg.type,
            start_seconds=seg.start_seconds,
            end_seconds=seg.end_seconds,
            title=seg.title,
        )
        for seg in segments_from_chapters(_chapters(item), duration_seconds=duration_seconds)
    ]


def _trickplay_target(settings: Settings, media_file: MediaFile) -> Path | None:
    if not settings.trickplay_enabled:
        return None
    frames = frame_count(
        media_file.duration_seconds or 0.0,
        settings.trickplay_interval_seconds,
        settings.trickplay_max_frames,
    )
    if frames <= 0:
        return None
    return sprite_dir(
        settings.trickplay_root,
        media_file.id,
        media_file.partial_hash,
        settings.trickplay_interval_seconds,
    )


async def _trickplay_response(
    settings: Settings, media_file: MediaFile, encoded_token: str
) -> TrickplayInfo | None:
    target = _trickplay_target(settings, media_file)
    if target is None:
        return None
    sprite = target / "sprite.jpg"
    meta = target / "meta.json"
    if not await asyncio.to_thread(sprite.is_file) or not await asyncio.to_thread(meta.is_file):
        return None
    try:
        raw = json.loads(await asyncio.to_thread(meta.read_text, encoding="utf-8"))
        return TrickplayInfo(
            url=(
                f"/api/v1/trickplay/{media_file.id}/sprite.jpg"
                f"?interval={settings.trickplay_interval_seconds}&token={encoded_token}"
            ),
            interval_seconds=int(raw["interval_seconds"]),
            columns=int(raw["columns"]),
            rows=int(raw["rows"]),
            frame_width=int(raw["frame_width"]),
            frame_height=int(raw["frame_height"]),
            count=int(raw["count"]),
        )
    except (OSError, ValueError, TypeError, KeyError):
        return None


async def _maybe_enqueue_trickplay(
    session: AsyncSession, settings: Settings, media_file: MediaFile
) -> None:
    target = _trickplay_target(settings, media_file)
    if target is None:
        return
    sprite = target / "sprite.jpg"
    if await asyncio.to_thread(sprite.is_file):
        return
    _, created = await enqueue_trickplay(
        session,
        file_id=media_file.id,
        partial_hash=media_file.partial_hash,
        interval_seconds=settings.trickplay_interval_seconds,
    )
    if created:
        await session.commit()


__all__ = ["router"]
