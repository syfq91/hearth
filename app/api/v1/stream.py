"""Direct-play streaming with HTTP range support."""

import asyncio
import stat as stat_mod
from collections.abc import AsyncIterator
from email.utils import formatdate
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Query, Request
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import Headers

from app.core.config import Settings
from app.core.deps import (
    SettingsDep,
    Viewer,
    ViewerDep,
    user_can_access_library,
)
from app.core.errors import ForbiddenError, NotFoundError
from app.db.models import Episode, LibraryPath, MediaFile, MediaItem, Track
from app.db.session import SessionDep
from app.services.libraries import path_is_within_roots
from app.services.ratings import is_rating_permitted
from app.services.streaming import (
    ByteRange,
    RangeNotSatisfiable,
    content_type_for,
    iter_file_chunks,
    parse_range_header,
)

router = APIRouter(tags=["stream"])

_AUDIO_TRANSCODE_READ_TIMEOUT_SECONDS = 30.0
_audio_transcode_semaphores: dict[int, asyncio.Semaphore] = {}


def _get_audio_transcode_semaphore(limit: int) -> asyncio.Semaphore:
    bounded = max(1, limit)
    sem = _audio_transcode_semaphores.get(bounded)
    if sem is None:
        sem = asyncio.Semaphore(bounded)
        _audio_transcode_semaphores[bounded] = sem
    return sem


@router.get(
    "/stream/{file_id}",
    response_class=Response,
    responses={
        200: {
            "description": "Full media stream",
            "content": {"video/*": {"schema": {"type": "string", "format": "binary"}}},
        },
        206: {
            "description": "Partial media stream",
            "content": {"video/*": {"schema": {"type": "string", "format": "binary"}}},
        },
    },
)
async def stream_file(
    file_id: str,
    request: Request,
    viewer: ViewerDep,
    settings: SettingsDep,
    session: SessionDep,
) -> Response:
    """Stream a registered media file, honoring a single byte range.

    Accepts a bearer token or a media token in ``?token=``. The path must be a
    registered ``media_file`` inside one of its library's roots, so a tampered
    database row cannot turn this endpoint into arbitrary file access.
    """
    return await _stream_response(
        file_id,
        request.method,
        request.headers,
        viewer,
        settings.stream_chunk_bytes,
        session,
    )


@router.get(
    "/stream/audio/{track_id}",
    response_class=Response,
    responses={
        200: {
            "description": "Full audio stream",
            "content": {"audio/*": {"schema": {"type": "string", "format": "binary"}}},
        },
        206: {
            "description": "Partial audio stream",
            "content": {"audio/*": {"schema": {"type": "string", "format": "binary"}}},
        },
    },
)
async def stream_audio_track(
    track_id: str,
    request: Request,
    viewer: ViewerDep,
    settings: SettingsDep,
    session: SessionDep,
) -> Response:
    """Stream an audio track by its item ID, honoring a single byte range."""
    track = await session.get(Track, track_id)
    if track is None or not track.file_id:
        raise NotFoundError("Track audio file not found", code="track_not_found")
    return await _stream_response(
        track.file_id,
        request.method,
        request.headers,
        viewer,
        settings.stream_chunk_bytes,
        session,
    )


@router.get(
    "/stream/audio/{track_id}/transcode",
    response_class=Response,
    responses={
        200: {
            "description": "Transcoded audio stream",
            "content": {
                "audio/ogg": {"schema": {"type": "string", "format": "binary"}},
                "audio/mpeg": {"schema": {"type": "string", "format": "binary"}},
                "audio/mp4": {"schema": {"type": "string", "format": "binary"}},
            },
        }
    },
)
async def stream_audio_track_transcode(
    track_id: str,
    viewer: ViewerDep,
    settings: SettingsDep,
    session: SessionDep,
    format: Literal["opus", "mp3", "aac"] = Query(default="opus"),
    bitrate: int = Query(default=192, ge=32, le=320),
    start: float = Query(default=0, ge=0),
) -> Response:
    """Stream an audio track transcoded on the fly to Opus, MP3, or AAC."""
    track = await session.get(Track, track_id)
    if track is None or not track.file_id:
        raise NotFoundError("Track audio file not found", code="track_not_found")
    return await _stream_transcoded_audio(
        track.file_id,
        viewer,
        settings,
        session,
        format_name=format,
        bitrate_kbps=bitrate,
        start_seconds=start,
    )


