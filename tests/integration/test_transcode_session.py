"""Integration tests for the transcode session manager and supervisor."""

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from app.core.config import Settings
from app.core.errors import TranscodeCapacityExceededError
from app.services.transcode.decision import TranscodePlan
from app.services.transcode.session import SessionManager


def _sample_plan(hw: bool = False) -> TranscodePlan:
    return TranscodePlan(
        mode="transcode_hls",
        video_action="transcode",
        video_codec="h264_vaapi" if hw else "libx264",
        audio_action="transcode",
        audio_codec="aac",
        audio_channels=2,
        subtitle_action="none",
        hwaccel="vaapi" if hw else "none",
    )


class MockProcess:
    """Mock subprocess simulating ffmpeg with stderr streaming."""

    def __init__(self, exit_code: int = 0, stderr_lines: list[bytes] | None = None) -> None:
        self.returncode: int | None = None
        self._exit_code = exit_code
        self._lines = stderr_lines or [
            b"frame=  100 fps= 45.2 q=24.0 size=N/A time=00:00:04.16 bitrate=N/A speed=1.88x\n",
            b"",
        ]
        self._idx = 0
        self.stderr = self

    async def readline(self) -> bytes:
        if self._idx < len(self._lines):
            line = self._lines[self._idx]
            self._idx += 1
            if self._idx >= len(self._lines):
                self.returncode = self._exit_code
            return line
        self.returncode = self._exit_code
        return b""

    async def wait(self) -> int:
        self.returncode = self._exit_code
        return self.returncode

    def terminate(self) -> None:
        self.returncode = -15

    def kill(self) -> None:
        self.returncode = -9


@pytest.mark.asyncio
async def test_startup_sweep(tmp_path: Path) -> None:
    transcode_dir = tmp_path / "transcode"
    transcode_dir.mkdir()
    (transcode_dir / "session_1").mkdir()
    (transcode_dir / "session_2").mkdir()
    (transcode_dir / "session_1" / "seg_000.m4s").write_bytes(b"data")
    (transcode_dir / "subtitles").mkdir()
    (transcode_dir / "subtitles" / "cached.vtt").write_text("WEBVTT\n")
    (transcode_dir / "fonts").mkdir()
    (transcode_dir / "fonts" / "font.ttf").write_bytes(b"font")

    settings = Settings(transcode_dir=transcode_dir)
    manager = SessionManager(settings)

    cleaned = manager.startup_sweep()
    assert cleaned == 2
    assert not (transcode_dir / "session_1").exists()
    assert not (transcode_dir / "session_2").exists()
    assert (transcode_dir / "subtitles" / "cached.vtt").exists()
    assert (transcode_dir / "fonts" / "font.ttf").exists()


@pytest.mark.asyncio
async def test_session_lifecycle_and_progress(tmp_path: Path) -> None:
    transcode_dir = tmp_path / "transcode"
    settings = Settings(transcode_dir=transcode_dir)
    manager = SessionManager(settings)

    mock_proc = MockProcess(
        exit_code=0,
        stderr_lines=[
            b"frame=  250 fps= 59.8 size=N/A time=00:00:10.20 bitrate=N/A speed=2.12x\n",
            b"",
        ],
    )

    with patch("asyncio.create_subprocess_exec", new=AsyncMock(return_value=mock_proc)):
        session = await manager.create_session(
            user_id="user_1",
            item_id="item_1",
            file_id="file_1",
            input_path=Path("/media/movie.mp4"),
            plan=_sample_plan(hw=False),
        )

        assert session.id in manager.sessions
        # Wait a tick for stderr reader
        await asyncio.sleep(0.05)
        assert session.frame == 250
        assert session.fps == 59.8
        assert session.speed == "2.12x"

        # Stop session
        stopped = await manager.stop_session(session.id)
        assert stopped is True
        assert session.id not in manager.sessions
        assert not session.output_dir.exists()


