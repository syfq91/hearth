"""Unit tests for transcode capabilities detection and vainfo parsing."""

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from app.core.config import Settings
from app.core.system import CommandOutcome
from app.services.transcode.capabilities import (
    CodecCapability,
    ServerTranscodeCapabilities,
    normalize_codec,
    parse_vainfo_output,
    probe_transcode_capabilities,
    reset_transcode_capabilities_cache,
)

SAMPLE_INTEL_VAINFO = """
vainfo: VA-API version: 1.17 (libva 2.12.0)
vainfo: Driver version: Intel iHD driver for Intel(R) Gen Graphics - 23.1.1
vainfo: Supported profile and entrypoints
      VAProfileNone                   :	VAEntrypointVideoProc
      VAProfileNone                   :	VAEntrypointStats
      VAProfileMPEG2Simple            :	VAEntrypointVLD
      VAProfileMPEG2Main              :	VAEntrypointVLD
      VAProfileH264ConstrainedBaseline:	VAEntrypointVLD
      VAProfileH264ConstrainedBaseline:	VAEntrypointEncSlice
      VAProfileH264Main               :	VAEntrypointVLD
      VAProfileH264Main               :	VAEntrypointEncSlice
      VAProfileH264High               :	VAEntrypointVLD
      VAProfileH264High               :	VAEntrypointEncSlice
      VAProfileHEVCMain               :	VAEntrypointVLD
      VAProfileHEVCMain               :	VAEntrypointEncSlice
      VAProfileHEVCMain10             :	VAEntrypointVLD
      VAProfileHEVCMain10             :	VAEntrypointEncSlice
      VAProfileVP9Profile0            :	VAEntrypointVLD
      VAProfileVP9Profile2            :	VAEntrypointVLD
      VAProfileAV1Profile0            :	VAEntrypointVLD
      VAProfileAV1Profile0            :	VAEntrypointEncSlice
"""

SAMPLE_LOW_POWER_VAINFO = """
vainfo: VA-API version: 1.14 (libva 2.12.0)
vainfo: Driver version: Intel iHD driver - Low Power
vainfo: Supported profile and entrypoints
      VAProfileMPEG2Simple            :	VAEntrypointVLD
      VAProfileMPEG2Main              :	VAEntrypointVLD
      VAProfileH264Main               :	VAEntrypointVLD
      VAProfileH264Main               :	VAEntrypointEncSliceLP
      VAProfileH264High               :	VAEntrypointVLD
      VAProfileH264High               :	VAEntrypointEncSliceLP
      VAProfileHEVCMain               :	VAEntrypointVLD
      VAProfileHEVCMain               :	VAEntrypointEncSliceLP
      VAProfileVP9Profile0            :	VAEntrypointVLD
"""


def test_parse_vainfo_output_intel() -> None:
    codecs = parse_vainfo_output(SAMPLE_INTEL_VAINFO)
    assert codecs["h264"] == (True, True)
    assert codecs["hevc"] == (True, True)
    assert codecs["av1"] == (True, True)
    assert codecs["vp9"] == (True, False)
    assert codecs["mpeg2"] == (True, False)


def test_parse_vainfo_output_low_power_entrypoint() -> None:
    codecs = parse_vainfo_output(SAMPLE_LOW_POWER_VAINFO)
    assert codecs["h264"] == (True, True)
    assert codecs["hevc"] == (True, True)
    assert codecs["vp9"] == (True, False)
    assert codecs["mpeg2"] == (True, False)
    assert "av1" not in codecs


def test_parse_vainfo_empty_or_invalid() -> None:
    assert parse_vainfo_output("") == {}
    assert parse_vainfo_output("Random text without profiles") == {}


def test_server_capabilities_helpers() -> None:
    caps = ServerTranscodeCapabilities(
        render_device="/dev/dri/renderD128",
        available=True,
        codecs={
            "h264": CodecCapability(codec="h264", decode=True, encode=True, test_encode_ok=True),
            "hevc": CodecCapability(codec="hevc", decode=True, encode=True, test_encode_ok=False),
            "vp9": CodecCapability(codec="vp9", decode=True, encode=False),
        },
    )
    assert caps.can_vaapi_encode("h264") is True
    assert caps.can_vaapi_encode("hevc") is False  # test encode failed
    assert caps.can_vaapi_encode("vp9") is False
    assert caps.can_vaapi_decode("h264") is True
    assert caps.can_vaapi_decode("vp9") is True
    assert caps.can_vaapi_decode("av1") is False

    # When force_software is true
    caps.force_software = True
    assert caps.can_vaapi_encode("h264") is False
    assert caps.can_vaapi_decode("h264") is False


