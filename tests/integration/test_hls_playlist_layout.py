"""Integration tests for HLS playlists built from the session segment grid."""

from pathlib import Path

import httpx
import pytest

from app.core.config import Settings
from app.services.transcode.decision import TranscodePlan
from app.services.transcode.session import TranscodeSession, get_session_manager

ADMIN = {"username": "admin", "password": "correct horse"}


async def _headers(client: httpx.AsyncClient) -> dict[str, str]:
    response = await client.post("/api/v1/auth/setup", json=ADMIN)
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _plan() -> TranscodePlan:
    return TranscodePlan(
        mode="transcode_hls",
        video_action="transcode",
        video_codec="libx264",
        audio_action="copy",
        audio_codec="copy",
        audio_channels=2,
        subtitle_action="none",
        hwaccel="none",
    )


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
    )


def _seed_session(settings: Settings, start_offset: float = 0.0) -> TranscodeSession:
    manager = get_session_manager(settings)
    output_dir = settings.transcode_dir / "playlist_layout_session"
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "init.mp4").write_bytes(b"init")
    (output_dir / "media.m3u8").write_text("#EXTM3U\n", encoding="utf-8")

    session = TranscodeSession(
        session_id="playlist_layout_session",
        user_id="user_admin",
        item_id="item_1",
        file_id="file_1",
        input_path=Path("/media/source.mkv"),
        output_dir=output_dir,
        plan=_plan(),
        settings=settings,
        start_offset=start_offset,
        duration_seconds=20.0,
    )
    manager.sessions[session.id] = session
    return session


def _extinf(content: str) -> list[float]:
    return [
        float(line.split(":", 1)[1].rstrip(","))
        for line in content.splitlines()
        if line.startswith("#EXTINF:")
    ]


@pytest.mark.asyncio
async def test_media_playlist_reflects_short_opening_segment(
    api_client: httpx.AsyncClient,
    db_settings: Settings,
) -> None:
    headers = await _headers(api_client)
    db_settings.transcode_segment_duration_seconds = 4
    db_settings.transcode_first_segment_duration_seconds = 2.0
    session = _seed_session(db_settings)

    response = await api_client.get(
        f"/api/v1/hls/{session.id}/media.m3u8",
        headers=headers,
    )
    assert response.status_code == 200, response.text

    content = response.text
    assert "#EXT-X-TARGETDURATION:4" in content
    # 20s of media: 2s opener, four 4s segments, and a 2s tail.
    assert _extinf(content) == pytest.approx([2.0, 4.0, 4.0, 4.0, 4.0, 2.0])
    assert "seg_005.m4s" in content
    assert "seg_006.m4s" not in content

    out_of_range = await api_client.get(
        f"/api/v1/hls/{session.id}/seg_006.m4s",
        headers=headers,
    )
    assert out_of_range.status_code == 404
    assert out_of_range.json()["error"]["code"] == "segment_out_of_range"


@pytest.mark.asyncio
async def test_media_playlist_uniform_when_short_opener_disabled(
    api_client: httpx.AsyncClient,
    db_settings: Settings,
) -> None:
    headers = await _headers(api_client)
    db_settings.transcode_segment_duration_seconds = 4
    db_settings.transcode_first_segment_duration_seconds = 0.0
    session = _seed_session(db_settings)

    response = await api_client.get(
        f"/api/v1/hls/{session.id}/media.m3u8",
        headers=headers,
    )
    assert response.status_code == 200, response.text

    content = response.text
    assert "#EXT-X-TARGETDURATION:4" in content
    assert _extinf(content) == pytest.approx([4.0, 4.0, 4.0, 4.0, 4.0])


