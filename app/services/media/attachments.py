"""Extract container attachments (eg. embedded fonts) with disk caching.

The same cache is used by the attachment HTTP endpoint and by the transcode
pipeline, which needs a ``fontsdir`` so FFmpeg's ``subtitles`` filter can render
ASS/SSA burn-in with the fonts shipped inside the container.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import re
import shutil
import weakref
from collections.abc import Sequence
from pathlib import Path

from app.core.ids import new_id
from app.core.locks import LoopAwareLock
from app.services.media.probe import AttachmentStream

logger = logging.getLogger("hearth.media.attachments")

# Extraction is a header read for Matroska and MP4, so this only guards against
# a wedged ffmpeg rather than a slow scan of a huge file.
EXTRACT_TIMEOUT_SECONDS = 120.0

_FONT_SUFFIX_BY_MIME = {
    "application/x-truetype-font": ".ttf",
    "application/x-font-ttf": ".ttf",
    "application/vnd.ms-opentype": ".otf",
    "application/x-font-otf": ".otf",
    "font/ttf": ".ttf",
    "font/otf": ".otf",
    "font/sfnt": ".ttf",
    "font/woff": ".woff",
    "font/woff2": ".woff2",
    "font/collection": ".ttc",
}
_SAFE_FONT_NAME = re.compile(r"[^A-Za-z0-9._-]+")


class AttachmentExtractionError(Exception):
    """An attachment stream could not be extracted from its container."""


def attachment_cache_path(cache_dir: Path, file_id: str, index: int) -> Path:
    """Return the deterministic cache path for one attachment stream."""
    return cache_dir / f"{file_id}_{index}.bin"


_ATTACHMENT_CACHE_LOCKS: weakref.WeakValueDictionary[tuple[Path, str], LoopAwareLock] = (
    weakref.WeakValueDictionary()
)


def _cached_attachment_fresh(cache_path: Path, video_path: Path) -> bool:
    """Whether cached attachment bytes exist and are not older than the source.

    Re-extract when the source was replaced after the cache was made; if the
    mtime comparison itself fails, serve the cache rather than fail.
    """
    if not cache_path.is_file() or cache_path.stat().st_size == 0:
        return False
    try:
        return cache_path.stat().st_mtime >= video_path.stat().st_mtime
    except OSError:
        return True


def build_dump_attachments_command(
    video_path: Path,
    targets: Sequence[tuple[AttachmentStream, Path]],
    *,
    ffmpeg_binary: str = "ffmpeg",
) -> list[str]:
    """Build one FFmpeg invocation that dumps all requested attachments."""
    cmd = [ffmpeg_binary, "-hide_banner", "-loglevel", "warning", "-y"]
    for attachment, temp_path in targets:
        cmd.extend([f"-dump_attachment:{attachment.index}", str(temp_path)])
    cmd.extend(["-i", str(video_path), "-t", "0", "-f", "null", "-"])
    return cmd


def _missing_attachments(
    attachments: Sequence[AttachmentStream],
    cache_dir: Path,
    file_id: str,
    video_path: Path,
) -> list[AttachmentStream]:
    return [
        attachment
        for attachment in attachments
        if not _cached_attachment_fresh(
            attachment_cache_path(cache_dir, file_id, attachment.index), video_path
        )
    ]


def _promote_attachment_outputs(targets: Sequence[tuple[Path, Path]]) -> None:
    for temp_path, cache_path in targets:
        if temp_path.is_file() and temp_path.stat().st_size > 0:
            with contextlib.suppress(OSError):
                temp_path.replace(cache_path)


def _cleanup_temp_files(temp_paths: Sequence[Path]) -> None:
    for temp_path in temp_paths:
        with contextlib.suppress(OSError):
            temp_path.unlink(missing_ok=True)


async def ensure_attachments(
    video_path: Path,
    attachments: Sequence[AttachmentStream],
    cache_dir: Path,
    file_id: str,
    *,
    ffmpeg_binary: str = "ffmpeg",
    timeout: float = EXTRACT_TIMEOUT_SECONDS,
) -> None:
    """Extract all missing attachments for ``file_id`` in a single FFmpeg pass.

    Concurrent requests for different fonts in the same file share one lock and
    wait for the single pass to finish instead of spawning N competing FFmpeg
    processes against the same container.
    """
    if not attachments:
        return
    if not await asyncio.to_thread(
        _missing_attachments, attachments, cache_dir, file_id, video_path
    ):
        return

    lock_key = (cache_dir, file_id)
    lock = _ATTACHMENT_CACHE_LOCKS.get(lock_key)
    if lock is None:
        lock = LoopAwareLock()
        _ATTACHMENT_CACHE_LOCKS[lock_key] = lock

    async with lock:
        missing = await asyncio.to_thread(
            _missing_attachments, attachments, cache_dir, file_id, video_path
        )
        if not missing:
            return

        await asyncio.to_thread(cache_dir.mkdir, parents=True, exist_ok=True)
        run_id = new_id()
        entries: list[tuple[AttachmentStream, Path, Path]] = []
        for attachment in missing:
            cache_path = attachment_cache_path(cache_dir, file_id, attachment.index)
            entries.append(
                (attachment, cache_path, cache_path.with_name(f"{cache_path.name}.tmp.{run_id}"))
            )
        cmd = build_dump_attachments_command(
            video_path,
            [(attachment, temp_path) for attachment, _cache_path, temp_path in entries],
            ffmpeg_binary=ffmpeg_binary,
        )
        proc: asyncio.subprocess.Process | None = None
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
            )
            _, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
            if proc.returncode != 0:
                logger.warning(
                    "ffmpeg batch attachment extraction failed (exit %d) for %s: %s",
                    proc.returncode,
                    video_path,
                    stderr.decode("utf-8", errors="replace")[:500],
                )
            await asyncio.to_thread(
                _promote_attachment_outputs,
                [(temp_path, cache_path) for _attachment, cache_path, temp_path in entries],
            )
        except asyncio.CancelledError:
            if proc is not None and proc.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    proc.kill()
                await proc.wait()
            raise
        except TimeoutError:
            if proc is not None and proc.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    proc.kill()
                await proc.wait()
            logger.warning("ffmpeg batch attachment extraction timed out for %s", video_path)
        except OSError as exc:
            logger.warning("ffmpeg batch attachment extraction error for %s: %s", video_path, exc)
        finally:
            await asyncio.to_thread(
                _cleanup_temp_files, [temp_path for _attachment, _cache_path, temp_path in entries]
            )


async def extract_attachment(
    video_path: Path,
    attachment: AttachmentStream,
    cache_path: Path,
    *,
    ffmpeg_binary: str = "ffmpeg",
    timeout: float = EXTRACT_TIMEOUT_SECONDS,
) -> Path:
    """Extract one attachment stream into ``cache_path`` and return the path.

    Cached bytes are reused; the extraction is written to a unique temp file and
    atomically renamed so a concurrent reader never sees a partial font.
    """
    if await asyncio.to_thread(_cached_attachment_fresh, cache_path, video_path):
        return cache_path

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = cache_path.with_name(f"{cache_path.name}.tmp.{new_id()}")
    cmd = [
        ffmpeg_binary,
        "-y",
        f"-dump_attachment:{attachment.index}",
        str(temp_path),
        "-i",
        str(video_path),
        "-t",
        "0",
        "-f",
        "null",
        "-",
    ]
    proc: asyncio.subprocess.Process | None = None
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        if proc.returncode != 0 or not temp_path.is_file() or temp_path.stat().st_size == 0:
            raise AttachmentExtractionError(
                f"ffmpeg exit {proc.returncode}: {stderr.decode('utf-8', errors='replace')[:500]}"
            )
        temp_path.replace(cache_path)
        return cache_path
    except asyncio.CancelledError:
        if proc is not None and proc.returncode is None:
            proc.kill()
            await proc.wait()
        raise
    except TimeoutError as exc:
        if proc is not None and proc.returncode is None:
            proc.kill()
            await proc.wait()
        raise AttachmentExtractionError("attachment extraction timed out") from exc
    except OSError as exc:
        raise AttachmentExtractionError(str(exc)) from exc
    except AttachmentExtractionError:
        raise
    finally:
        temp_path.unlink(missing_ok=True)


def font_filename(attachment: AttachmentStream) -> str:
    """Return a safe, extension-carrying filename for a font attachment.

    libass/fontconfig read font files by content, but a sensible extension keeps
    directory scans and debugging predictable.
    """
    raw = Path(attachment.filename or "").name
    if not raw or raw in (".", ".."):
        raw = f"attachment-{attachment.index}"
    if not Path(raw).suffix:
        raw += _FONT_SUFFIX_BY_MIME.get((attachment.mime_type or "").lower(), ".ttf")
    safe = _SAFE_FONT_NAME.sub("_", raw).strip("._-") or f"attachment-{attachment.index}"
    return f"{attachment.index}-{safe}"


async def prepare_font_directory(
    video_path: Path,
    attachments: list[AttachmentStream],
    fonts_dir: Path,
    *,
    cache_dir: Path,
    file_id: str,
    ffmpeg_binary: str = "ffmpeg",
) -> Path | None:
    """Extract every font attachment into ``fonts_dir`` for libass.

    Returns the directory when at least one font was extracted, otherwise
    ``None``. One broken attachment must not stop the others or the transcode.
    """
    fonts = [attachment for attachment in attachments if attachment.is_font]
    if not fonts:
        return None

    await asyncio.to_thread(fonts_dir.mkdir, parents=True, exist_ok=True)
    await ensure_attachments(
        video_path,
        fonts,
        cache_dir,
        file_id,
        ffmpeg_binary=ffmpeg_binary,
    )
    extracted = 0
    for attachment in fonts:
        try:
            cached = await extract_attachment(
                video_path,
                attachment,
                attachment_cache_path(cache_dir, file_id, attachment.index),
                ffmpeg_binary=ffmpeg_binary,
            )
            destination = fonts_dir / font_filename(attachment)
            if not destination.exists():
                await asyncio.to_thread(_link_or_copy, cached, destination)
            extracted += 1
        except AttachmentExtractionError as exc:
            logger.warning(
                "failed to extract font attachment %s from %s: %s",
                attachment.index,
                video_path,
                exc,
            )
    return fonts_dir if extracted else None


def _link_or_copy(source: Path, destination: Path) -> None:
    try:
        os.link(source, destination)
    except OSError:
        shutil.copyfile(source, destination)


__all__ = [
    "EXTRACT_TIMEOUT_SECONDS",
    "AttachmentExtractionError",
    "attachment_cache_path",
    "build_dump_attachments_command",
    "ensure_attachments",
    "extract_attachment",
    "font_filename",
    "prepare_font_directory",
]