@pytest.mark.asyncio
async def test_concurrency_cap_enforcement(tmp_path: Path) -> None:
    transcode_dir = tmp_path / "transcode"
    settings = Settings(
        transcode_dir=transcode_dir,
        transcode_max_hw_sessions=1,
        transcode_max_sw_sessions=1,
    )
    manager = SessionManager(settings)

    mock_proc = MockProcess(exit_code=0, stderr_lines=[b"running\n"])

    with patch("asyncio.create_subprocess_exec", new=AsyncMock(return_value=mock_proc)):
        # 1. HW session
        s1 = await manager.create_session(
            user_id="user_1",
            item_id="item_1",
            file_id="file_1",
            input_path=Path("/media/movie.mp4"),
            plan=_sample_plan(hw=True),
        )
        assert s1.is_hardware is True

        # Second HW session exceeds cap
        with pytest.raises(TranscodeCapacityExceededError) as exc_info:
            await manager.create_session(
                user_id="user_2",
                item_id="item_2",
                file_id="file_2",
                input_path=Path("/media/movie2.mp4"),
                plan=_sample_plan(hw=True),
            )
        assert exc_info.value.status_code == 503
        assert exc_info.value.headers.get("Retry-After") == "5"

        # SW session succeeds (separate cap)
        s_sw = await manager.create_session(
            user_id="user_3",
            item_id="item_3",
            file_id="file_3",
            input_path=Path("/media/movie3.mp4"),
            plan=_sample_plan(hw=False),
        )
        assert s_sw.is_hardware is False

        # Second SW session exceeds cap
        with pytest.raises(TranscodeCapacityExceededError) as exc_sw:
            await manager.create_session(
                user_id="user_4",
                item_id="item_4",
                file_id="file_4",
                input_path=Path("/media/movie4.mp4"),
                plan=_sample_plan(hw=False),
            )
        assert exc_sw.value.status_code == 503

        await manager.stop_all()


@pytest.mark.asyncio
async def test_automatic_hardware_to_software_fallback(tmp_path: Path) -> None:
    transcode_dir = tmp_path / "transcode"
    settings = Settings(transcode_dir=transcode_dir)
    manager = SessionManager(settings)

    failing_hw_proc = MockProcess(
        exit_code=1,
        stderr_lines=[b"libva error: vaCreateContext failed\n", b""],
    )
    successful_sw_proc = MockProcess(
        exit_code=0,
        stderr_lines=[b"frame= 50 fps= 30.0 speed=1.0x\n", b""],
    )

    call_count = 0

    async def mock_subproc(*args, **kwargs) -> MockProcess:  # noqa: ANN002, ANN003
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return failing_hw_proc
        return successful_sw_proc

    with patch("asyncio.create_subprocess_exec", new=AsyncMock(side_effect=mock_subproc)):
        session = await manager.create_session(
            user_id="user_1",
            item_id="item_1",
            file_id="file_1",
            input_path=Path("/media/movie.mp4"),
            plan=_sample_plan(hw=True),
        )

        assert session.is_hardware is True
        # Wait a tick for stderr processing and automatic fallback
        await asyncio.sleep(0.1)

        # After failure, fallback happened
        assert session.has_fallen_back is True
        assert session.is_hardware is False
        assert session.plan.hwaccel == "none"
        assert session.plan.video_codec == "libx264"
        assert call_count == 2

        await manager.stop_all()


@pytest.mark.asyncio
async def test_session_seeking(tmp_path: Path) -> None:
    transcode_dir = tmp_path / "transcode"
    settings = Settings(transcode_dir=transcode_dir)
    manager = SessionManager(settings)

    mock_proc = MockProcess(exit_code=0, stderr_lines=[b"frame= 10\n"])

    with patch("asyncio.create_subprocess_exec", new=AsyncMock(return_value=mock_proc)):
        session = await manager.create_session(
            user_id="user_1",
            item_id="item_1",
            file_id="file_1",
            input_path=Path("/media/movie.mp4"),
            plan=_sample_plan(hw=False),
            start_offset=0.0,
        )

        # Seek to 60 seconds. With a 2s opener the grid is 2, 6, 10, ..., so
        # 60s falls in segment 15, which begins at 2 + 14 * 4 = 58s.
        await session.seek(60.0)
        assert session.start_offset == 60.0
        assert "-ss" in session.cmd
        assert session.cmd[session.cmd.index("-ss") + 1] == "58"

        await manager.stop_all()


