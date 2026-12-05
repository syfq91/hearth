"""Unit tests for the in-memory playback session registry."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app.services.playback_sessions import (
    SESSION_IDLE_TIMEOUT_SECONDS,
    PlaybackSessionRegistry,
    parse_user_agent,
)


def test_parse_user_agent_common_clients() -> None:
    assert parse_user_agent(
        "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
    ) == (
        "Firefox",
        "Linux",
    )
    assert parse_user_agent(
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "Chrome/125.0.0.0 Safari/537.36"
    ) == ("Chrome", "Windows")
    assert parse_user_agent("Hearth-Android/1.0 (Android 14)") == ("Hearth Android", "Android")
    assert parse_user_agent(None) == ("Web Client", "Unknown Device")


def test_registry_upsert_update_remove_and_multi_device() -> None:
    registry = PlaybackSessionRegistry(idle_timeout_seconds=95)
    t0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)

    s1 = registry.upsert(
        user_id="u1",
        username="alice",
        item_id="i1",
        library_id="lib1",
        item_type="movie",
        title="Arrival",
        subtitle="2016",
        image_id="img1",
        position_ms=10_000,
        duration_ms=120_000,
        state="playing",
        device_id="dev-a",
        device_name="Linux",
        client_name="Firefox",
        now=t0,
    )
    s2 = registry.upsert(
        user_id="u1",
        username="alice",
        item_id="i1",
        library_id="lib1",
        item_type="movie",
        title="Arrival",
        subtitle="2016",
        image_id="img1",
        position_ms=5_000,
        duration_ms=120_000,
        state="paused",
        device_id="dev-b",
        device_name="Android",
        client_name="Hearth Android",
        now=t0 + timedelta(seconds=5),
    )

    assert s1.session_key != s2.session_key
    active = registry.list_active(now=t0 + timedelta(seconds=10))
    assert [s.device_id for s in active] == ["dev-b", "dev-a"]

    # Update dev-a preserves started_at and updates position/state.
    updated = registry.upsert(
        user_id="u1",
        username="alice",
        item_id="i1",
        library_id="lib1",
        item_type="movie",
        title="Arrival",
        subtitle="2016",
        image_id="img1",
        position_ms=30_000,
        duration_ms=120_000,
        state="playing",
        device_id="dev-a",
        device_name="Linux",
        client_name="Firefox",
        now=t0 + timedelta(seconds=20),
    )
    assert updated.started_at == t0
    assert updated.position_ms == 30_000

    assert registry.remove("u1", "i1", "dev-b") is not None
    assert [s.device_id for s in registry.list_active(now=t0 + timedelta(seconds=21))] == ["dev-a"]


def test_registry_prunes_stale_sessions() -> None:
    registry = PlaybackSessionRegistry(idle_timeout_seconds=SESSION_IDLE_TIMEOUT_SECONDS)
    t0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)

    registry.upsert(
        user_id="u1",
        username="alice",
        item_id="i1",
        library_id="lib1",
        item_type="movie",
        title="Arrival",
        subtitle="2016",
        image_id=None,
        position_ms=1_000,
        duration_ms=100_000,
        state="playing",
        device_id="dev-a",
        device_name="Linux",
        client_name="Firefox",
        now=t0,
    )

    assert len(registry.list_active(now=t0 + timedelta(seconds=94))) == 1
    assert len(registry.list_active(now=t0 + timedelta(seconds=96))) == 0


def test_registry_joins_transcode_session_metrics() -> None:
    registry = PlaybackSessionRegistry()
    t0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
    registry.upsert(
        user_id="u1",
        username="alice",
        item_id="i1",
        library_id="lib1",
        item_type="movie",
        title="Arrival",
        subtitle="2016",
        image_id=None,
        position_ms=1_000,
        duration_ms=100_000,
        state="playing",
        device_id="dev-a",
        device_name="Linux",
        client_name="Firefox",
        now=t0,
    )

    fake_tc = SimpleNamespace(
        id="tc-123",
        user_id="u1",
        item_id="i1",
        plan=SimpleNamespace(mode="transcode"),
        is_hardware=True,
        fps=59.9,
        speed="2.4",
    )
    fake_mgr = SimpleNamespace(list_sessions=lambda: [fake_tc])

    active = registry.list_active(fake_mgr, now=t0)  # type: ignore[arg-type]
    assert len(active) == 1
    assert active[0].play_method == "transcode"
    assert active[0].transcode_session_id == "tc-123"
    assert active[0].is_hardware is True
    assert active[0].fps == 59.9
    assert active[0].speed == "2.4"
