"""Durable fan-out of server events to active notification plugins.

Callers enqueue ``notify.plugin`` job rows in SQLite; the worker performs
plugin ``on_event`` calls with retries and backoff so outbound webhooks or
push notifications never block request handlers or get lost on restart.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.plugins.base import NotificationPlugin, PluginStatus, ServerEvent
from app.core.plugins.manager import PluginManager
from app.core.plugins.manifest import PluginCapability
from app.core.plugins.storage import load_plugin_state
from app.db.base import utcnow
from app.db.models import Job
from app.services.jobs.types import JobContext

logger = logging.getLogger("hearth.notifications.dispatch")

NOTIFY_PLUGIN_JOB_TYPE = "notify.plugin"
NON_DURABLE_EVENT_TYPES = frozenset({"playback.progress"})


async def enqueue_notification_events(
    session: AsyncSession,
    manager: PluginManager | Any,
    *,
    event_type: str,
    data: dict[str, Any],
    timestamp: datetime | None = None,
) -> int:
    """Queue one ``notify.plugin`` job per active notification plugin.

    High-frequency live progress events in ``NON_DURABLE_EVENT_TYPES`` are
    skipped. Caller owns the transaction and commits ``session``.
    Returns the number of queued jobs.
    """
    if event_type in NON_DURABLE_EVENT_TYPES:
        return 0

    plugins = [
        plugin
        for plugin in manager.get_plugins_with_capability(PluginCapability.NOTIFICATION)
        if getattr(plugin, "status", PluginStatus.ACTIVE) == PluginStatus.ACTIVE
        and (isinstance(plugin, NotificationPlugin) or hasattr(plugin, "on_event"))
    ]
    if not plugins:
        return 0

    stamp = (timestamp or utcnow()).astimezone(UTC).isoformat()
    queued = 0
    for plugin in plugins:
        manifest = getattr(plugin, "manifest", None)
        plugin_id = getattr(manifest, "id", None)
        if not plugin_id:
            continue
        session.add(
            Job(
                type=NOTIFY_PLUGIN_JOB_TYPE,
                payload={
                    "plugin_id": plugin_id,
                    "event_type": event_type,
                    "data": dict(data),
                    "timestamp": stamp,
                },
                max_attempts=3,
            )
        )
        queued += 1
    return queued


async def enqueue_notification_events_with_sessionmaker(
    sessionmaker: async_sessionmaker[AsyncSession],
    manager: PluginManager | Any,
    *,
    event_type: str,
    data: dict[str, Any],
    timestamp: datetime | None = None,
) -> int:
    """Open a short transaction to queue ``notify.plugin`` jobs and commit."""
    if event_type in NON_DURABLE_EVENT_TYPES:
        return 0
    async with sessionmaker() as session:
        queued = await enqueue_notification_events(
            session,
            manager,
            event_type=event_type,
            data=data,
            timestamp=timestamp,
        )
        if queued:
            await session.commit()
        return queued


async def notify_plugin_job(context: JobContext) -> dict[str, Any]:
    """Deliver a queued server event to one notification plugin."""
    payload = context.payload
    plugin_id = payload.get("plugin_id")
    event_type = payload.get("event_type")
    if not plugin_id or not event_type:
        raise ValueError("Missing plugin_id or event_type in notification payload")

    plugin = context.plugin_manager.get_plugin(str(plugin_id))
    if plugin is None or not (
        isinstance(plugin, NotificationPlugin) or hasattr(plugin, "on_event")
    ):
        return {"status": "skipped", "reason": "plugin_unavailable", "plugin_id": plugin_id}

    # Re-read persisted state so admin config or enable/disable changes made
    # through the API take effect in a worker that started earlier.
    state = await load_plugin_state(context.sessionmaker, str(plugin_id))
    if not state.enabled:
        return {"status": "skipped", "reason": "plugin_disabled", "plugin_id": plugin_id}
    try:
        plugin.apply_configuration(state.config or {})
        if plugin.status != PluginStatus.ACTIVE:
            await plugin.initialize()
            plugin.status = PluginStatus.ACTIVE
    except Exception as exc:  # noqa: BLE001 - plugin isolation: failure is logged and the durable job retries
        logger.warning(
            "Notification plugin unavailable for job",
            extra={"plugin_id": plugin_id, "error": str(exc)},
        )
        return {"status": "skipped", "reason": "plugin_unavailable", "plugin_id": plugin_id}

    schema = plugin.manifest.config_schema
    required = schema.get("required", []) if isinstance(schema, dict) else []
    config = (
        plugin.config.model_dump()
        if plugin.config is not None and hasattr(plugin.config, "model_dump")
        else (state.config or {})
    )
    if any(not config.get(field) or str(config.get(field, "")).strip() == "" for field in required):
        return {"status": "skipped", "reason": "config_required", "plugin_id": plugin_id}

    raw_ts = payload.get("timestamp")
    event_ts = datetime.fromisoformat(str(raw_ts)) if raw_ts else utcnow()
    raw_data = payload.get("data")
    event_data = dict(raw_data) if isinstance(raw_data, dict) else {}

    await plugin.on_event(
        ServerEvent(
            event_type=str(event_type),
            payload=event_data,
            timestamp=event_ts,
        )
    )
    return {"status": "ok", "plugin_id": plugin_id, "event_type": event_type}
