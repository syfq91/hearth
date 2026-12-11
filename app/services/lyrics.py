"""Lyrics loading and LRC parsing for music tracks.

Lyrics are read live on each request, like sidecar subtitles: a same-stem
``.lrc`` sidecar wins over lyrics embedded in the audio tags, and adding,
editing, or deleting a sidecar takes effect without a rescan. Embedded
lyrics come from the mutagen tag reader (``AudioTags.lyrics``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from app.services.media.tags import read_audio_tags
from app.services.scanner.walker import find_sidecar_lyrics

# A same-stem .lrc next to a 200 MB FLAC is a few KiB; anything larger is
# not lyrics and must not become a large API response.
MAX_LYRICS_BYTES = 512 * 1024

LyricsSource = Literal["sidecar", "embedded"]

_TIMESTAMP = re.compile(r"\[(\d+):(\d{1,2})(?:[.:](\d{1,3}))?\]")
_WORD_TAG = re.compile(r"<\d+:\d{1,2}(?:[.:]\d{1,3})?>")
_META_LINE = re.compile(r"^\[[A-Za-z#][^\]]*:\s*[^\]]*\]\s*$")


@dataclass(frozen=True)
class LyricLine:
    """One lyric line; ``time_seconds`` is None for unsynced lyrics."""

    time_seconds: float | None
    text: str


@dataclass(frozen=True)
class ParsedLyrics:
    """Parsed lyrics with their origin and whether timestamps are present."""

    source: LyricsSource
    synced: bool
    lines: tuple[LyricLine, ...]


def _timestamp_seconds(minutes: str, seconds: str, fraction: str | None) -> float:
    millis = int(fraction.ljust(3, "0")) if fraction else 0
    return int(minutes) * 60 + int(seconds) + millis / 1000


def _clean_line_text(raw: str) -> str:
    return _WORD_TAG.sub("", raw).strip()


def parse_lyrics_text(text: str, source: LyricsSource) -> ParsedLyrics | None:
    """Parse LRC or plain lyric text into lines, or None when it has no text."""
    lines: list[LyricLine] = []
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")

    for raw in normalized.split("\n"):
        stamps: list[float] = []
        pos = 0
        while match := _TIMESTAMP.match(raw, pos):
            stamps.append(_timestamp_seconds(*match.groups()))
            pos = match.end()

        if stamps:
            line_text = _clean_line_text(raw[pos:])
            lines.extend(LyricLine(time_seconds=stamp, text=line_text) for stamp in stamps)
            continue

        if _META_LINE.match(raw.strip()):
            continue
        line_text = _clean_line_text(raw)
        if line_text:
            lines.append(LyricLine(time_seconds=None, text=line_text))

    if not any(line.text for line in lines):
        return None
    synced = any(line.time_seconds is not None for line in lines)
    return ParsedLyrics(source=source, synced=synced, lines=tuple(lines))


def decode_lyrics_bytes(data: bytes) -> str:
    """Decode lyrics bytes, tolerating UTF-8 (with BOM) and Windows-1252."""
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _read_sidecar(path: Path) -> str | None:
    try:
        if path.stat().st_size > MAX_LYRICS_BYTES:
            return None
        return decode_lyrics_bytes(path.read_bytes())
    except OSError:
        return None


def load_track_lyrics(audio_path: Path | str) -> ParsedLyrics | None:
    """Load lyrics for one audio file: same-stem ``.lrc`` first, then tags."""
    target = Path(audio_path)
    for sidecar in find_sidecar_lyrics(target):
        text = _read_sidecar(Path(sidecar))
        if text is None:
            continue
        parsed = parse_lyrics_text(text, "sidecar")
        if parsed is not None:
            return parsed

    embedded = read_audio_tags(target).lyrics
    if embedded:
        return parse_lyrics_text(embedded, "embedded")
    return None
