"""Trickplay sprite serving: media-token scope and library containment."""

from collections.abc import AsyncIterator
from uuid import uuid4

import httpx
import pytest
from asgi_lifespan import LifespanManager
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models import Library, LibraryPath, MediaFile, MediaItem, Movie
from app.main import create_app
from app.services.media.titles import sort_title
from app.services.trickplay.sprites import sprite_dir

ADMIN = {"username": "admin", "password": "correct horse"}
INTERVAL = 10


@pytest.fixture
async def trickplay_client(db_settings: Settings) -> AsyncIterator[httpx.AsyncClient]:
    settings = db_settings.model_copy(update={"trickplay_enabled": True})
    application = create_app(settings)
    async with LifespanManager(application, startup_timeout=30):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client


def _bearer(tokens: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def _seed_item(
    settings: Settings,
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    outside_root: bool = False,
) -> tuple[str, str]:
    root = settings.media_dir / f"Movies {uuid4().hex[:8]}"
    root.mkdir(parents=True, exist_ok=True)
    video = root / "movie.mp4"
    video.write_bytes(b"video")
    digest = uuid4().hex * 2

    async with sessionmaker() as session:
        library = Library(name=f"Movies {uuid4().hex[:8]}", type="movie")
        library.paths.append(LibraryPath(path=str(root)))
        session.add(library)
        await session.flush()

        item = MediaItem(
            library_id=library.id,
            type="movie",
            title="Trickplay Movie",
            sort_title=sort_title("Trickplay Movie"),
            year=2024,
            match_state="matched",
        )
        item.movie = Movie()
        session.add(item)
        await session.flush()

        path = settings.media_dir / "outside.mp4" if outside_root else video
        path.write_bytes(b"video")
        media_file = MediaFile(
            item_id=item.id,
            path=str(path),
            size_bytes=5,
            mtime=video.stat().st_mtime,
            partial_hash=digest,
            container="mov,mp4",
            duration_seconds=30.0,
            streams_json={},
        )
        session.add(media_file)
        await session.commit()

        target = sprite_dir(settings.transcode_dir, media_file.id, digest, INTERVAL)
        target.mkdir(parents=True, exist_ok=True)
        (target / "sprite.jpg").write_bytes(b"JPEGDATA")
        return item.id, media_file.id


async def test_sprite_serving_with_bearer_and_scoped_media_token(
    trickplay_client: httpx.AsyncClient,
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    setup = await trickplay_client.post("/api/v1/auth/setup", json=ADMIN)
    assert setup.status_code == 201
    tokens = setup.json()
    item_id, file_id = await _seed_item(db_settings, db_sessionmaker)

    url = f"/api/v1/trickplay/{file_id}/sprite.jpg?interval={INTERVAL}"
    bearer = await trickplay_client.get(url, headers=_bearer(tokens))
    assert bearer.status_code == 200, bearer.text
    assert bearer.content == b"JPEGDATA"
    assert bearer.headers["content-type"].startswith("image/jpeg")

    minted = await trickplay_client.post(
        "/api/v1/auth/media-tokens", json={"item_id": item_id}, headers=_bearer(tokens)
    )
    assert minted.status_code == 201
    media_token = minted.json()["token"]
    scoped = await trickplay_client.get(f"{url}&token={media_token}")
    assert scoped.status_code == 200, scoped.text
    assert scoped.content == b"JPEGDATA"


async def test_sprite_rejects_other_item_token_and_outside_path(
    trickplay_client: httpx.AsyncClient,
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    setup = await trickplay_client.post("/api/v1/auth/setup", json=ADMIN)
    assert setup.status_code == 201
    tokens = setup.json()
    item_id, file_id = await _seed_item(db_settings, db_sessionmaker)
    _, outside_file_id = await _seed_item(db_settings, db_sessionmaker, outside_root=True)

    minted = await trickplay_client.post(
        "/api/v1/auth/media-tokens",
        json={"item_id": str(uuid4())},
        headers=_bearer(tokens),
    )
    assert minted.status_code == 201
    wrong = await trickplay_client.get(
        f"/api/v1/trickplay/{file_id}/sprite.jpg?interval={INTERVAL}&token={minted.json()['token']}"
    )
    assert wrong.status_code == 404
    assert wrong.json()["error"]["code"] == "file_not_found"

    outside = await trickplay_client.get(
        f"/api/v1/trickplay/{outside_file_id}/sprite.jpg?interval={INTERVAL}",
        headers=_bearer(tokens),
    )
    assert outside.status_code == 404
    assert outside.json()["error"]["code"] == "file_not_found"


async def test_sprite_not_found_when_disabled_or_missing(
    trickplay_client: httpx.AsyncClient,
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    setup = await trickplay_client.post("/api/v1/auth/setup", json=ADMIN)
    assert setup.status_code == 201
    _, file_id = await _seed_item(db_settings, db_sessionmaker)

    wrong_interval = await trickplay_client.get(
        f"/api/v1/trickplay/{file_id}/sprite.jpg?interval=5", headers=_bearer(setup.json())
    )
    assert wrong_interval.status_code == 404

    target = sprite_dir(db_settings.transcode_dir, file_id, "a" * 40, INTERVAL)
    assert target.parent.parent == db_settings.transcode_dir / "trickplay"
