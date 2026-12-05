"""Integration tests for admin Now Playing sessions and SSE playback payloads."""

import asyncio
import uuid

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models import Image, Library, LibraryPath, MediaItem, Movie
from app.services.events import get_broadcaster
from app.services.media.titles import sort_title

ADMIN = {"username": "admin", "password": "correct horse"}


async def _setup(client: httpx.AsyncClient) -> dict[str, str]:
    res = await client.post("/api/v1/auth/setup", json=ADMIN)
    assert res.status_code == 201, res.text
    return res.json()


def _bearer(tokens: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def _seed_movie_with_image(
    sessionmaker: async_sessionmaker[AsyncSession],
    settings: Settings,
) -> tuple[str, str, str]:
    lib_id = str(uuid.uuid4())
    item_id = str(uuid.uuid4())
    img_id = str(uuid.uuid4())
    async with sessionmaker() as session:
        lib = Library(id=lib_id, name="Movies", type="movie")
        session.add(lib)
        session.add(LibraryPath(library_id=lib_id, path=str(settings.media_dir)))
        session.add(
            MediaItem(
                id=item_id,
                library_id=lib_id,
                type="movie",
                title="Blade Runner 2049",
                sort_title=sort_title("Blade Runner 2049"),
                year=2017,
                runtime_seconds=9840,
            )
        )
        session.add(Movie(item_id=item_id))
        session.add(
            Image(
                id=img_id,
                item_id=item_id,
                kind="backdrop",
                local_path=str(settings.data_dir / "backdrop.jpg"),
                width=1920,
                height=1080,
                is_primary=True,
            )
        )
        await session.commit()
    return lib_id, item_id, img_id


@pytest.mark.asyncio
async def test_admin_sessions_requires_admin_and_tracks_playback(
    api_client: httpx.AsyncClient,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    db_settings: Settings,
) -> None:
    admin = await _setup(api_client)
    lib_id, item_id, img_id = await _seed_movie_with_image(db_sessionmaker, db_settings)

    # Create non-admin user and verify 403 on /admin/sessions.
    created = await api_client.post(
        "/api/v1/users",
        json={
            "username": "alice",
            "password": "correct horse",
            "role": "user",
            "library_ids": [lib_id],
        },
        headers=_bearer(admin),
    )
    assert created.status_code == 201, created.text
    login = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "alice", "password": "correct horse"},
    )
    assert login.status_code == 200
    alice = login.json()

    forbidden = await api_client.get("/api/v1/admin/sessions", headers=_bearer(alice))
    assert forbidden.status_code == 403

    # Subscribe to broadcaster to verify enriched SSE payloads.
    queue = await get_broadcaster().subscribe()
    try:
        res = await api_client.post(
            f"/api/v1/items/{item_id}/progress",
            json={
                "position_ms": 45_000,
                "duration_ms": 9_840_000,
                "state": "playing",
                "device_id": "browser-tab-1",
                "client_name": "Hearth Web",
            },
            headers={
                **_bearer(alice),
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Firefox/128.0",
            },
        )
        assert res.status_code == 200, res.text

        ev = await asyncio.wait_for(queue.get(), timeout=1.0)
        assert ev["event"] == "playback.active"
        assert ev["data"]["username"] == "alice"
        assert ev["data"]["subtitle"] == "2017"
        assert ev["data"]["image_id"] == img_id
        assert ev["data"]["client_name"] == "Hearth Web"
        assert ev["data"]["device_name"] == "Linux"
        assert ev["data"]["play_method"] == "direct_play"

        # Admin sees the active session in GET /admin/sessions.
        sessions_res = await api_client.get("/api/v1/admin/sessions", headers=_bearer(admin))
        assert sessions_res.status_code == 200, sessions_res.text
        sessions = sessions_res.json()
        assert len(sessions) == 1
        s = sessions[0]
        assert s["username"] == "alice"
        assert s["title"] == "Blade Runner 2049"
        assert s["subtitle"] == "2017"
        assert s["image_id"] == img_id
        assert s["position_ms"] == 45_000
        assert s["state"] == "playing"
        assert s["play_method"] == "direct_play"
        assert s["client_name"] == "Hearth Web"
        assert s["device_name"] == "Linux"

        # Pause updates state.
        pause_res = await api_client.post(
            f"/api/v1/items/{item_id}/progress",
            json={"position_ms": 50_000, "state": "paused", "device_id": "browser-tab-1"},
            headers=_bearer(alice),
        )
        assert pause_res.status_code == 200
        sessions_res = await api_client.get("/api/v1/admin/sessions", headers=_bearer(admin))
        assert sessions_res.json()[0]["state"] == "paused"
        assert sessions_res.json()[0]["position_ms"] == 50_000

        # Stop removes the session.
        stop_res = await api_client.post(
            f"/api/v1/items/{item_id}/progress",
            json={"position_ms": 50_000, "state": "stopped", "device_id": "browser-tab-1"},
            headers=_bearer(alice),
        )
        assert stop_res.status_code == 200
        sessions_res = await api_client.get("/api/v1/admin/sessions", headers=_bearer(admin))
        assert sessions_res.json() == []
    finally:
        await get_broadcaster().unsubscribe(queue)
