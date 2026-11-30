"""Integration tests for plugin-contributed external URLs."""

from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import Library, MediaItem

ADMIN = {"username": "admin", "password": "correct horse"}


class _Plugin:
    def __init__(self, urls: list[dict[str, str]], *, fail: bool = False) -> None:
        self.urls = urls
        self.fail = fail

    def get_external_urls(self, item: Any) -> list[dict[str, str]]:
        if self.fail:
            raise RuntimeError("boom")
        return self.urls


class _Manager:
    def __init__(self, plugins: list[Any]) -> None:
        self.plugins = plugins
        self.capabilities: list[str] = []

    def get_plugins_with_capability(self, capability: str) -> list[Any]:
        self.capabilities.append(capability)
        return self.plugins


async def _setup(client: httpx.AsyncClient) -> dict[str, str]:
    res = await client.post("/api/v1/auth/setup", json=ADMIN)
    assert res.status_code == 201
    return res.json()


def _bearer(tokens: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


@pytest.mark.asyncio
async def test_external_urls_endpoint(
    api_client: httpx.AsyncClient,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    admin = await _setup(api_client)
    async with db_sessionmaker() as session:
        library = Library(name="External URLs movies", type="movie")
        session.add(library)
        await session.flush()
        item = MediaItem(
            library_id=library.id,
            type="movie",
            title="Sky",
            sort_title="Sky",
            match_state="matched",
        )
        session.add(item)
        await session.commit()
        item_id = item.id

    api_client._transport.app.state.plugin_manager = _Manager(
        [
            _Plugin([{"name": "Simkl", "url": "https://simkl.com/movies/1"}]),
            _Plugin([], fail=True),
        ]
    )

    res = await api_client.get(f"/api/v1/items/{item_id}/external-urls", headers=_bearer(admin))
    assert res.status_code == 200, res.text
    assert res.json() == {"urls": [{"name": "Simkl", "url": "https://simkl.com/movies/1"}]}

    missing = await api_client.get(
        "/api/v1/items/does-not-exist/external-urls", headers=_bearer(admin)
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "item_not_found"

    unauth = await api_client.get(f"/api/v1/items/{item_id}/external-urls")
    assert unauth.status_code == 401