@router.get(
    "/stream/{file_id}/transcode",
    response_class=Response,
    responses={
        200: {
            "description": "Transcoded audio stream",
            "content": {
                "audio/ogg": {"schema": {"type": "string", "format": "binary"}},
                "audio/mpeg": {"schema": {"type": "string", "format": "binary"}},
                "audio/mp4": {"schema": {"type": "string", "format": "binary"}},
            },
        }
    },
)
async def stream_file_transcode(
    file_id: str,
    viewer: ViewerDep,
    settings: SettingsDep,
    session: SessionDep,
    format: Literal["opus", "mp3", "aac"] = Query(default="opus"),
    bitrate: int = Query(default=192, ge=32, le=320),
    start: float = Query(default=0, ge=0),
) -> Response:
    """Stream an audio file transcoded on the fly to Opus, MP3, or AAC."""
    return await _stream_transcoded_audio(
        file_id,
        viewer,
        settings,
        session,
        format_name=format,
        bitrate_kbps=bitrate,
        start_seconds=start,
    )


@router.head("/stream/audio/{track_id}", include_in_schema=False)
async def stream_audio_track_head(
    track_id: str,
    request: Request,
    viewer: ViewerDep,
    settings: SettingsDep,
    session: SessionDep,
) -> Response:
    """Return the same headers as a GET without opening the audio file."""
    track = await session.get(Track, track_id)
    if track is None or not track.file_id:
        raise NotFoundError("Track audio file not found", code="track_not_found")
    return await _stream_response(
        track.file_id,
        request.method,
        request.headers,
        viewer,
        settings.stream_chunk_bytes,
        session,
    )


@router.head("/stream/{file_id}", include_in_schema=False)
async def stream_file_head(
    file_id: str,
    request: Request,
    viewer: ViewerDep,
    settings: SettingsDep,
    session: SessionDep,
) -> Response:
    """Return the same headers as a GET without opening the file."""
    return await _stream_response(
        file_id,
        request.method,
        request.headers,
        viewer,
        settings.stream_chunk_bytes,
        session,
    )


def _validate_and_stat_media_file(path: Path, roots: list[str]) -> tuple[int, float] | None:
    """Validate containment and stat the file in a single worker-thread call."""
    if not path_is_within_roots(path, roots):
        return None
    try:
        stat = path.stat()
    except OSError:
        return None
    if not stat_mod.S_ISREG(stat.st_mode):
        return None
    return stat.st_size, stat.st_mtime