@pytest.mark.asyncio
async def test_user_revocation_stops_sessions(tmp_path: Path) -> None:
    transcode_dir = tmp_path / "transcode"
    settings = Settings(transcode_dir=transcode_dir)
    manager = SessionManager(settings)

    mock_proc = MockProcess(exit_code=0, stderr_lines=[b"running\n"])

    with patch("asyncio.create_subprocess_exec", new=AsyncMock(return_value=mock_proc)):
        await manager.create_session(
            user_id="user_target",
            item_id="item_1",
            file_id="file_1",
            input_path=Path("/media/movie1.mp4"),
            plan=_sample_plan(hw=False),
        )
        await manager.create_session(
            user_id="user_other",
            item_id="item_2",
            file_id="file_2",
            input_path=Path("/media/movie2.mp4"),
            plan=_sample_plan(hw=False),
        )

        assert len(manager.sessions) == 2
        stopped_count = await manager.stop_user_sessions("user_target")
        assert stopped_count == 1
        assert len(manager.sessions) == 1
        assert list(manager.sessions.values())[0].user_id == "user_other"

        await manager.stop_all()


@pytest.mark.asyncio
async def test_active_request_accounting_success_and_exception(tmp_path: Path) -> None:
    transcode_dir = tmp_path / "transcode"
    settings = Settings(transcode_dir=transcode_dir)
    manager = SessionManager(settings)

    mock_proc = MockProcess(exit_code=0, stderr_lines=[b"running\n"])
    with patch("asyncio.create_subprocess_exec", new=AsyncMock(return_value=mock_proc)):
        session = await manager.create_session(
            user_id="user_1",
            item_id="item_1",
            file_id="file_1",
            input_path=Path("/media/movie1.mp4"),
            plan=_sample_plan(hw=False),
        )

        assert session.active_request_count == 0

        # Success case
        async with session.track_request():
            assert session.active_request_count == 1
        assert session.active_request_count == 0

        # Exception case
        with pytest.raises(RuntimeError):
            async with session.track_request():
                assert session.active_request_count == 1
                raise RuntimeError("simulated error during segment handling")
        assert session.active_request_count == 0

        # Count never goes negative
        session.decrement_request()
        session.decrement_request()
        assert session.active_request_count == 0

        await manager.stop_all()


@pytest.mark.asyncio
async def test_idle_reaper_skips_active_requests(tmp_path: Path) -> None:
    from datetime import timedelta

    from app.db.base import utcnow

    transcode_dir = tmp_path / "transcode"
    settings = Settings(transcode_dir=transcode_dir, transcode_idle_timeout_seconds=60.0)
    manager = SessionManager(settings)

    mock_proc1 = MockProcess(exit_code=0, stderr_lines=[b"running\n"])
    mock_proc2 = MockProcess(exit_code=0, stderr_lines=[b"running\n"])

    with patch("asyncio.create_subprocess_exec", side_effect=[mock_proc1, mock_proc2]):
        session_active = await manager.create_session(
            user_id="user_1",
            item_id="item_1",
            file_id="file_1",
            input_path=Path("/media/movie1.mp4"),
            plan=_sample_plan(hw=False),
        )
        session_idle = await manager.create_session(
            user_id="user_2",
            item_id="item_2",
            file_id="file_2",
            input_path=Path("/media/movie2.mp4"),
            plan=_sample_plan(hw=False),
        )

        # Mark both sessions as last active 70 seconds ago (> 60s idle timeout)
        stale_time = utcnow() - timedelta(seconds=70)
        session_active.last_activity_at = stale_time
        session_idle.last_activity_at = stale_time

        # Simulate an in-flight request on session_active
        session_active.increment_request()
        assert session_active.active_request_count == 1
        assert session_idle.active_request_count == 0

        # Run reap pass
        reaped = await manager.reap_idle_sessions()
        assert session_idle.id in reaped
        assert session_active.id not in reaped
        assert session_active.id in manager.sessions
        assert session_idle.id not in manager.sessions

        # Now finish the active request and reap again
        session_active.decrement_request()
        assert session_active.active_request_count == 0

        # Mark as stale again to simulate idle timeout passing after request finished
        session_active.last_activity_at = stale_time

        reaped_second = await manager.reap_idle_sessions()
        assert session_active.id in reaped_second
        assert session_active.id not in manager.sessions

        await manager.stop_all()