def test_encoder_capability_resolution() -> None:
    caps = ServerTranscodeCapabilities(
        render_device="/dev/dri/renderD128",
        available=False,
        software_encoders=["libx264", "aac"],
    )
    assert normalize_codec("avc1") == "h264"
    assert normalize_codec("EC-3") == "eac3"

    # Software encoders are the baseline gate.
    assert caps.encoder_for("h264") is not None
    assert caps.encoder_for("avc1") is not None
    assert caps.encoder_for("aac") is not None
    assert caps.encoder_for("mp3") is None
    assert caps.encoder_for("vp9") is None
    assert caps.encoder_for("h264") == "libx264"
    assert caps.encoder_for("aac") == "aac"
    assert caps.encoder_for("vp9") is None
    assert caps.encoder_for("unknown-codec") is None

    # A verified hardware encoder wins when allowed, and is ignored otherwise.
    caps.available = True
    caps.codecs["h264"] = CodecCapability(
        codec="h264", decode=True, encode=True, test_encode_ok=True
    )
    assert caps.encoder_for("h264") == "h264_vaapi"
    assert caps.encoder_for("h264", allow_hardware=False) == "libx264"


@pytest.mark.asyncio
async def test_probe_force_software() -> None:
    reset_transcode_capabilities_cache()
    settings = Settings(transcode_force_software=True)
    caps = await probe_transcode_capabilities(settings)
    assert caps.available is False
    assert caps.force_software is True
    assert caps.error == "forced software mode"
    reset_transcode_capabilities_cache()


@pytest.mark.asyncio
async def test_probe_missing_device(tmp_path: Path) -> None:
    reset_transcode_capabilities_cache()
    missing = tmp_path / "nonexistent_render"
    settings = Settings(render_device=missing, transcode_force_software=False)
    caps = await probe_transcode_capabilities(settings)
    assert caps.available is False
    assert caps.error == "render device not present"
    reset_transcode_capabilities_cache()


@pytest.mark.asyncio
async def test_probe_vainfo_failure(tmp_path: Path) -> None:
    reset_transcode_capabilities_cache()
    fake_dev = tmp_path / "renderD128"
    fake_dev.touch()

    settings = Settings(render_device=fake_dev, transcode_force_software=False)
    with patch(
        "app.services.transcode.capabilities.run_command",
        new=AsyncMock(
            return_value=CommandOutcome("ok", 1, "", "libva error: vaGetDriverName() failed")
        ),
    ):
        caps = await probe_transcode_capabilities(settings)
        assert caps.available is False
        assert "libva error" in (caps.error or "")
        assert caps.probe_incomplete is False

    reset_transcode_capabilities_cache()


@pytest.mark.asyncio
async def test_probe_success_with_test_encodes(tmp_path: Path) -> None:
    reset_transcode_capabilities_cache()
    fake_dev = tmp_path / "renderD128"
    fake_dev.touch()

    settings = Settings(render_device=fake_dev, transcode_force_software=False)

    async def mock_run(cmd: list[str], timeout: float = 5.0) -> CommandOutcome:
        if cmd[0] == settings.vainfo_binary:
            return CommandOutcome("ok", 0, SAMPLE_INTEL_VAINFO, "")
        if "-filters" in cmd:
            return CommandOutcome("ok", 0, "... tonemap_vaapi ...", "")
        if "-f" in cmd and "null" in cmd:
            # test encode
            if "h264_vaapi" in cmd or "hevc_vaapi" in cmd:
                return CommandOutcome("ok", 0, "", "")
            return CommandOutcome("ok", 1, "", "av1_vaapi not supported by hardware")
        return CommandOutcome("ok", 0, "", "")

    with patch(
        "app.services.transcode.capabilities.run_command",
        new=AsyncMock(side_effect=mock_run),
    ):
        caps = await probe_transcode_capabilities(settings)
        assert caps.available is True
        assert caps.driver_version == "Intel iHD driver for Intel(R) Gen Graphics - 23.1.1"
        assert caps.tonemap_vaapi is True
        assert caps.can_vaapi_encode("h264") is True
        assert caps.can_vaapi_encode("hevc") is True
        assert caps.can_vaapi_encode("av1") is False
        assert caps.can_vaapi_decode("vp9") is True
        assert caps.probe_incomplete is False

        # Test caching
        cached_caps = await probe_transcode_capabilities(settings)
        assert cached_caps is caps

    reset_transcode_capabilities_cache()