async def stream_media_file(
    file_id: str,
    method: str,
    request_headers: Headers,
    viewer: Viewer,
    chunk_size: int,
    session: AsyncSession,
    *,
    download_filename: str | None = None,
) -> Response:
    res = (
        await session.execute(
            select(
                MediaFile.id,
                MediaFile.item_id,
                MediaFile.missing_since,
                MediaFile.path,
                MediaFile.partial_hash,
                MediaItem.library_id,
                MediaItem.content_rating,
            )
            .outerjoin(MediaItem, MediaItem.id == MediaFile.item_id)
            .where(MediaFile.id == file_id)
        )
    ).first()
    if res is None:
        raise NotFoundError("Media file not found", code="file_not_found")
    (
        mf_id,
        mf_item_id,
        mf_missing_since,
        mf_path,
        mf_partial_hash,
        item_library_id,
        item_content_rating,
    ) = res
    if mf_missing_since is not None:
        raise NotFoundError("Media file not found", code="file_not_found")
    if viewer.item_id is not None and viewer.item_id != mf_item_id:
        is_episode_file = await session.scalar(
            select(func.count(Episode.item_id)).where(
                Episode.item_id == viewer.item_id,
                Episode.file_id == mf_id,
            )
        )
        is_track_file = await session.scalar(
            select(func.count(Track.item_id)).where(
                Track.item_id == viewer.item_id,
                Track.file_id == mf_id,
            )
        )
        if not is_episode_file and not is_track_file:
            raise NotFoundError("Media file not found", code="file_not_found")

    if (
        item_library_id is None
        or not await user_can_access_library(session, viewer.user, item_library_id)
        or not is_rating_permitted(item_content_rating, viewer.user.max_rating)
    ):
        raise NotFoundError("Media file not found", code="file_not_found")

    roots = list(
        await session.scalars(
            select(LibraryPath.path).where(LibraryPath.library_id == item_library_id)
        )
    )
    path = Path(mf_path)
    file_info = await asyncio.to_thread(_validate_and_stat_media_file, path, roots)
    if file_info is None:
        raise NotFoundError("Media file not found", code="file_not_found")
    size, mtime = file_info
    etag = f'"{mf_partial_hash or mf_id}"'
    last_modified = formatdate(mtime, usegmt=True)
    headers = {
        "Accept-Ranges": "bytes",
        "ETag": etag,
        "Last-Modified": last_modified,
        "Cache-Control": "private, max-age=0, must-revalidate",
        "X-Content-Type-Options": "nosniff",
    }
    if download_filename:
        ascii_name = (
            "".join(
                ch for ch in download_filename if 32 <= ord(ch) < 127 and ch not in {'"', "\\"}
            ).strip()
            or "download"
        )
        utf8_name = quote(
            "".join(ch for ch in download_filename if ord(ch) >= 32 and ord(ch) != 127),
            safe="",
        )
        headers["Content-Disposition"] = (
            f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{utf8_name}"
        )
    media_type = content_type_for(path)

    if _matches_etag(request_headers.get("if-none-match"), etag):
        return Response(status_code=304, headers=headers)

    if method == "HEAD":
        headers["Content-Length"] = str(size)
        return Response(status_code=200, headers=headers, media_type=media_type)

    range_header = request_headers.get("range")
    if_range = request_headers.get("if-range")
    if if_range is not None and if_range.strip() not in {etag, last_modified}:
        range_header = None

    try:
        byte_range = parse_range_header(range_header, size)
    except RangeNotSatisfiable:
        headers["Content-Range"] = f"bytes */{size}"
        return Response(status_code=416, headers=headers)

    status_code = 200
    if byte_range is None:
        byte_range = ByteRange(0, max(-1, size - 1))
    else:
        status_code = 206
        headers["Content-Range"] = byte_range.content_range(size)
    headers["Content-Length"] = str(byte_range.length)

    # Release database connection immediately before reading/streaming bytes.
    await session.close()

    if byte_range.length <= chunk_size:
        from app.services.streaming import _read_range

        chunk = await asyncio.to_thread(_read_range, path, byte_range.start, byte_range.length)
        return Response(
            content=chunk,
            status_code=status_code,
            media_type=media_type,
            headers=headers,
        )

    return StreamingResponse(
        iter_file_chunks(path, byte_range, chunk_size=chunk_size),
        status_code=status_code,
        media_type=media_type,
        headers=headers,
    )


_stream_response = stream_media_file


