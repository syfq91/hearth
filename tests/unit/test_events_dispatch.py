"""Unit tests for server event dispatch to notification plugins."""

import asyncio
from datetime import UTC
from typing import Any

import pytest

from app.core.plugins.base import PluginStatus
from app.services.events import get_broadcaster, publish_event


class _Plugin:
    def __init__(self, *, fail: bool = False) -> None:
        self.status = PluginStatus.ACTIVE
        self.fail = fail
        self.events: list[Any] = []

    async def on_event(self, event: Any) -> None:
        self.events.append(event)
        if self.fail:
            raise RuntimeError("boom")


class _Manager:
    def __init__(self, plugins: list[Any]) -> None:
        self.plugins = plugins
        self.capabilities: list[str] = []

    def get_plugins_with_capability(self, capability: str) -> list[Any]:
        self.capabilities.append(capability)
        return self.plugins


@pytest.mark.asyncio
async def test_publish_event_fans_out_to_notification_plugins() -> None:
    good = _Plugin()
    broken = _Plugin(fail=True)
    manager = _Manager([good, broken])
    queue = await get_broadcaster().subscribe()
    try:
        await publish_event("playback.active", {"item_id": "item_1"}, manager)
        for _ in range(10):
            if good.events and broken.events:
                break
            await asyncio.sleep(0)
        await asyncio.sleep(0)

        assert manager.capabilities == ["notification"]
        assert len(good.events) == 1
        assert len(broken.events) == 1
        event = good.events[0]
        assert event.event_type == "playback.active"
        assert event.payload == {"item_id": "item_1"}
        assert event.timestamp.tzinfo == UTC
        assert queue.get_nowait() == {
            "event": "playback.active",
            "data": {"item_id": "item_1"},
        }
    finally:
        await get_broadcaster().unsubscribe(queue)


@pytest.mark.asyncio
async def test_publish_event_without_manager_keeps_sse_delivery() -> None:
    queue = await get_broadcaster().subscribe()
    try:
        await publish_event("playback.progress", {"position_ms": 100})
        assert queue.get_nowait() == {
            "event": "playback.progress",
            "data": {"position_ms": 100},
        }
    finally:
        await get_broadcaster().unsubscribe(queue)