@pytest.mark.asyncio
async def test_probe_vainfo_timeout_is_inconclusive(tmp_path: Path) -> None:
    """A slow vainfo must not be cached as a hardware verdict."""
    reset_transcode_capabilities_cache()
    fake_dev = tmp_path / "renderD128"
    fake_dev.touch()

    settings = Settings(
        render_device=fake_dev,
        transcode_capability_probe_retries=0,
    )

    with patch(
        "app.services.transcode.capabilities.run_command",
        new=AsyncMock(return_value=CommandOutcome("timeout", -1, "", "")),
    ):
        caps = await probe_transcode_capabilities(settings)

    assert caps.available is False
    assert caps.probe_incomplete is True
    assert "timed out" in (caps.error or "")

    reset_transcode_capabilities_cache()


@pytest.mark.asyncio
async def test_probe_test_encode_timeout_is_inconclusive(tmp_path: Path) -> None:
    """A timed-out encoder smoke test flags the probe for a retry."""
    reset_transcode_capabilities_cache()
    fake_dev = tmp_path / "renderD128"
    fake_dev.touch()

    settings = Settings(
        render_device=fake_dev,
        transcode_capability_probe_retries=0,
    )

    async def mock_run(cmd: list[str], timeout: float = 5.0) -> CommandOutcome:
        if cmd[0] == settings.vainfo_binary:
            return CommandOutcome("ok", 0, SAMPLE_INTEL_VAINFO, "")
        if "-filters" in cmd:
            return CommandOutcome("ok", 0, "tonemap_vaapi", "")
        if "h264_vaapi" in cmd:
            return CommandOutcome("timeout", -1, "", "")
        return CommandOutcome("ok", 0, "", "")

    with patch(
        "app.services.transcode.capabilities.run_command",
        new=AsyncMock(side_effect=mock_run),
    ):
        caps = await probe_transcode_capabilities(settings)

    assert caps.available is True
    assert caps.probe_incomplete is True
    assert caps.can_vaapi_encode("h264") is False
    assert caps.codecs["h264"].test_encode_error == "ffmpeg timed out after 15s"
    # hevc still verified, so the probe is only partially inconclusive
    assert caps.can_vaapi_encode("hevc") is True

    reset_transcode_capabilities_cache()


@pytest.mark.asyncio
async def test_probe_retry_recovers_hardware_encoding(tmp_path: Path) -> None:
    """The background retry replaces a timed-out probe with a working one."""
    import asyncio

    reset_transcode_capabilities_cache()
    fake_dev = tmp_path / "renderD128"
    fake_dev.touch()

    settings = Settings(
        render_device=fake_dev,
        transcode_capability_probe_retries=1,
        transcode_capability_probe_retry_delay_seconds=0.01,
    )

    vainfo_calls = 0

    async def mock_run(cmd: list[str], timeout: float = 5.0) -> CommandOutcome:
        nonlocal vainfo_calls
        if cmd[0] == settings.vainfo_binary:
            vainfo_calls += 1
            if vainfo_calls == 1:
                return CommandOutcome("timeout", -1, "", "")
            return CommandOutcome("ok", 0, SAMPLE_INTEL_VAINFO, "")
        if "-filters" in cmd:
            return CommandOutcome("ok", 0, "tonemap_vaapi", "")
        return CommandOutcome("ok", 0, "", "")

    with patch(
        "app.services.transcode.capabilities.run_command",
        new=AsyncMock(side_effect=mock_run),
    ):
        first = await probe_transcode_capabilities(settings)
        assert first.probe_incomplete is True

        deadline = asyncio.get_running_loop().time() + 5.0
        while asyncio.get_running_loop().time() < deadline:
            await asyncio.sleep(0.02)
            refreshed = await probe_transcode_capabilities(settings)
            if not refreshed.probe_incomplete:
                break

    assert refreshed.available is True
    assert refreshed.can_vaapi_encode("h264") is True
    assert vainfo_calls >= 2

    reset_transcode_capabilities_cache()


@pytest.mark.asyncio
async def test_probe_budget_marks_result_inconclusive(tmp_path: Path) -> None:
    """A wedged driver must not block startup past the probe budget."""
    import asyncio

    reset_transcode_capabilities_cache()
    fake_dev = tmp_path / "renderD128"
    fake_dev.touch()

    settings = Settings(
        render_device=fake_dev,
        transcode_capability_probe_retries=0,
        transcode_capability_probe_timeout_seconds=0.05,
        transcode_vainfo_timeout_seconds=30.0,
    )

    async def slow_run(cmd: list[str], timeout: float = 5.0) -> CommandOutcome:
        await asyncio.sleep(5.0)
        return CommandOutcome("ok", 0, SAMPLE_INTEL_VAINFO, "")

    with patch(
        "app.services.transcode.capabilities.run_command",
        new=AsyncMock(side_effect=slow_run),
    ):
        caps = await probe_transcode_capabilities(settings)

    assert caps.available is False
    assert caps.probe_incomplete is True
    assert "timed out" in (caps.error or "")

    reset_transcode_capabilities_cache()


