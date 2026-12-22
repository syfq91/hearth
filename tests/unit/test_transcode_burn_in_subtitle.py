"""Unit tests for embedded subtitle extraction prior to burn-in."""

from pathlib import Path
from unittest.mock import AsyncMock, patch

from app.core.config import Settings
from app.services.media.probe import ProbeStream
from app.services.subtitles import (
    EmbeddedSubtitleTrack,
    embedded_subtitle_cache_dir,
    embedded_subtitle_cache_path,
)
from app.services.transcode.decision import TranscodePlan
from app.services.transcode.session import TranscodeSession


def _session(tmp_path: Path, source_file: Path, codec_name: str) -> TranscodeSession:
    plan = TranscodePlan(
        mode="transcode_hls",
        video_action="transcode",
        video_codec="libx264",
        audio_action="copy",
        audio_codec="aac",
        audio_channels=2,
        subtitle_action="burn_in",
        subtitle_stream_index=0,
        subtitle_is_bitmap=False,
        hwaccel="none",
    )
    return TranscodeSession(
        session_id="burn-in-sub",
        user_id="user",
        item_id="item",
        file_id="file-1",
        input_path=source_file,
        output_dir=tmp_path / "out",
        plan=plan,
        settings=Settings(transcode_dir=tmp_path),
        source_subtitle=ProbeStream(index=2, codec_type="subtitle", codec_name=codec_name),
    )


async def test_prepare_burn_in_subtitle_extracts_ass_not_vtt(tmp_path: Path) -> None:
    source_file = tmp_path / "anime.mkv"
    source_file.write_bytes(b"fake-mkv")
    stat = source_file.stat()
    cache_dir = embedded_subtitle_cache_dir(
        tmp_path / "subtitles", "file-1", stat.st_mtime, stat.st_size
    )
    ass_path = embedded_subtitle_cache_path(cache_dir, 0, "ass")

    async def fake_ensure(
        _path: Path, tracks: list[EmbeddedSubtitleTrack], _dir: Path, **_: object
    ) -> None:
        assert tracks == [EmbeddedSubtitleTrack(ordinal=0, formats=("ass",))]
        ass_path.parent.mkdir(parents=True, exist_ok=True)
        ass_path.write_text("[Script Info]\nTitle: test\n", encoding="utf-8")

    session = _session(tmp_path, source_file, "ass")
    with patch("app.services.transcode.session.ensure_embedded_subtitles", side_effect=fake_ensure):
        result = await session._prepare_burn_in_subtitle()

    assert result == ass_path


async def test_prepare_burn_in_subtitle_ignores_stale_vtt_cache_for_ssa(tmp_path: Path) -> None:
    source_file = tmp_path / "anime.mkv"
    source_file.write_bytes(b"fake-mkv")
    stat = source_file.stat()
    cache_dir = embedded_subtitle_cache_dir(
        tmp_path / "subtitles", "file-1", stat.st_mtime, stat.st_size
    )
    vtt_path = embedded_subtitle_cache_path(cache_dir, 0, "vtt")
    ass_path = embedded_subtitle_cache_path(cache_dir, 0, "ass")
    vtt_path.parent.mkdir(parents=True, exist_ok=True)
    vtt_path.write_text("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nHi\n", encoding="utf-8")

    async def fake_ensure(
        _path: Path, tracks: list[EmbeddedSubtitleTrack], _dir: Path, **_: object
    ) -> None:
        assert tracks == [EmbeddedSubtitleTrack(ordinal=0, formats=("ass",))]
        ass_path.write_text("[Script Info]\nTitle: test\n", encoding="utf-8")

    session = _session(tmp_path, source_file, "ssa")
    with patch("app.services.transcode.session.ensure_embedded_subtitles", side_effect=fake_ensure):
        result = await session._prepare_burn_in_subtitle()

    assert result == ass_path


async def test_prepare_burn_in_subtitle_falls_back_to_container_when_ass_missing(
    tmp_path: Path,
) -> None:
    source_file = tmp_path / "anime.mkv"
    source_file.write_bytes(b"fake-mkv")
    stat = source_file.stat()
    cache_dir = embedded_subtitle_cache_dir(
        tmp_path / "subtitles", "file-1", stat.st_mtime, stat.st_size
    )
    vtt_path = embedded_subtitle_cache_path(cache_dir, 0, "vtt")
    vtt_path.parent.mkdir(parents=True, exist_ok=True)
    vtt_path.write_text("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nHi\n", encoding="utf-8")

    ensure_mock = AsyncMock()
    session = _session(tmp_path, source_file, "ass")
    with patch("app.services.transcode.session.ensure_embedded_subtitles", new=ensure_mock):
        result = await session._prepare_burn_in_subtitle()

    ensure_mock.assert_awaited_once()
    assert result is None


async def test_prepare_burn_in_subtitle_extracts_vtt_for_subrip(tmp_path: Path) -> None:
    source_file = tmp_path / "movie.mkv"
    source_file.write_bytes(b"fake-mkv")
    stat = source_file.stat()
    cache_dir = embedded_subtitle_cache_dir(
        tmp_path / "subtitles", "file-1", stat.st_mtime, stat.st_size
    )
    vtt_path = embedded_subtitle_cache_path(cache_dir, 0, "vtt")

    async def fake_ensure(
        _path: Path, tracks: list[EmbeddedSubtitleTrack], _dir: Path, **_: object
    ) -> None:
        assert tracks == [EmbeddedSubtitleTrack(ordinal=0, formats=("vtt",))]
        vtt_path.parent.mkdir(parents=True, exist_ok=True)
        vtt_path.write_text("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nHi\n", encoding="utf-8")

    session = _session(tmp_path, source_file, "subrip")
    with patch("app.services.transcode.session.ensure_embedded_subtitles", side_effect=fake_ensure):
        result = await session._prepare_burn_in_subtitle()

    assert result == vtt_path
