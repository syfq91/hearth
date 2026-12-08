"""Integration tests for admin runtime settings endpoints and DB persistence."""

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.services.runtime_settings import apply_runtime_settings

ADMIN = {"username": "admin", "password": "correct horse"}
USER = {"username": "member", "password": "correct horse"}


async def _setup(client: httpx.AsyncClient) -> dict[str, str]:
    response = await client.post("/api/v1/auth/setup", json=ADMIN)
    assert response.status_code == 201, response.text
    return response.json()


def _bearer(tokens: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def test_general_settings_auth_and_persistence(
    api_client: httpx.AsyncClient,
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    unauth = await api_client.get("/api/v1/admin/settings")
    assert unauth.status_code == 401

    admin_tokens = await _setup(api_client)
    create_res = await api_client.post(
        "/api/v1/users",
        json={"username": USER["username"], "password": USER["password"], "role": "user"},
        headers=_bearer(admin_tokens),
    )
    assert create_res.status_code == 201
    user_tokens = (await api_client.post("/api/v1/auth/login", json=USER)).json()

    forbidden = await api_client.get("/api/v1/admin/settings", headers=_bearer(user_tokens))
    assert forbidden.status_code == 403

    res = await api_client.put(
        "/api/v1/admin/settings",
        json={
            "watched_threshold": 0.85,
            "metadata_match_threshold": 0.75,
            "listenbrainz_enabled": False,
            "music_genre_source": "file",
        },
        headers=_bearer(admin_tokens),
    )
    assert res.status_code == 200, res.text
    assert res.json() == {
        "watched_threshold": 0.85,
        "metadata_match_threshold": 0.75,
        "listenbrainz_enabled": False,
        "music_genre_source": "file",
    }

    bad_source = await api_client.put(
        "/api/v1/admin/settings",
        json={"music_genre_source": "albums"},
        headers=_bearer(admin_tokens),
    )
    assert bad_source.status_code == 422

    bad = await api_client.put(
        "/api/v1/admin/settings",
        json={"watched_threshold": 0.1},
        headers=_bearer(admin_tokens),
    )
    assert bad.status_code == 422

    # Fresh Settings instance picks up persisted overrides from the DB.
    fresh = Settings(data_dir=db_settings.data_dir, db_path=db_settings.db_path, secret_key="k")
    async with db_sessionmaker() as session:
        await apply_runtime_settings(fresh, session)
    assert fresh.watched_threshold == 0.85
    assert fresh.metadata_match_threshold == 0.75
    assert fresh.listenbrainz_enabled is False
    assert fresh.music_genre_source == "file"


async def test_transcoding_and_trickplay_settings_persistence(
    api_client: httpx.AsyncClient,
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    admin_tokens = await _setup(api_client)

    res = await api_client.put(
        "/api/v1/admin/transcoding/settings",
        json={
            "force_software": True,
            "transcode_complex_subtitles": True,
            "max_hw_sessions": 2,
            "max_sw_sessions": 6,
            "idle_timeout_seconds": 90.0,
            "audio_bitrate_kbps": 256,
            "trickplay_enabled": True,
            "trickplay_interval_seconds": 15,
            "trickplay_max_frames": 150,
            "trickplay_disk_budget_mb": 1024,
        },
        headers=_bearer(admin_tokens),
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["force_software"] is True
    assert body["trickplay_enabled"] is True
    assert body["trickplay_interval_seconds"] == 15
    assert body["trickplay_max_frames"] == 150
    assert body["trickplay_disk_budget_mb"] == 1024

    fresh = Settings(data_dir=db_settings.data_dir, db_path=db_settings.db_path, secret_key="k")
    async with db_sessionmaker() as session:
        await apply_runtime_settings(fresh, session)
    assert fresh.transcode_force_software is True
    assert fresh.transcode_complex_subtitles is True
    assert fresh.transcode_max_hw_sessions == 2
    assert fresh.transcode_max_sw_sessions == 6
    assert fresh.transcode_idle_timeout_seconds == 90.0
    assert fresh.transcode_audio_bitrate_kbps == 256
    assert fresh.trickplay_enabled is True
    assert fresh.trickplay_interval_seconds == 15
    assert fresh.trickplay_max_frames == 150
    assert fresh.trickplay_disk_budget_mb == 1024


async def test_scanner_settings_persistence_and_bounds(
    api_client: httpx.AsyncClient,
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    admin_tokens = await _setup(api_client)

    res = await api_client.put(
        "/api/v1/admin/scanner/settings",
        json={
            "scan_interval_hours": 12.0,
            "scan_scheduler_enabled": False,
            "scan_watch_enabled": False,
            "scan_missing_grace_hours": 48.0,
            "scan_mass_delete_threshold": 0.5,
        },
        headers=_bearer(admin_tokens),
    )
    assert res.status_code == 200, res.text
    assert res.json() == {
        "scan_interval_hours": 12.0,
        "scan_scheduler_enabled": False,
        "scan_watch_enabled": False,
        "scan_missing_grace_hours": 48.0,
        "scan_mass_delete_threshold": 0.5,
    }

    bad = await api_client.put(
        "/api/v1/admin/scanner/settings",
        json={"scan_mass_delete_threshold": 1.5},
        headers=_bearer(admin_tokens),
    )
    assert bad.status_code == 422

    fresh = Settings(data_dir=db_settings.data_dir, db_path=db_settings.db_path, secret_key="k")
    async with db_sessionmaker() as session:
        await apply_runtime_settings(fresh, session)
    assert fresh.scan_interval_hours == 12.0
    assert fresh.scan_scheduler_enabled is False
    assert fresh.scan_watch_enabled is False
    assert fresh.scan_missing_grace_hours == 48.0
    assert fresh.scan_mass_delete_threshold == 0.5
