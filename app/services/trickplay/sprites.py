"""Pure path and coordinate helpers for trickplay sprites.

These functions do no I/O and never open files, so they can be unit tested and
used by both the job handler and the serving route with identical rules.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

_HASH = re.compile(r"^[0-9a-f]{16,128}$")
_SAFE_ID = re.compile(r"[^0-9A-Za-z-]")


def cache_key(partial_hash: str | None, interval_seconds: int) -> str:
    """Identify a sprite by file content hash plus sampling interval."""
    value = partial_hash.lower() if partial_hash else ""
    if not _HASH.fullmatch(value):
        value = "unknown"
    return f"{value}-{interval_seconds}s"


def sprite_dir(root: Path, file_id: str, partial_hash: str | None, interval_seconds: int) -> Path:
    """Return the cache directory for one file/hash/interval combination."""
    safe_id = _SAFE_ID.sub("", file_id)[:36] or "unknown"
    return root / "trickplay" / safe_id / cache_key(partial_hash, interval_seconds)


def is_within(root: Path, candidate: Path) -> bool:
    """True when ``candidate`` resolves inside ``root``."""
    return candidate.resolve().is_relative_to(root.resolve())


def frame_count(duration_seconds: float, interval_seconds: int, max_frames: int) -> int:
    """Number of frames for a file, or 0 when it exceeds the configured cap."""
    if duration_seconds <= 0 or interval_seconds <= 0 or max_frames <= 0:
        return 0
    count = math.ceil(duration_seconds / interval_seconds)
    return count if count <= max_frames else 0


def sprite_rows(count: int, columns: int) -> int:
    """Grid rows needed to hold ``count`` frames."""
    if count <= 0 or columns <= 0:
        return 0
    return math.ceil(count / columns)


def frame_index(seconds: float, interval_seconds: int, count: int) -> int | None:
    """Sprite frame containing ``seconds``, or None when outside the sprite."""
    if seconds < 0 or interval_seconds <= 0 or count <= 0:
        return None
    index = int(seconds // interval_seconds)
    return index if index < count else None


def frame_position(index: int, columns: int, width: int, height: int) -> tuple[int, int]:
    """Pixel offset of a frame inside the sprite sheet."""
    if index < 0 or columns <= 0:
        return (0, 0)
    return ((index % columns) * width, (index // columns) * height)
