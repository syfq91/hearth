"""Integration tests for the track lyrics endpoint (sidecar + embedded)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from mutagen.id3 import ID3, USLT
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models import Library, LibraryPath, MediaFile, MediaItem, Track
from app.services.media.titles import sort_title

ADMIN = {"username": "admin", "password": "correct horse"}
NOW = datetime.now(UTC)


def _create_mp3(path: Path) -> None:
    frame = b"\xff\xfb\x90\x00" + (b"\x00" * 413)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(frame * 5)


async def _setup(client: httpx.AsyncClient) -> dict[str, str]:
    response = await client.post("/api/v1/auth/setup", json=ADMIN)
    assert response.status_code == 201, response.text
    return response.json()


def _bearer(tokens: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def _seed_track(
    settings: Settings,
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    name: str,
    embedded_lyrics: str | None = None,
) -> tuple[str, str, Path]:
    """Seed one track in its own library; returns (library_id, track_id, audio path)."""
    root = settings.media_dir / f"lyrics_{uuid.uuid4().hex[:8]}"
    audio_path = root / f"01 {name}.mp3"
    _create_mp3(audio_path)
    if embedded_lyrics is not None:
        tag = ID3()
        tag.add(USLT(encoding=3, lang="eng", desc="", text=embedded_lyrics))
        tag.save(str(audio_path))

    lib_id = f"lib_{uuid.uuid4().hex[:8]}"
    track_id = f"tr_{uuid.uuid4().hex[:8]}"
    file_id = f"f_{uuid.uuid4().hex[:8]}"
    async with sessionmaker() as session:
        session.add(Library(id=lib_id, name=name, type="music"))
        session.add(LibraryPath(id=f"lp_{uuid.uuid4().hex[:8]}", library_id=lib_id, path=str(root)))
        session.add(
            MediaItem(
                id=track_id,
                library_id=lib_id,
                type="track",
                title=name,
                sort_title=sort_title(name),
                added_at=NOW,
                updated_at=NOW,
                match_state="matched",
            )
        )
        session.add(
            MediaFile(
                id=file_id,
                item_id=track_id,
                path=str(audio_path),
                container="mp3",
                size_bytes=audio_path.stat().st_size,
                mtime=1.0,
                partial_hash=uuid.uuid4().hex * 2,
            )
        )
        session.add(Track(item_id=track_id, file_id=file_id, disc_number=1, track_number=1))
        await session.commit()
    return lib_id, track_id, audio_path


@pytest.mark.asyncio
async def test_sidecar_lyrics_win_over_embedded(
    api_client: httpx.AsyncClient,
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    admin = await _setup(api_client)
    _, track_id, audio_path = await _seed_track(
        db_settings, db_sessionmaker, name="Sidecar Song", embedded_lyrics="Embedded words"
    )
    audio_path.with_suffix(".lrc").write_text(
        "[ti:Sidecar Song]\n[00:01.50]Sidecar line\n", encoding="utf-8"
    )

    response = await api_client.get(f"/api/v1/tracks/{track_id}/lyrics", headers=_bearer(admin))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["track_id"] == track_id
    assert body["source"] == "sidecar"
    assert body["synced"] is True
    assert body["lines"] == [{"time_seconds": 1.5, "text": "Sidecar line"}]


@pytest.mark.asyncio
async def test_embedded_unsynced_lyrics(
    api_client: httpx.AsyncClient,
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    admin = await _setup(api_client)
    _, track_id, _path = await _seed_track(
        db_settings, db_sessionmaker, name="Plain Song", embedded_lyrics="Words one\nWords two"
    )

    response = await api_client.get(f"/api/v1/tracks/{track_id}/lyrics", headers=_bearer(admin))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["source"] == "embedded"
    assert body["synced"] is False
    assert body["lines"] == [
        {"time_seconds": None, "text": "Words one"},
        {"time_seconds": None, "text": "Words two"},
    ]


@pytest.mark.asyncio
async def test_missing_lyrics_and_unknown_track_return_404(
    api_client: httpx.AsyncClient,
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    admin = await _setup(api_client)
    _, track_id, _path = await _seed_track(db_settings, db_sessionmaker, name="Silent Song")

    response = await api_client.get(f"/api/v1/tracks/{track_id}/lyrics", headers=_bearer(admin))
    assert response.status_code == 404, response.text
    assert response.json()["error"]["code"] == "lyrics_not_found"

    response = await api_client.get(
        "/api/v1/tracks/tr_does_not_exist/lyrics", headers=_bearer(admin)
    )
    assert response.status_code == 404, response.text
    assert response.json()["error"]["code"] == "track_not_found"


@pytest.mark.asyncio
async def test_lyrics_hidden_from_user_without_library_access(
    api_client: httpx.AsyncClient,
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    admin = await _setup(api_client)
    _, track_id, audio_path = await _seed_track(db_settings, db_sessionmaker, name="Private Song")
    audio_path.with_suffix(".lrc").write_text("[00:01.00]Secret line\n", encoding="utf-8")

    created = await api_client.post(
        "/api/v1/users",
        json={"username": "outsider", "password": "correct horse", "role": "user"},
        headers=_bearer(admin),
    )
    assert created.status_code == 201, created.text
    login = await api_client.post(
        "/api/v1/auth/login", json={"username": "outsider", "password": "correct horse"}
    )
    assert login.status_code == 200, login.text

    response = await api_client.get(
        f"/api/v1/tracks/{track_id}/lyrics", headers=_bearer(login.json())
    )
    assert response.status_code == 404, response.text
    assert response.json()["error"]["code"] == "track_not_found"

    unauthenticated = await api_client.get(f"/api/v1/tracks/{track_id}/lyrics")
    assert unauthenticated.status_code == 401, unauthenticated.text
