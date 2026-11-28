"""Unit tests for the Simkl watch-status plugin and its dispatch contract."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import select

from app.core.plugins.base import PluginContext, PluginStatus
from app.core.plugins.manager import PluginManager
from app.core.plugins.storage import save_plugin_state
from app.db.models import Episode, Job, Library, MediaItem, Season
from app.services.jobs.types import JobContext
from app.services.scrobbling.dispatch import (
    SCROBBLE_PLUGIN_JOB_TYPE,
    enqueue_watch_events,
    scrobble_plugin_job,
)
from plugins.simkl.client import SimklAuthError, SimklClient, SimklError, SimklPending
from plugins.simkl.mapping import build_history_payload, simkl_ids
from plugins.simkl.plugin import SimklPlugin
from plugins.simkl.store import (
    DeviceLink,
    SimklToken,
    SimklUserSettings,
    delete_token,
    load_link,
    load_settings,
    load_token,
    save_link,
    save_settings,
    save_token,
)

PLUGIN_ID = "org.hearth.plugins.simkl"
PLUGIN_DIR = Path(__file__).resolve().parents[2] / "plugins" / "simkl"
STAMP = datetime(2026, 5, 1, 20, 0, tzinfo=UTC)


def _manifest() -> Any:
    from app.core.plugins.manifest import load_manifest

    return load_manifest(PLUGIN_DIR / "plugin.json")


def _context(db_settings: Any, sessionmaker: Any) -> PluginContext:
    return PluginContext(
        settings=db_settings,
        sessionmaker=sessionmaker,
        logger=logging.getLogger("test.simkl"),
        data_dir=db_settings.data_dir,
        plugin_dir=PLUGIN_DIR,
    )


def _movie() -> MediaItem:
    return MediaItem(
        id="movie-1",
        library_id="lib-1",
        type="movie",
        title="Dune: Part Two",
        sort_title="Dune: Part Two",
        year=2024,
        provider_ids={"tmdb": 693134, "imdb": "tt15239678"},
    )


def _series() -> MediaItem:
    return MediaItem(
        id="series-1",
        type="series",
        title="The Last of Us",
        sort_title="The Last of Us",
        year=2023,
        provider_ids={"tmdb": "100088", "tvdb": "290272"},
    )


def test_manifest_declares_scrobbler_and_device_flow() -> None:
    manifest = _manifest()
    assert manifest.id == PLUGIN_ID
    assert "scrobbler" in manifest.capabilities
    assert "api.router" in manifest.capabilities
    assert manifest.config_schema is not None
    assert manifest.config_schema["required"] == ["client_id"]
    assert manifest.config_schema["properties"]["client_secret"]["secret"] is True


def test_simkl_ids_filters_and_normalizes() -> None:
    assert simkl_ids({"simkl": "42", "imdb": "tt1", "tmdb": 7, "slug": "bad"}) == {
        "simkl": 42,
        "imdb": "tt1",
        "tmdb": "7",
    }
    assert simkl_ids({"simkl": "not-a-number"}) == {}
    assert simkl_ids(None) == {}


def test_build_history_payload_movie() -> None:
    payload = build_history_payload(_movie(), None, STAMP)
    assert payload is not None
    assert payload["movies"][0]["ids"] == {"imdb": "tt15239678", "tmdb": "693134"}
    assert payload["movies"][0]["watched_at"] == "2026-05-01T20:00:00Z"


def test_build_history_payload_series_season_episode() -> None:
    series = _series()

    whole = build_history_payload(series, None, STAMP)
    assert whole is not None
    assert whole["shows"][0]["watched_at"] == "2026-05-01T20:00:00Z"

    season_item = MediaItem(id="season-1", type="season", title="Season 2", sort_title="Season 2")
    season_item.season = Season(item_id="season-1", series_id=series.id, season_number=2)
    season_payload = build_history_payload(season_item, series, STAMP)
    assert season_payload is not None
    assert season_payload["shows"][0]["seasons"] == [
        {"number": 2, "watched_at": "2026-05-01T20:00:00Z"}
    ]

    episode_item = MediaItem(
        id="ep-1",
        type="episode",
        title="S1E4",
        sort_title="S1E4",
        provider_ids={"tvdb": "123", "imdb": "tt9"},
    )
    episode_item.episode = Episode(
        item_id="ep-1",
        series_id=series.id,
        season_number=1,
        episode_number=4,
    )
    episode_payload = build_history_payload(episode_item, series, STAMP)
    assert episode_payload is not None
    assert episode_payload["shows"][0]["seasons"] == [
        {
            "number": 1,
            "episodes": [
                {
                    "number": 4,
                    "watched_at": "2026-05-01T20:00:00Z",
                    "ids": {"tvdb": "123"},
                }
            ],
        }
    ]


def test_build_history_payload_falls_back_to_title_and_year() -> None:
    no_ids = MediaItem(id="x", type="movie", title="Unknown", sort_title="Unknown", year=1999)
    payload = build_history_payload(no_ids, None, STAMP)
    assert payload is not None
    assert payload["movies"][0] == {
        "title": "Unknown",
        "year": 1999,
        "watched_at": "2026-05-01T20:00:00Z",
    }


def test_build_history_payload_skips_unsupported_items() -> None:
    book = MediaItem(id="b", type="book", title="Book", sort_title="Book")
    assert build_history_payload(book, None, STAMP) is None

    episode = MediaItem(id="e", type="episode", title="Ep", sort_title="Ep")
    assert build_history_payload(episode, None, STAMP) is None


@pytest.mark.asyncio
async def test_token_and_link_store_round_trip(db_sessionmaker: Any) -> None:
    token = SimklToken(
        access_token="access-123",
        refresh_token="refresh-456",
        expires_at=datetime.now(UTC) + timedelta(days=8),
        scope="media:read media:write",
    )
    await save_token(db_sessionmaker, "user-1", token)
    loaded = await load_token(db_sessionmaker, "user-1")
    assert loaded is not None
    assert loaded.access_token == "access-123"
    assert loaded.refresh_token == "refresh-456"
    assert loaded.needs_refresh is False

    link = DeviceLink(
        device_code="device-secret",
        user_code="ABCD-1234",
        verification_uri="https://simkl.com/pin",
        verification_uri_complete="https://simkl.com/pin?user_code=ABCD-1234",
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
        interval=5,
    )
    await save_link(db_sessionmaker, "user-1", link)
    stored_link = await load_link(db_sessionmaker, "user-1")
    assert stored_link is not None
    assert stored_link.user_code == "ABCD-1234"
    assert stored_link.expired is False

    await delete_token(db_sessionmaker, "user-1")
    assert await load_token(db_sessionmaker, "user-1") is None


@pytest.mark.asyncio
async def test_device_flow_client_requests() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/oauth2/device":
            return httpx.Response(
                200,
                json={
                    "device_code": "device-secret",
                    "user_code": "ABCD-1234",
                    "verification_uri": "https://simkl.com/pin",
                    "verification_uri_complete": "https://simkl.com/pin?user_code=ABCD-1234",
                    "expires_in": 900,
                    "interval": 5,
                },
            )
        if request.url.path == "/oauth2/token":
            return httpx.Response(
                200,
                json={"access_token": "access-1", "refresh_token": "refresh-1", "expires_in": 3600},
            )
        return httpx.Response(404, json={"error": "not_found"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = SimklClient(client_id="cid", client=http)
        link = await client.start_device_link()
        assert link.user_code == "ABCD-1234"
        assert link.interval == 5
        token = await client.exchange_device(link.device_code)
        assert token.access_token == "access-1"
        assert token.refresh_token == "refresh-1"

    device_request = next(r for r in seen if r.url.path == "/oauth2/device")
    assert device_request.url.params["client_id"] == "cid"
    assert device_request.headers["simkl-api-key"] == "cid"
    assert device_request.url.params["app-name"] == "Hearth"
    assert "media%3Aread+media%3Awrite" in device_request.content.decode()
    token_request = next(r for r in seen if r.url.path == "/oauth2/token")
    assert "device_secret" not in token_request.content.decode()
    assert "device-secret" in token_request.content.decode()


@pytest.mark.asyncio
async def test_sync_history_refreshes_once_and_can_remove() -> None:
    paths: list[str] = []
    authorizations: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        authorizations.append(request.headers.get("authorization"))
        if len(paths) == 1:
            return httpx.Response(401, json={"error": "invalid_token"})
        if request.url.path == "/oauth2/token":
            return httpx.Response(
                200,
                json={"access_token": "access-2", "refresh_token": "refresh-2", "expires_in": 3600},
            )
        return httpx.Response(201, json={"added": {"movies": 1}, "not_found": {}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = SimklClient(client_id="cid", client=http)
        token = SimklToken(access_token="old", refresh_token="refresh-1")
        saved: list[SimklToken] = []

        async def on_refresh(refreshed: SimklToken) -> None:
            saved.append(refreshed)

        await client.sync_history(
            token,
            {"movies": [{"ids": {"imdb": "tt1"}}]},
            remove=True,
            on_token_refreshed=on_refresh,
        )

    assert paths == ["/sync/history/remove", "/oauth2/token", "/sync/history/remove"]
    assert authorizations[0] == "Bearer old"
    assert authorizations[-1] == "Bearer access-2"
    assert saved[0].access_token == "access-2"


@pytest.mark.asyncio
async def test_exchange_device_pending() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "authorization_pending"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = SimklClient(client_id="cid", client=http)
        with pytest.raises(SimklPending):
            await client.exchange_device("device-secret")


@pytest.mark.asyncio
async def test_scrobble_push_and_remove(
    db_settings: Any, db_sessionmaker: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = SimklPlugin(_context(db_settings, db_sessionmaker), _manifest())
    token = SimklToken(access_token="access-1")
    await save_token(db_sessionmaker, "user-1", token)

    calls: list[tuple[dict[str, Any], bool]] = []

    async def fake_sync(
        current: SimklToken,
        payload: dict[str, Any],
        *,
        remove: bool,
        on_token_refreshed: Any,
    ) -> None:
        calls.append((payload, remove))

    fake_client = type("FakeClient", (), {"sync_history": staticmethod(fake_sync)})()
    monkeypatch.setattr(plugin, "_client", fake_client)

    await plugin.scrobble("user-1", "movie-1", STAMP, watched=True)
    await plugin.scrobble("user-1", "movie-1", STAMP, watched=False)

    assert len(calls) == 0  # Item is not in the database, so no payload can be built.

    async with db_sessionmaker() as session:
        session.add(Library(id="lib-1", name="Movies", type="movie"))
        session.add(_movie())
        await session.commit()

    await plugin.scrobble("user-1", "movie-1", STAMP, watched=True)
    await plugin.scrobble("user-1", "movie-1", STAMP, watched=False)

    assert [remove for _, remove in calls] == [False, True]
    assert calls[0][0]["movies"][0]["ids"]["tmdb"] == "693134"


@pytest.mark.asyncio
async def test_scrobble_reraises_transient_errors(
    db_settings: Any, db_sessionmaker: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = SimklPlugin(_context(db_settings, db_sessionmaker), _manifest())
    await save_token(db_sessionmaker, "user-1", SimklToken(access_token="access-1"))

    async with db_sessionmaker() as session:
        session.add(Library(id="lib-1", name="Movies", type="movie"))
        session.add(_movie())
        await session.commit()

    async def failing_sync(*args: Any, **kwargs: Any) -> None:
        raise SimklError("HTTP 503")

    fake_client = type("FakeClient", (), {"sync_history": staticmethod(failing_sync)})()
    monkeypatch.setattr(plugin, "_client", fake_client)

    with pytest.raises(SimklError):
        await plugin.scrobble("user-1", "movie-1", STAMP)


@pytest.mark.asyncio
async def test_dispatch_enqueues_and_delivers(db_settings: Any, db_sessionmaker: Any) -> None:
    plugin = SimklPlugin(_context(db_settings, db_sessionmaker), _manifest())
    manager = PluginManager(db_settings, db_sessionmaker)
    manager.plugins[PLUGIN_ID] = plugin

    await save_plugin_state(db_sessionmaker, PLUGIN_ID, config={"client_id": "cid"})

    async with db_sessionmaker() as session:
        await enqueue_watch_events(
            session,
            manager,
            user_id="user-1",
            item_ids=["item-1"],
            watched=False,
            watched_at=STAMP,
        )
        await session.commit()
        jobs = (await session.scalars(select(Job))).all()
        assert len(jobs) == 1
        assert jobs[0].type == SCROBBLE_PLUGIN_JOB_TYPE
        assert jobs[0].payload["watched"] is False

    # Simulate a worker whose in-memory plugin state predates the admin config.
    plugin.status = PluginStatus.DISABLED
    received: list[tuple[str, bool]] = []

    async def fake_scrobble(user_id: str, item_id: str, at: datetime, *, watched: bool) -> None:
        received.append((item_id, watched))

    plugin.scrobble = fake_scrobble  # type: ignore[method-assign]
    await scrobble_plugin_job(
        JobContext(
            job_id="job-1",
            payload=jobs[0].payload,
            report_progress=_noop_progress,
            is_cancelled=_not_cancelled,
            settings=db_settings,
            sessionmaker=db_sessionmaker,
            plugin_manager=manager,
        )
    )
    assert received == [("item-1", False)]


@pytest.mark.asyncio
async def test_history_conflict_is_success() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(409, json={"error": "already_watched"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = SimklClient(client_id="cid", client=http)
        await client.sync_history(
            SimklToken(access_token="access-1"), {"movies": [{"ids": {"imdb": "tt1"}}]}
        )


@pytest.mark.asyncio
async def test_settings_store_defaults_and_round_trip(db_sessionmaker: Any) -> None:
    assert await load_settings(db_sessionmaker, "user-1") == SimklUserSettings()
    settings = SimklUserSettings(
        scrobble_movies=False, sync_watched_marks=False, min_length_minutes=42
    )
    await save_settings(db_sessionmaker, "user-1", settings)
    assert await load_settings(db_sessionmaker, "user-1") == settings
    assert SimklUserSettings.from_payload({"min_length_minutes": 9999}).min_length_minutes == 600


@pytest.mark.asyncio
async def test_scrobble_honours_user_settings(
    db_settings: Any, db_sessionmaker: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = SimklPlugin(_context(db_settings, db_sessionmaker), _manifest())
    await save_token(db_sessionmaker, "user-1", SimklToken(access_token="access-1"))
    async with db_sessionmaker() as session:
        session.add(Library(id="lib-1", name="Movies", type="movie"))
        session.add(
            MediaItem(
                id="movie-1",
                library_id="lib-1",
                type="movie",
                title="Dune: Part Two",
                sort_title="Dune: Part Two",
                year=2024,
                runtime_seconds=600,
                provider_ids={"tmdb": 693134},
            )
        )
        await session.commit()

    calls: list[bool] = []

    async def fake_sync(*args: Any, **kwargs: Any) -> None:
        calls.append(bool(kwargs.get("remove")))

    monkeypatch.setattr(
        plugin, "_client", type("FakeClient", (), {"sync_history": staticmethod(fake_sync)})()
    )

    await save_settings(db_sessionmaker, "user-1", SimklUserSettings(scrobble_movies=False))
    await plugin.scrobble("user-1", "movie-1", STAMP, source="playback")
    assert calls == []

    await save_settings(
        db_sessionmaker,
        "user-1",
        SimklUserSettings(sync_watched_marks=False, min_length_minutes=20),
    )
    await plugin.scrobble("user-1", "movie-1", STAMP, source="manual")
    await plugin.scrobble("user-1", "movie-1", STAMP, source="playback")
    assert calls == []  # playback is still blocked by the 20-minute minimum

    await save_settings(db_sessionmaker, "user-1", SimklUserSettings(sync_watched_marks=False))
    await plugin.scrobble("user-1", "movie-1", STAMP, source="manual")
    await plugin.scrobble("user-1", "movie-1", STAMP, source="playback")
    assert calls == [False]  # only playback pushes when manual mirroring is off


@pytest.mark.asyncio
async def test_bulk_unmark_is_not_mirrored(
    db_settings: Any, db_sessionmaker: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = SimklPlugin(_context(db_settings, db_sessionmaker), _manifest())
    await save_token(db_sessionmaker, "user-1", SimklToken(access_token="access-1"))
    async with db_sessionmaker() as session:
        session.add(Library(id="lib-1", name="Shows", type="tv"))
        session.add(
            MediaItem(
                id="series-1",
                library_id="lib-1",
                type="series",
                title="Show",
                sort_title="Show",
                provider_ids={"tvdb": "290272"},
            )
        )
        await session.commit()

    calls: list[bool] = []

    async def fake_sync(*args: Any, **kwargs: Any) -> None:
        calls.append(bool(kwargs.get("remove")))

    monkeypatch.setattr(
        plugin, "_client", type("FakeClient", (), {"sync_history": staticmethod(fake_sync)})()
    )

    await plugin.scrobble("user-1", "series-1", STAMP, watched=False)
    assert calls == []
    await plugin.scrobble("user-1", "series-1", STAMP, watched=True)
    assert calls == [False]


@pytest.mark.asyncio
async def test_auth_error_clears_token(
    db_settings: Any, db_sessionmaker: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = SimklPlugin(_context(db_settings, db_sessionmaker), _manifest())
    await save_token(db_sessionmaker, "user-1", SimklToken(access_token="access-1"))
    async with db_sessionmaker() as session:
        session.add(Library(id="lib-1", name="Movies", type="movie"))
        session.add(_movie())
        await session.commit()

    async def failing_sync(*args: Any, **kwargs: Any) -> None:
        raise SimklAuthError("invalid token")

    monkeypatch.setattr(
        plugin,
        "_client",
        type("FakeClient", (), {"sync_history": staticmethod(failing_sync)})(),
    )
    await plugin.scrobble("user-1", "movie-1", STAMP)
    assert await load_token(db_sessionmaker, "user-1") is None


async def _noop_progress(value: float) -> None:
    return None


async def _not_cancelled() -> bool:
    return False
