"""Unit tests for chapter-title media segment classification."""

from __future__ import annotations

from app.services.media.probe import ProbeChapter
from app.services.media.segments import classify_chapter_title, segments_from_chapters


def test_classify_chapter_title_recognizes_standard_markers() -> None:
    assert classify_chapter_title("Intro") == "intro"
    assert classify_chapter_title("Opening Credits") == "intro"
    assert classify_chapter_title("OP 1") == "intro"
    assert classify_chapter_title("Title Sequence") == "intro"
    assert classify_chapter_title("End Credits") == "outro"
    assert classify_chapter_title("Outro") == "outro"
    assert classify_chapter_title("ED") == "outro"
    assert classify_chapter_title("Previously on Hearth") == "recap"
    assert classify_chapter_title("Recap") == "recap"
    assert classify_chapter_title("Next Episode Preview") == "preview"
    assert classify_chapter_title("Teaser") == "preview"
    assert classify_chapter_title("Commercial Break") == "commercial"
    assert classify_chapter_title("Ad Break") == "commercial"


def test_classify_chapter_title_ignores_regular_chapters() -> None:
    assert classify_chapter_title(None) is None
    assert classify_chapter_title("") is None
    assert classify_chapter_title("   ") is None
    assert classify_chapter_title("Chapter 1") is None
    assert classify_chapter_title("The Arrival") is None
    assert classify_chapter_title("Opera House") is None


def test_segments_from_chapters_sorts_and_falls_back_for_missing_ends() -> None:
    chapters = [
        {"index": 2, "start_seconds": 1200.0, "end_seconds": 0.0, "title": "End Credits"},
        {"index": 0, "start_seconds": 0.0, "end_seconds": 30.0, "title": "Recap"},
        {"index": 1, "start_seconds": 30.0, "end_seconds": 0.0, "title": "Opening"},
        {"index": 3, "start_seconds": 120.0, "end_seconds": 600.0, "title": "Act 1"},
    ]

    segments = segments_from_chapters(chapters, duration_seconds=1300.0)
    assert [(s.type, s.start_seconds, s.end_seconds) for s in segments] == [
        ("recap", 0.0, 30.0),
        ("intro", 30.0, 120.0),
        ("outro", 1200.0, 1300.0),
    ]


def test_segments_from_chapters_accepts_probe_chapter_models() -> None:
    chapters = [
        ProbeChapter(index=0, start_seconds=5.0, end_seconds=95.0, title="Intro"),
        ProbeChapter(index=1, start_seconds=95.0, end_seconds=1000.0, title="Main Feature"),
    ]

    segments = segments_from_chapters(chapters)
    assert len(segments) == 1
    assert segments[0].type == "intro"
    assert segments[0].start_seconds == 5.0
    assert segments[0].end_seconds == 95.0
    assert segments[0].title == "Intro"
