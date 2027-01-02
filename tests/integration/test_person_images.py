"""Integration tests for cast/person profile avatars."""

from io import BytesIO

import httpx
from PIL import Image as PILImage
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models import ItemPerson, Library, MediaItem, Movie, Person
from app.services.images.pipeline import ImagePipeline
from app.services.media.titles import sort_title
from app.services.metadata.base import ProviderImage

ADMIN = {"username": "admin", "password": "correct horse"}
VIEWER = {"username": "viewer", "password": "correct horse"}


def _png_bytes(width: int = 120, height: int = 180) -> bytes:
    buf = BytesIO()
    PILImage.new("RGB", (width, height), color=(120, 80, 200)).save(buf, format="PNG")
    return buf.getvalue()


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_person_profile_image_detail_search_and_serving(
    api_client: httpx.AsyncClient,
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    setup = await api_client.post("/api/v1/auth/setup", json=ADMIN)
    assert setup.status_code == 201
    admin_headers = _bearer(setup.json()["access_token"])

    user_res = await api_client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={**VIEWER, "role": "user"},
    )
    assert user_res.status_code == 201
    login_res = await api_client.post("/api/v1/auth/login", json=VIEWER)
    assert login_res.status_code == 200
    viewer_headers = _bearer(login_res.json()["access_token"])

    async with db_sessionmaker() as session:
        lib = Library(name="Movies", type="movie")
        session.add(lib)
        await session.flush()

        item = MediaItem(
            library_id=lib.id,
            type="movie",
            title="Test Film",
            sort_title=sort_title("Test Film"),
            year=2025,
            match_state="matched",
        )
        session.add(item)
        await session.flush()
        session.add(Movie(item_id=item.id))

        actor_with_photo = Person(name="Ada Photo", tmdb_id="101")
        actor_without_photo = Person(name="Bob Plain", tmdb_id="102")
        session.add_all([actor_with_photo, actor_without_photo])
        await session.flush()

        session.add_all(
            [
                ItemPerson(
                    item_id=item.id,
                    person_id=actor_with_photo.id,
                    role="cast",
                    character="Lead",
                    ordering=0,
                ),
                ItemPerson(
                    item_id=item.id,
                    person_id=actor_without_photo.id,
                    role="cast",
                    character="Support",
                    ordering=1,
                ),
            ]
        )
        await session.commit()
        item_id = item.id
        ada_id = actor_with_photo.id

    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "image/png"}, content=_png_bytes())

    pipeline = ImagePipeline(
        db_settings,
        db_sessionmaker,
        client=httpx.AsyncClient(transport=httpx.MockTransport(_handler)),
    )
    profile_url = "https://image.tmdb.org/t/p/w185/ada.png"
    stored_first = await pipeline.store_for_person(
        ada_id,
        "tmdb",
        [ProviderImage(kind="profile", source_url=profile_url, is_primary=True)],
    )
    stored_second = await pipeline.store_for_person(
        ada_id,
        "tmdb",
        [ProviderImage(kind="profile", source_url=profile_url, is_primary=True)],
    )
    assert stored_first == 1
    assert stored_second == 0

    detail = await api_client.get(f"/api/v1/items/{item_id}", headers=admin_headers)
    assert detail.status_code == 200
    people = {p["name"]: p for p in detail.json()["people"]}

    ada = people["Ada Photo"]
    assert ada["id"] == ada_id
    assert ada["image"] is not None
    assert ada["image"]["kind"] == "profile"
    assert ada["image"]["width"] == 120
    assert ada["image"]["height"] == 180
    assert ada["image"]["url"] == f"/api/v1/images/{ada['image']['id']}"
    assert ada["image"]["blurhash"]

    bob = people["Bob Plain"]
    assert bob["image"] is None

    img_res = await api_client.get(ada["image"]["url"], headers=admin_headers)
    assert img_res.status_code == 200
    assert img_res.headers["content-type"] == "image/webp"
    assert len(img_res.content) > 0

    denied_res = await api_client.get(ada["image"]["url"], headers=viewer_headers)
    assert denied_res.status_code == 404

    search_ada = await api_client.get(
        "/api/v1/search", params={"q": "Ada Photo", "type": "person"}, headers=admin_headers
    )
    assert search_ada.status_code == 200
    assert search_ada.json()["people"][0]["image"]["id"] == ada["image"]["id"]

    search_bob = await api_client.get(
        "/api/v1/search", params={"q": "Bob Plain", "type": "person"}, headers=admin_headers
    )
    assert search_bob.status_code == 200
    assert search_bob.json()["people"][0]["image"] is None
