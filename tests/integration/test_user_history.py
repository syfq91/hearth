"""Integration tests for the current user's history endpoint."""

from datetime import UTC, datetime
from uuid import uuid4

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models import Library, LibraryPath, MediaItem, Movie, User, UserItemState
from app.services.media.titles import sort_title

ADMIN = {"username": "admin", "password": "correct horse"}
DATES = (
    datetime(2026, 1, 1, tzinfo=UTC),
    datetime(2026, 1, 2, tzinfo=UTC),
    datetime(2026, 1, 3, tzinfo=UTC),
)


async def _setup(client: httpx.AsyncClient) -> dict[str, str]:
    response = await client.post("/api/v1/auth/setup", json=ADMIN)
    assert response.status_code == 201, response.text
    return response.json()


def _bearer(tokens: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def _library(settings: Settings, sessionmaker: async_sessionmaker[AsyncSession]) -> str:
    root = settings.media_dir / f"history-{uuid4().hex[:8]}"
    root.mkdir(exist_ok=True)
    async with sessionmaker() as session:
        library = Library(name=f"Movies {uuid4().hex[:8]}", type="movie")
        library.paths.append(LibraryPath(path=str(root)))
        session.add(library)
        await session.commit()
        return library.id


async def _item(sessionmaker: async_sessionmaker[AsyncSession], library_id: str, title: str) -> str:
    async with sessionmaker() as session:
        item = MediaItem(
            library_id=library_id,
            type="movie",
            title=title,
            sort_title=sort_title(title),
            year=2000,
            added_at=DATES[0],
            runtime_seconds=6000,
            match_state="matched",
        )
        item.movie = Movie()
        session.add(item)
        await session.commit()
        return item.id


async def _state(
    sessionmaker: async_sessionmaker[AsyncSession],
    user_id: str,
    item_id: str,
    *,
    played: bool,
    play_count: int,
    last_played_at: datetime | None,
    favorite: bool = False,
) -> None:
    async with sessionmaker() as session:
        session.add(
            UserItemState(
                user_id=user_id,
                item_id=item_id,
                played=played,
                play_count=play_count,
                last_played_at=last_played_at,
                favorite=favorite,
            )
        )
        await session.commit()


async def _user_id(sessionmaker: async_sessionmaker[AsyncSession], username: str) -> str:
    async with sessionmaker() as session:
        user = await session.scalar(select(User).where(User.username == username))
        assert user is not None
        return user.id


async def test_history_is_newest_first_paginated_and_scoped(
    api_client: httpx.AsyncClient,
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    admin = await _setup(api_client)
    library_id = await _library(db_settings, db_sessionmaker)
    first, second, third, fav_only, untouched = [
        await _item(db_sessionmaker, library_id, title)
        for title in ("First", "Second", "Third", "Favourite only", "Untouched")
    ]
    admin_id = await _user_id(db_sessionmaker, "admin")
    for item_id, date in ((first, DATES[0]), (second, DATES[1]), (third, DATES[2])):
        await _state(
            db_sessionmaker,
            admin_id,
            item_id,
            played=True,
            play_count=1,
            last_played_at=date,
        )
    await _state(
        db_sessionmaker,
        admin_id,
        fav_only,
        played=False,
        play_count=0,
        last_played_at=None,
        favorite=True,
    )

    page = await api_client.get(
        "/api/v1/users/me/history", headers=_bearer(admin), params={"limit": 2}
    )
    assert page.status_code == 200, page.text
    body = page.json()
    assert body["total"] == 3
    assert body["has_more"] is True
    assert [item["title"] for item in body["items"]] == ["Third", "Second"]
    assert body["items"][0]["watch_state"]["last_played_at"] == "2026-01-03T00:00:00Z"

    rest = await api_client.get(
        "/api/v1/users/me/history", headers=_bearer(admin), params={"limit": 2, "offset": 2}
    )
    assert rest.status_code == 200, rest.text
    assert [item["title"] for item in rest.json()["items"]] == ["First"]
    assert rest.json()["has_more"] is False

    created = await api_client.post(
        "/api/v1/users",
        json={"username": "viewer", "password": "correct horse", "library_ids": []},
        headers=_bearer(admin),
    )
    assert created.status_code == 201, created.text
    viewer = (
        await api_client.post(
            "/api/v1/auth/login", json={"username": "viewer", "password": "correct horse"}
        )
    ).json()
    viewer_id = await _user_id(db_sessionmaker, "viewer")
    await _state(
        db_sessionmaker,
        viewer_id,
        untouched,
        played=True,
        play_count=1,
        last_played_at=DATES[0],
    )

    denied = await api_client.get("/api/v1/users/me/history", headers=_bearer(viewer))
    assert denied.status_code == 200, denied.text
    assert denied.json()["items"] == []
    assert denied.json()["total"] == 0