@pytest.mark.asyncio
@pytest.mark.filterwarnings("ignore:coroutine 'sleep' was never awaited:RuntimeWarning")
async def test_stale_retry_task_from_closed_loop_does_not_block(tmp_path: Path) -> None:
    """A retry task left behind by a closed loop must not suppress new retries."""
    import asyncio

    from app.services.transcode import capabilities as capabilities_mod

    reset_transcode_capabilities_cache()
    fake_dev = tmp_path / "renderD128"
    fake_dev.touch()

    # A task that belongs to a loop that will never run again (as happens when
    # one ASGI lifespan/test loop is replaced by another).
    stale_loop = asyncio.new_event_loop()
    stale_task = stale_loop.create_task(asyncio.sleep(60))
    stale_loop.close()
    assert stale_task.done() is False

    settings = Settings(
        render_device=fake_dev,
        transcode_capability_probe_retries=1,
        transcode_capability_probe_retry_delay_seconds=0.01,
    )

    vainfo_calls = 0

    async def mock_run(cmd: list[str], timeout: float = 5.0) -> CommandOutcome:
        nonlocal vainfo_calls
        if cmd[0] == settings.vainfo_binary:
            vainfo_calls += 1
            if vainfo_calls == 1:
                return CommandOutcome("timeout", -1, "", "")
            return CommandOutcome("ok", 0, SAMPLE_INTEL_VAINFO, "")
        if "-filters" in cmd:
            return CommandOutcome("ok", 0, "tonemap_vaapi", "")
        return CommandOutcome("ok", 0, "", "")

    capabilities_mod._retry_task = stale_task
    capabilities_mod._retry_task_loop = stale_loop

    with patch(
        "app.services.transcode.capabilities.run_command",
        new=AsyncMock(side_effect=mock_run),
    ):
        first = await probe_transcode_capabilities(settings)
        assert first.probe_incomplete is True

        deadline = asyncio.get_running_loop().time() + 5.0
        while asyncio.get_running_loop().time() < deadline:
            await asyncio.sleep(0.02)
            refreshed = await probe_transcode_capabilities(settings)
            if not refreshed.probe_incomplete:
                break

    assert refreshed.available is True
    assert refreshed.can_vaapi_encode("h264") is True

    reset_transcode_capabilities_cache()


@pytest.mark.asyncio
async def test_cached_capabilities_do_not_block_on_force_refresh_lock(tmp_path: Path) -> None:
    """Callers reading cached capabilities must not stall behind a force_refresh probe."""
    import asyncio

    reset_transcode_capabilities_cache()
    fake_dev = tmp_path / "renderD128"
    fake_dev.touch()
    settings = Settings(
        render_device=fake_dev,
        transcode_capability_probe_retries=0,
    )

    refresh_started = asyncio.Event()
    release_refresh = asyncio.Event()
    calls = 0

    async def mock_run(cmd: list[str], timeout: float = 5.0) -> CommandOutcome:
        nonlocal calls
        if cmd[0] == settings.vainfo_binary:
            calls += 1
            if calls == 1:
                return CommandOutcome("timeout", -1, "", "")
            refresh_started.set()
            await release_refresh.wait()
            return CommandOutcome("ok", 0, SAMPLE_INTEL_VAINFO, "")
        if "-filters" in cmd:
            return CommandOutcome("ok", 0, "tonemap_vaapi", "")
        return CommandOutcome("ok", 0, "", "")

    with patch(
        "app.services.transcode.capabilities.run_command",
        new=AsyncMock(side_effect=mock_run),
    ):
        initial = await probe_transcode_capabilities(settings)
        assert initial.probe_incomplete is True

        refresh_task = asyncio.create_task(
            probe_transcode_capabilities(settings, force_refresh=True)
        )
        await asyncio.wait_for(refresh_started.wait(), timeout=2.0)

        # Must return the cached result immediately without blocking on _cache_lock.
        cached = await asyncio.wait_for(probe_transcode_capabilities(settings), timeout=0.5)
        assert cached is initial

        release_refresh.set()
        refreshed = await asyncio.wait_for(refresh_task, timeout=2.0)
        assert refreshed.available is True

    reset_transcode_capabilities_cache()
