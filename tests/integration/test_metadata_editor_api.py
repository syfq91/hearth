"""Integration tests for the admin metadata editor API."""

import io
from pathlib import Path

from httpx import AsyncClient
from PIL import Image as PILImage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.passwords import hash_password
from app.db.models import (
    AuditLog,
    Author,
    Book,
    BookSeries,
    Episode,
    Image,
    Library,
    LibraryPath,
    MediaItem,
    Movie,
    Season,
    Series,
    User,
)


def _png_bytes(color: str = "blue") -> bytes:
    img = PILImage.new("RGB", (32, 48), color=color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


async def _make_user_with_app_secret(
    api_client: AsyncClient,
    sessionmaker: async_sessionmaker[AsyncSession],
    username: str,
    role: str = "user",
) -> dict[str, str]:
    async with sessionmaker() as session:
        user = User(username=username, password_hash=hash_password("pw-123456"), role=role)
        session.add(user)
        await session.commit()
    resp = await api_client.post(
        "/api/v1/auth/login", json={"username": username, "password": "pw-123456"}
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def _seed_catalog(
    sessionmaker: async_sessionmaker[AsyncSession], tmp_path: Path
) -> dict[str, str]:
    media_root = tmp_path / "editor_media"
    media_root.mkdir(exist_ok=True)
    async with sessionmaker() as session:
        movie_lib = Library(id="lib-mov", name="Movies", type="movie")
        movie_lib.paths.append(LibraryPath(id="lp-mov", library_id="lib-mov", path=str(media_root)))
        book_lib = Library(id="lib-bk", name="Books", type="book")
        book_lib.paths.append(LibraryPath(id="lp-bk", library_id="lib-bk", path=str(media_root)))
        tv_lib = Library(id="lib-tv", name="TV", type="tv")
        tv_lib.paths.append(LibraryPath(id="lp-tv", library_id="lib-tv", path=str(media_root)))
        session.add_all([movie_lib, book_lib, tv_lib])

        movie_item = MediaItem(
            id="mov-1",
            library_id="lib-mov",
            type="movie",
            title="The Matrix",
            sort_title="matrix",
            year=1999,
            overview="Original overview",
            match_state="matched",
        )
        movie_item.movie = Movie(item_id="mov-1", tagline="Wake up", release_date="1999-03-31")
        session.add(movie_item)

        book_item = MediaItem(
            id="bk-1",
            library_id="lib-bk",
            type="book",
            title="Dune",
            sort_title="dune",
            year=1965,
            match_state="unmatched",
        )
        book_item.book = Book(item_id="bk-1", isbn="9780441172719")
        session.add(book_item)

        series_item = MediaItem(
            id="ser-1",
            library_id="lib-tv",
            type="series",
            title="Example Show",
            sort_title="example show",
            year=2024,
            match_state="matched",
        )
        series_item.series = Series(item_id="ser-1", status="Ended")
        season_item = MediaItem(
            id="sea-1",
            library_id="lib-tv",
            type="season",
            title="Season 1",
            sort_title="season 1",
            match_state="matched",
        )
        season_item.season = Season(item_id="sea-1", series_id="ser-1", season_number=1)
        ep_item = MediaItem(
            id="ep-1",
            library_id="lib-tv",
            type="episode",
            title="Pilot",
            sort_title="pilot",
            match_state="matched",
        )
        ep_item.episode = Episode(
            item_id="ep-1",
            series_id="ser-1",
            season_id="sea-1",
            season_number=1,
            episode_number=1,
        )
        session.add_all([series_item, season_item, ep_item])
        await session.commit()

    return {"movie": "mov-1", "book": "bk-1", "series": "ser-1", "season": "sea-1", "ep": "ep-1"}


async def test_metadata_editor_requires_admin(
    api_client: AsyncClient,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    ids = await _seed_catalog(db_sessionmaker, tmp_path)
    headers = await _make_user_with_app_secret(api_client, db_sessionmaker, "regular", role="user")

    assert (
        await api_client.get("/api/v1/admin/metadata/items", headers=headers)
    ).status_code == 403
    assert (
        await api_client.get(f"/api/v1/admin/items/{ids['movie']}/metadata", headers=headers)
    ).status_code == 403
    assert (
        await api_client.patch(
            f"/api/v1/admin/items/{ids['movie']}/metadata",
            json={"title": "Hacked"},
            headers=headers,
        )
    ).status_code == 403
    assert (
        await api_client.post(
            f"/api/v1/admin/items/{ids['movie']}/images",
            content=_png_bytes(),
            headers={**headers, "Content-Type": "image/png"},
        )
    ).status_code == 403


async def test_metadata_editor_tree_and_search(
    api_client: AsyncClient,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    ids = await _seed_catalog(db_sessionmaker, tmp_path)
    headers = await _make_user_with_app_secret(api_client, db_sessionmaker, "admin", role="admin")

    # Top-level items only by default
    top = await api_client.get("/api/v1/admin/metadata/items", headers=headers)
    assert top.status_code == 200
    top_ids = {item["id"] for item in top.json()["items"]}
    assert top_ids == {ids["movie"], ids["book"], ids["series"]}

    # Expand series -> season -> episode
    seasons = await api_client.get(
        "/api/v1/admin/metadata/items", params={"parent_id": ids["series"]}, headers=headers
    )
    assert seasons.status_code == 200
    assert [i["id"] for i in seasons.json()["items"]] == [ids["season"]]

    episodes = await api_client.get(
        "/api/v1/admin/metadata/items", params={"parent_id": ids["season"]}, headers=headers
    )
    assert episodes.status_code == 200
    assert [i["id"] for i in episodes.json()["items"]] == [ids["ep"]]

    # Filter by match_state
    unmatched = await api_client.get(
        "/api/v1/admin/metadata/items", params={"match_state": "unmatched"}, headers=headers
    )
    assert unmatched.status_code == 200
    assert [i["id"] for i in unmatched.json()["items"]] == [ids["book"]]

    # Search by title
    search = await api_client.get(
        "/api/v1/admin/metadata/items", params={"q": "Pilot"}, headers=headers
    )
    assert search.status_code == 200
    assert [i["id"] for i in search.json()["items"]] == [ids["ep"]]


async def test_metadata_editor_patch_movie_book_and_audit(
    api_client: AsyncClient,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    ids = await _seed_catalog(db_sessionmaker, tmp_path)
    headers = await _make_user_with_app_secret(api_client, db_sessionmaker, "admin", role="admin")

    # Partial movie update: recalculates sort_title, leaves overview untouched, clears tagline
    resp = await api_client.patch(
        f"/api/v1/admin/items/{ids['movie']}/metadata",
        json={
            "title": "The Matrix Reloaded",
            "tagline": None,
            "genres": ["Sci-Fi", "Action"],
        },
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["title"] == "The Matrix Reloaded"
    assert data["sort_title"] == "matrix reloaded"
    assert data["overview"] == "Original overview"
    assert data["tagline"] is None
    assert data["genres"] == ["Action", "Sci-Fi"]

    # Book update creates Author + BookSeries rows
    b_resp = await api_client.patch(
        f"/api/v1/admin/items/{ids['book']}/metadata",
        json={
            "author_name": "Frank Herbert",
            "series_name": "Dune Chronicles",
            "series_index": 1,
            "publisher": "Chilton Books",
            "page_count": 412,
        },
        headers=headers,
    )
    assert b_resp.status_code == 200
    b_data = b_resp.json()
    assert b_data["author_name"] == "Frank Herbert"
    assert b_data["series_name"] == "Dune Chronicles"
    assert b_data["series_index"] == 1.0
    assert b_data["publisher"] == "Chilton Books"
    assert b_data["page_count"] == 412

    async with db_sessionmaker() as session:
        assert await session.scalar(select(Author).where(Author.name == "Frank Herbert"))
        created_series = await session.scalar(
            select(BookSeries).where(BookSeries.name == "Dune Chronicles")
        )
        assert created_series is not None
        audits = list(
            await session.scalars(select(AuditLog).where(AuditLog.action == "item.metadata.update"))
        )
        assert len(audits) == 2

        # A second book library with the same series name must not reuse the first row
        other_lib = Library(name="Manga", type="book")
        session.add(other_lib)
        await session.flush()
        other_item = MediaItem(
            library_id=other_lib.id,
            type="book",
            title="Dune Manga Vol 1",
            sort_title="dune manga vol 1",
        )
        session.add(other_item)
        await session.flush()
        session.add(Book(item_id=other_item.id))
        await session.commit()
        other_lib_id = other_lib.id
        other_item_id = other_item.id
        first_series_id = created_series.id

    other_resp = await api_client.patch(
        f"/api/v1/admin/items/{other_item_id}/metadata",
        json={"series_name": "dune chronicles"},
        headers=headers,
    )
    assert other_resp.status_code == 200

    async with db_sessionmaker() as session:
        other_book = await session.get(Book, other_item_id)
        assert other_book is not None
        assert other_book.series_id is not None
        assert other_book.series_id != first_series_id
        other_series = await session.get(BookSeries, other_book.series_id)
        assert other_series is not None
        assert other_series.library_id == other_lib_id


async def test_metadata_editor_upload_image(
    api_client: AsyncClient,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    ids = await _seed_catalog(db_sessionmaker, tmp_path)
    headers = await _make_user_with_app_secret(api_client, db_sessionmaker, "admin", role="admin")

    # Reject unsupported content type
    bad_type = await api_client.post(
        f"/api/v1/admin/items/{ids['book']}/images",
        content=b"not an image",
        headers={**headers, "Content-Type": "text/plain"},
    )
    assert bad_type.status_code == 422

    # Reject corrupt image bytes
    bad_img = await api_client.post(
        f"/api/v1/admin/items/{ids['book']}/images",
        content=b"not actually a png",
        headers={**headers, "Content-Type": "image/png"},
    )
    assert bad_img.status_code == 422

    # Accept valid PNG upload
    ok = await api_client.post(
        f"/api/v1/admin/items/{ids['book']}/images",
        params={"kind": "poster"},
        content=_png_bytes("green"),
        headers={**headers, "Content-Type": "image/png"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["kind"] == "poster"
    assert body["is_primary"] is True
    assert body["provider"] == "manual"
    assert body["width"] == 32
    assert body["height"] == 48

    async with db_sessionmaker() as session:
        img = await session.get(Image, body["id"])
        assert img is not None
        assert img.provider == "manual"
        assert Path(img.local_path).is_file()
        audit = await session.scalar(select(AuditLog).where(AuditLog.action == "item.image.upload"))
        assert audit is not None
