"""In-memory pub/sub event broadcaster for real-time events."""

import asyncio
import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.base import utcnow
from app.services.notifications.dispatch import (
    enqueue_notification_events,
    enqueue_notification_events_with_sessionmaker,
)

logger = logging.getLogger("app.services.events")
_background_tasks: set[asyncio.Task[None]] = set()


class EventBroadcaster:
    """Lightweight in-memory event broadcaster distributing events to active SSE connections."""

    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self._lock = asyncio.Lock()

    async def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
        async with self._lock:
            self._subscribers.add(queue)
        return queue

    async def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        async with self._lock:
            self._subscribers.discard(queue)

    def publish(self, event_type: str, data: dict[str, Any]) -> None:
        """Publish an event to all subscribers without blocking."""
        dead_queues: list[asyncio.Queue[dict[str, Any]]] = []
        payload = {"event": event_type, "data": data}
        for q in list(self._subscribers):
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                dead_queues.append(q)
            except Exception:  # noqa: BLE001 - prune dead subscribers on any send failure
                dead_queues.append(q)

        for dq in dead_queues:
            self._subscribers.discard(dq)


_GLOBAL_BROADCASTER = EventBroadcaster()


def get_broadcaster() -> EventBroadcaster:
    """Return the global event broadcaster instance."""
    return _GLOBAL_BROADCASTER


async def publish_event(
    event_type: str,
    data: dict[str, Any],
    manager: Any | None = None,
    *,
    session: AsyncSession | None = None,
    sessionmaker: async_sessionmaker[AsyncSession] | None = None,
) -> None:
    """Publish an event to SSE subscribers and active notification plugins.

    When ``session`` or ``sessionmaker`` is provided, notification delivery is
    enqueued as durable ``notify.plugin`` jobs in SQLite (with ``session``
    leaving transaction commit to the caller). Otherwise, falls back to
    in-memory task dispatch.
    """
    get_broadcaster().publish(event_type, data)
    if manager is None:
        return

    if session is not None:
        await enqueue_notification_events(session, manager, event_type=event_type, data=data)
        return
    if sessionmaker is not None:
        await enqueue_notification_events_with_sessionmaker(
            sessionmaker, manager, event_type=event_type, data=data
        )
        return

    # Imported here because plugin bases import services that import this module.
    from app.core.plugins.base import PluginStatus, ServerEvent
    from app.core.plugins.manifest import PluginCapability

    async def deliver(plugin: Any) -> None:
        try:
            await plugin.on_event(ServerEvent(event_type, dict(data), utcnow()))
        except Exception:
            plugin_id = getattr(getattr(plugin, "manifest", None), "id", None)
            logger.exception("notification plugin event failed", extra={"plugin_id": plugin_id})

    for plugin in manager.get_plugins_with_capability(PluginCapability.NOTIFICATION):
        if getattr(plugin, "status", PluginStatus.ACTIVE) == PluginStatus.ACTIVE and hasattr(
            plugin, "on_event"
        ):
            task = asyncio.create_task(deliver(plugin))
            _background_tasks.add(task)
            task.add_done_callback(_background_tasks.discard)
