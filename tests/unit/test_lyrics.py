"""Unit tests for lyric parsing, sidecar discovery, and embedded tag reading."""

import struct
from pathlib import Path

from mutagen.flac import FLAC
from mutagen.id3 import ID3, SYLT, TIT2, USLT
from mutagen.mp4 import MP4

from app.services.lyrics import load_track_lyrics, parse_lyrics_text
from app.services.media.tags import read_audio_tags
from app.services.scanner.walker import find_sidecar_lyrics


def _create_mp3(path: Path) -> None:
    frame = b"\xff\xfb\x90\x00" + (b"\x00" * 413)
    path.write_bytes(frame * 5)


def _create_flac(path: Path) -> None:
    header = b"fLaC\x80\x00\x00\x22"
    streaminfo = struct.pack(">HH", 4096, 4096) + b"\x00\x00\x00\x00\x00\x00"
    sr_chan_bps_samples = (44100 << 44) | (1 << 41) | (15 << 36) | 44100
    streaminfo += sr_chan_bps_samples.to_bytes(8, "big") + (b"\x00" * 16)
    path.write_bytes(header + streaminfo)


def _create_m4a(path: Path) -> None:
    ftyp = b"\x00\x00\x00\x20ftypM4A \x00\x00\x00\x00M4A mp42isom\x00\x00\x00\x00"
    moov = b"\x00\x00\x00\x08moov"
    path.write_bytes(ftyp + moov)


def test_parse_synced_lrc_with_metadata_and_multiple_stamps() -> None:
    parsed = parse_lyrics_text(
        "[ti:Song]\n"
        "[ar:Artist]\n"
        "[offset:+120]\n"
        "[00:01.00]First line\n"
        "[00:05.50][00:07.00]Repeated line\n"
        "[01:02]No fraction\n",
        "sidecar",
    )
    assert parsed is not None
    assert parsed.source == "sidecar"
    assert parsed.synced is True
    assert [(line.time_seconds, line.text) for line in parsed.lines] == [
        (1.0, "First line"),
        (5.5, "Repeated line"),
        (7.0, "Repeated line"),
        (62.0, "No fraction"),
    ]


def test_parse_enhanced_lrc_word_tags() -> None:
    parsed = parse_lyrics_text("[00:01.00]<00:01.00>Word <00:01.50>timed\n", "embedded")
    assert parsed is not None
    assert parsed.lines[0].text == "Word timed"


def test_parse_plain_lyrics() -> None:
    parsed = parse_lyrics_text("Line one\n\nLine two\n", "embedded")
    assert parsed is not None
    assert parsed.synced is False
    assert [(line.time_seconds, line.text) for line in parsed.lines] == [
        (None, "Line one"),
        (None, "Line two"),
    ]


def test_parse_empty_and_metadata_only_return_none() -> None:
    assert parse_lyrics_text("", "sidecar") is None
    assert parse_lyrics_text("[ti:Only Title]\n", "sidecar") is None
    assert parse_lyrics_text("   \n\n", "embedded") is None


def test_find_sidecar_lyrics_prefers_exact_match(tmp_path: Path) -> None:
    song = tmp_path / "01 - Song.mp3"
    song.write_bytes(b"audio")
    (tmp_path / "01 - Song.en.lrc").write_text("[00:01.00]EN", encoding="utf-8")
    (tmp_path / "01 - Song.lrc").write_text("[00:01.00]Exact", encoding="utf-8")
    (tmp_path / "other.lrc").write_text("[00:01.00]Other", encoding="utf-8")

    found = find_sidecar_lyrics(song)
    assert [Path(p).name for p in found] == ["01 - Song.lrc", "01 - Song.en.lrc"]


def test_sidecar_wins_over_embedded(tmp_path: Path) -> None:
    song = tmp_path / "song.mp3"
    _create_mp3(song)
    tag = ID3()
    tag.add(TIT2(encoding=3, text=["Song"]))
    tag.add(USLT(encoding=3, lang="eng", desc="", text="Embedded words"))
    tag.save(str(song))
    (tmp_path / "song.lrc").write_text("[00:02.00]Sidecar line\n", encoding="utf-8")

    parsed = load_track_lyrics(song)
    assert parsed is not None
    assert parsed.source == "sidecar"
    assert parsed.synced is True
    assert parsed.lines[0].text == "Sidecar line"


def test_embedded_uslt_lrc_text(tmp_path: Path) -> None:
    song = tmp_path / "song.mp3"
    _create_mp3(song)
    tag = ID3()
    tag.add(USLT(encoding=3, lang="eng", desc="", text="[00:03.00]Synced words\n"))
    tag.save(str(song))

    assert read_audio_tags(song).lyrics == "[00:03.00]Synced words"
    parsed = load_track_lyrics(song)
    assert parsed is not None
    assert parsed.source == "embedded"
    assert parsed.synced is True
    assert parsed.lines[0].time_seconds == 3.0


def test_embedded_sylt_milliseconds_become_lrc(tmp_path: Path) -> None:
    song = tmp_path / "song.mp3"
    _create_mp3(song)
    tag = ID3()
    tag.add(
        SYLT(
            encoding=3,
            lang="eng",
            desc="",
            format=2,
            type=1,
            text=[("First", 1000), ("Second", 62500)],
        )
    )
    tag.save(str(song))

    parsed = load_track_lyrics(song)
    assert parsed is not None
    assert parsed.synced is True
    assert [(line.time_seconds, line.text) for line in parsed.lines] == [
        (1.0, "First"),
        (62.5, "Second"),
    ]


def test_embedded_vorbis_and_mp4_lyrics(tmp_path: Path) -> None:
    flac = tmp_path / "song.flac"
    _create_flac(flac)
    audio = FLAC(str(flac))
    audio["lyrics"] = "Vorbis words"
    audio.save()
    assert read_audio_tags(flac).lyrics == "Vorbis words"

    m4a = tmp_path / "song.m4a"
    _create_m4a(m4a)
    mp4 = MP4(str(m4a))
    mp4["\xa9lyr"] = ["[00:04.00]MP4 words"]
    mp4.save()
    parsed = load_track_lyrics(m4a)
    assert parsed is not None
    assert parsed.source == "embedded"
    assert parsed.lines[0].text == "MP4 words"


def test_no_lyrics_anywhere(tmp_path: Path) -> None:
    song = tmp_path / "song.mp3"
    _create_mp3(song)
    assert load_track_lyrics(song) is None