async def _stream_transcoded_audio(
    file_id: str,
    viewer: Viewer,
    settings: Settings,
    session: AsyncSession,
    format_name: Literal["opus", "mp3", "aac"],
    bitrate_kbps: int,
    start_seconds: float = 0,
) -> Response:
    media_file = await session.get(MediaFile, file_id)
    if media_file is None or media_file.missing_since is not None:
        raise NotFoundError("Media file not found", code="file_not_found")

    if not viewer.user.allow_transcode:
        raise ForbiddenError(
            "Transcoding is disabled for this account",
            code="transcode_disabled",
        )

    if viewer.item_id and viewer.item_id != media_file.item_id:
        is_episode_file = await session.scalar(
            select(func.count(Episode.item_id)).where(
                Episode.item_id == viewer.item_id,
                Episode.file_id == media_file.id,
            )
        )
        is_track_file = await session.scalar(
            select(func.count(Track.item_id)).where(
                Track.item_id == viewer.item_id,
                Track.file_id == media_file.id,
            )
        )
        if not is_episode_file and not is_track_file:
            raise NotFoundError("Media file not found", code="file_not_found")

    item = await session.get(MediaItem, media_file.item_id)
    if (
        item is None
        or not await user_can_access_library(session, viewer.user, item.library_id)
        or not is_rating_permitted(item.content_rating, viewer.user.max_rating)
    ):
        raise NotFoundError("Media file not found", code="file_not_found")

    roots = list(
        await session.scalars(
            select(LibraryPath.path).where(LibraryPath.library_id == item.library_id)
        )
    )
    path = Path(media_file.path)
    if not await asyncio.to_thread(
        path_is_within_roots, path, roots
    ) or not await asyncio.to_thread(path.is_file):
        raise NotFoundError("Media file not found", code="file_not_found")

    if format_name == "opus":
        encoder = "libopus"
        fmt = "ogg"
        mime = "audio/ogg; codecs=opus"
    elif format_name == "mp3":
        encoder = "libmp3lame"
        fmt = "mp3"
        mime = "audio/mpeg"
    else:
        encoder = "aac"
        fmt = "adts"
        mime = "audio/aac"

    cmd = [
        settings.ffmpeg_binary,
        "-hide_banner",
        "-loglevel",
        "error",
    ]
    # Seeking the input (before -i) avoids encoding everything up to `start`;
    # accurate_seek is on by default, so the first output frame lands there.
    if start_seconds > 0:
        cmd += ["-ss", f"{start_seconds:.3f}"]
    cmd += [
        "-i",
        str(path),
        "-vn",
        "-c:a",
        encoder,
        "-b:a",
        f"{bitrate_kbps}k",
        "-f",
        fmt,
        "-",
    ]

    # Release database connection before streaming transcoded pipe output.
    await session.close()

    semaphore = _get_audio_transcode_semaphore(settings.transcode_max_sw_sessions)
    return StreamingResponse(
        _stream_ffmpeg_pipe(cmd, semaphore),
        media_type=mime,
        headers={"Cache-Control": "no-cache"},
    )


async def _stream_ffmpeg_pipe(
    cmd: list[str],
    semaphore: asyncio.Semaphore | None = None,
) -> AsyncIterator[bytes]:
    if semaphore is None:
        semaphore = _get_audio_transcode_semaphore(4)
    async with semaphore:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        assert proc.stdout is not None
        try:
            while True:
                try:
                    chunk = await asyncio.wait_for(
                        proc.stdout.read(64 * 1024),
                        timeout=_AUDIO_TRANSCODE_READ_TIMEOUT_SECONDS,
                    )
                except TimeoutError:
                    break
                if not chunk:
                    break
                yield chunk
            await proc.wait()
        finally:
            if proc.returncode is None:
                try:
                    proc.terminate()
                    await asyncio.wait_for(proc.wait(), timeout=1.0)
                except Exception:  # noqa: BLE001 - terminate timeout escalates to kill during stream cleanup
                    proc.kill()
                    await proc.wait()


def _matches_etag(header: str | None, etag: str) -> bool:
    """Return whether an ``If-None-Match`` header matches the representation."""
    if not header:
        return False
    candidates = [value.strip() for value in header.split(",")]
    return "*" in candidates or etag in candidates