@pytest.mark.asyncio
async def test_remux_playlist_declares_stream_start_for_hls_js(
    api_client: httpx.AsyncClient,
    db_settings: Settings,
) -> None:
    """A fresh remux play must start at zero, not the ffmpeg live edge.

    ffmpeg writes remux playlists as EXT-X-PLAYLIST-TYPE:EVENT without
    EXT-X-ENDLIST. hls.js treats that as live and starts at the live edge, so
    the playhead jumped to wherever encoding had reached. EXT-X-START pins the
    stream start.
    """
    headers = await _headers(api_client)
    db_settings.transcode_segment_duration_seconds = 4
    session = _seed_session(db_settings)
    session.plan = _remux_plan()
    session.start_offset = 0.0
    (session.output_dir / "media.m3u8").write_text(
        "\n".join(
            [
                "#EXTM3U",
                "#EXT-X-VERSION:7",
                "#EXT-X-TARGETDURATION:4",
                "#EXT-X-MEDIA-SEQUENCE:0",
                "#EXT-X-PLAYLIST-TYPE:EVENT",
                '#EXT-X-MAP:URI="init.mp4"',
                "#EXTINF:4.000,",
                "seg_000.m4s",
                "#EXTINF:4.000,",
                "seg_001.m4s",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    response = await api_client.get(
        f"/api/v1/hls/{session.id}/media.m3u8",
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert "#EXT-X-START:TIME_OFFSET=0.000" in response.text
    assert "seg_000.m4s" in response.text


@pytest.mark.asyncio
async def test_remux_playlist_declares_resume_offset_for_hls_js(
    api_client: httpx.AsyncClient,
    db_settings: Settings,
) -> None:
    """A resumed remux keeps its absolute start and still pins EXT-X-START."""
    headers = await _headers(api_client)
    db_settings.transcode_segment_duration_seconds = 4
    db_settings.transcode_first_segment_duration_seconds = 2.0
    session = _seed_session(db_settings, start_offset=10.0)
    assert session.current_start_segment == 3
    session.plan = _remux_plan()
    (session.output_dir / "media.m3u8").write_text(
        "\n".join(
            [
                "#EXTM3U",
                "#EXT-X-VERSION:7",
                "#EXT-X-TARGETDURATION:4",
                "#EXT-X-MEDIA-SEQUENCE:3",
                "#EXT-X-PLAYLIST-TYPE:EVENT",
                '#EXT-X-MAP:URI="init.mp4"',
                "#EXTINF:4.000,",
                "seg_003.m4s",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    response = await api_client.get(
        f"/api/v1/hls/{session.id}/media.m3u8",
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert "#EXT-X-START:TIME_OFFSET=10.000" in response.text
    assert "#EXT-X-MEDIA-SEQUENCE:0" in response.text
    assert "seg_000.m4s" in response.text
    assert "seg_002.m4s" in response.text


@pytest.mark.asyncio
async def test_media_playlist_advertises_full_timeline_after_resume(
    api_client: httpx.AsyncClient,
    db_settings: Settings,
) -> None:
    """A mid-file session must keep every segment requestable.

    Marking the pre-resume prefix as EXT-X-GAP freezes that state in VOD
    playlists, which hls.js caches. A later backward seek then skips those
    segments and plays from the original resume point. Missing segments are
    generated on demand instead.
    """
    headers = await _headers(api_client)
    db_settings.transcode_segment_duration_seconds = 4
    db_settings.transcode_first_segment_duration_seconds = 2.0
    # With a 2s opener and 4s segments, offset 6s starts inside seg_002.
    session = _seed_session(db_settings, start_offset=6.0)
    assert session.current_start_segment == 2

    response = await api_client.get(
        f"/api/v1/hls/{session.id}/media.m3u8",
        headers=headers,
    )
    assert response.status_code == 200, response.text

    assert "#EXT-X-GAP" not in response.text
    assert "seg_000.m4s" in response.text
    assert "seg_001.m4s" in response.text
    assert "#EXT-X-MEDIA-SEQUENCE:0" in response.text
    assert "#EXT-X-START:TIME_OFFSET=6.000" in response.text
    # Timeline durations stay absolute so the client can seek anywhere.
    assert _extinf(response.text) == pytest.approx([2.0, 4.0, 4.0, 4.0, 4.0, 2.0])
