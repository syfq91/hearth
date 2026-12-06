"""Classify embedded chapter markers into typed media segments.

Phase 1 derives segments directly from ``ffprobe`` chapter titles stored in
``streams_json["chapters"]`` without extra media analysis or database tables.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

MediaSegmentType = Literal["intro", "outro", "recap", "preview", "commercial"]

_SEGMENT_RULES: tuple[tuple[MediaSegmentType, re.Pattern[str]], ...] = (
    (
        "intro",
        re.compile(
            r"\b(intro(?:duction)?|opening(?:\s+(?:credits?|theme))?|title\s+sequence|main\s+titles?|op(?:\s*\d+)?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "outro",
        re.compile(
            r"\b(end[\s_-]*credits?|credits?|outro|ending(?:\s+(?:credits?|theme))?|ed(?:\s*\d+)?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "recap",
        re.compile(
            r"\b(recap|previously(?:\s+on)?|last\s+time)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "preview",
        re.compile(
            r"\b(preview|next\s+(?:episode|time|on)|sneak\s+peek|teaser)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "commercial",
        re.compile(
            r"\b(commercials?|ad\s*break|advert(?:isement)?|sponsor)\b",
            re.IGNORECASE,
        ),
    ),
)


@dataclass(frozen=True)
class MediaSegment:
    """A classified time range within a media file."""

    type: MediaSegmentType
    start_seconds: float
    end_seconds: float
    title: str | None = None


def _field(chapter: Any, key: str) -> Any:
    if isinstance(chapter, Mapping):
        return chapter.get(key)
    return getattr(chapter, key, None)


def _finite_non_negative(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    fval = float(value)
    if not math.isfinite(fval) or fval < 0:
        return None
    return fval


def classify_chapter_title(title: str | None) -> MediaSegmentType | None:
    """Map a chapter title to a segment type, or ``None`` if unrecognized."""
    if not title or not title.strip():
        return None
    for seg_type, pattern in _SEGMENT_RULES:
        if pattern.search(title):
            return seg_type
    return None


def segments_from_chapters(
    chapters: Sequence[Any],
    *,
    duration_seconds: float | None = None,
) -> list[MediaSegment]:
    """Extract classified media segments from probe chapters.

    Chapters are sorted by ``start_seconds``. If a chapter lacks a valid
    ``end_seconds`` greater than ``start_seconds``, the next chapter's start
    (or ``duration_seconds`` for the final chapter) is used as the end bound.
    """
    parsed: list[tuple[float, float | None, str | None]] = []
    for chapter in chapters:
        start = _finite_non_negative(_field(chapter, "start_seconds"))
        if start is None:
            continue
        end = _finite_non_negative(_field(chapter, "end_seconds"))
        raw_title = _field(chapter, "title")
        title = raw_title if isinstance(raw_title, str) else None
        parsed.append((start, end, title))

    parsed.sort(key=lambda item: item[0])

    total_duration = _finite_non_negative(duration_seconds)
    result: list[MediaSegment] = []
    for index, (start, end, title) in enumerate(parsed):
        seg_type = classify_chapter_title(title)
        if seg_type is None:
            continue

        resolved_end = end if end is not None and end > start else None
        if resolved_end is None:
            if index + 1 < len(parsed) and parsed[index + 1][0] > start:
                resolved_end = parsed[index + 1][0]
            elif total_duration is not None and total_duration > start:
                resolved_end = total_duration

        if resolved_end is None or resolved_end <= start:
            continue

        result.append(
            MediaSegment(
                type=seg_type,
                start_seconds=start,
                end_seconds=resolved_end,
                title=title,
            )
        )

    return result