@pytest.mark.asyncio
async def test_idle_reaper_timeouts_hls_vs_progressive(tmp_path: Path) -> None:
    from datetime import timedelta

    from app.db.base import utcnow

    transcode_dir = tmp_path / "transcode"
    settings = Settings(transcode_dir=transcode_dir, transcode_idle_timeout_seconds=60.0)
    manager = SessionManager(settings)

    mock_proc1 = MockProcess(exit_code=0, stderr_lines=[b"running\n"])
    mock_proc2 = MockProcess(exit_code=0, stderr_lines=[b"running\n"])

    with patch("asyncio.create_subprocess_exec", side_effect=[mock_proc1, mock_proc2]):
        session_hls = await manager.create_session(
            user_id="user_1",
            item_id="item_1",
            file_id="file_1",
            input_path=Path("/media/movie1.mp4"),
            plan=_sample_plan(hw=False),
        )
        session_prog = await manager.create_session(
            user_id="user_2",
            item_id="item_2",
            file_id="file_2",
            input_path=Path("/media/movie2.mp4"),
            plan=_sample_plan(hw=False),
        )
        session_prog.is_progressive = True

        # Set both sessions to 15 seconds ago
        # 15s > 10s (progressive timeout) but < 60s (HLS timeout)
        activity_time = utcnow() - timedelta(seconds=15)
        session_hls.last_activity_at = activity_time
        session_prog.last_activity_at = activity_time

        reaped = await manager.reap_idle_sessions()
        assert session_prog.id in reaped
        assert session_hls.id not in reaped
        assert session_hls.id in manager.sessions

        await manager.stop_all()


def _remux_plan() -> TranscodePlan:
    return TranscodePlan(
        mode="remux_hls",
        video_action="copy",
        video_codec="copy",
        audio_action="copy",
        audio_codec="copy",
        audio_channels=2,
        subtitle_action="none",
        hwaccel="none",
        reasons=["ContainerNotSupported"],
    )


def _sample_video_stream():
    from app.services.media.probe import ProbeStream

    return ProbeStream(
        index=0,
        codec_type="video",
        codec_name="av1",
        width=1920,
        height=1080,
    )


@pytest.mark.asyncio
async def test_remux_zero_video_falls_back_to_software_transcode(tmp_path: Path) -> None:
    transcode_dir = tmp_path / "transcode"
    settings = Settings(transcode_dir=transcode_dir)
    manager = SessionManager(settings)

    remux_proc = MockProcess(
        exit_code=0,
        stderr_lines=[
            b"[out#0/hls @ 0x1] video:0KiB audio:50082KiB subtitle:0KiB other streams:0KiB\n",
            b"frame=    0 fps=0.0 q=-1.0 Lsize=N/A time=00:23:19.02 bitrate=N/A speed= 451x\n",
            b"",
        ],
    )
    transcode_proc = MockProcess(
        exit_code=0,
        stderr_lines=[
            b"frame=  120 fps= 55.0 q=23.0 size=N/A time=00:00:05.00 bitrate=N/A speed=2.29x\n",
            b"",
        ],
    )

    spawned_cmds: list[tuple[object, ...]] = []

    async def _fake_exec(*cmd: object, **kwargs: object) -> MockProcess:
        spawned_cmds.append(cmd)
        if len(spawned_cmds) == 1:
            return remux_proc
        return transcode_proc

    with patch("asyncio.create_subprocess_exec", side_effect=_fake_exec):
        session = await manager.create_session(
            user_id="user_1",
            item_id="item_1",
            file_id="file_1",
            input_path=Path("/media/broken-keyframes.mkv"),
            plan=_remux_plan(),
            source_video=_sample_video_stream(),
        )
        # Simulate the broken audio-only artifacts left by the remux.
        (session.output_dir / "init.mp4").write_bytes(b"bad-init")
        (session.output_dir / "seg_000.m4s").write_bytes(b"audio-only")
        (session.output_dir / "media.m3u8").write_text("#EXTM3U\n#EXTINF:0.000000,\nseg_000.m4s\n")

        # Wait for _monitor_stderr to detect zero video and trigger fallback.
        for _ in range(40):
            if session.has_fallen_back_to_transcode and len(spawned_cmds) >= 2:
                break
            await asyncio.sleep(0.025)

        assert session.remux_failed is True
        assert session.has_fallen_back_to_transcode is True
        assert session.plan.mode == "transcode_hls"
        assert session.plan.video_action == "transcode"
        assert session.plan.video_codec == "libx264"
        assert session.plan.audio_action == "transcode"
        assert session.plan.audio_codec == "aac"
        assert "RemuxProducedNoVideo" in session.plan.reasons
        assert not (session.output_dir / "seg_000.m4s").exists()
        assert not (session.output_dir / "init.mp4").exists()
        assert not (session.output_dir / "media.m3u8").exists()
        assert len(spawned_cmds) == 2
        assert "libx264" in spawned_cmds[1]

        await manager.stop_all()


@pytest.mark.asyncio
async def test_remux_normal_video_does_not_fall_back(tmp_path: Path) -> None:
    transcode_dir = tmp_path / "transcode"
    settings = Settings(transcode_dir=transcode_dir)
    manager = SessionManager(settings)

    remux_proc = MockProcess(
        exit_code=0,
        stderr_lines=[
            b"[out#0/hls @ 0x1] video:10240KiB audio:512KiB subtitle:0KiB other streams:0KiB\n",
            b"frame=  240 fps=0.0 q=-1.0 Lsize=N/A time=00:00:10.00 bitrate=N/A speed= 40x\n",
            b"",
        ],
    )

    with patch(
        "asyncio.create_subprocess_exec", new=AsyncMock(return_value=remux_proc)
    ) as mock_exec:
        session = await manager.create_session(
            user_id="user_1",
            item_id="item_1",
            file_id="file_1",
            input_path=Path("/media/good.mkv"),
            plan=_remux_plan(),
            source_video=_sample_video_stream(),
        )
        await asyncio.sleep(0.05)

        assert session.has_fallen_back_to_transcode is False
        assert session.remux_failed is False
        assert session.plan.mode == "remux_hls"
        assert mock_exec.call_count == 1

        await manager.stop_all()


@pytest.mark.asyncio
async def test_remux_audio_only_source_does_not_fall_back(tmp_path: Path) -> None:
    transcode_dir = tmp_path / "transcode"
    settings = Settings(transcode_dir=transcode_dir)
    manager = SessionManager(settings)

    remux_proc = MockProcess(
        exit_code=0,
        stderr_lines=[
            b"[out#0/hls @ 0x1] video:0KiB audio:512KiB subtitle:0KiB other streams:0KiB\n",
            b"",
        ],
    )

    with patch(
        "asyncio.create_subprocess_exec", new=AsyncMock(return_value=remux_proc)
    ) as mock_exec:
        session = await manager.create_session(
            user_id="user_1",
            item_id="item_1",
            file_id="file_1",
            input_path=Path("/media/audio.flac"),
            plan=_remux_plan(),
            source_video=None,
        )
        await asyncio.sleep(0.05)

        assert session.has_fallen_back_to_transcode is False
        assert session.remux_failed is False
        assert mock_exec.call_count == 1

        await manager.stop_all()
