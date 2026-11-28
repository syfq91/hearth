"""Durable fan-out of watch-state changes to active scrobbler plugins.

Routes only insert job rows; the worker performs plugin network calls, so a
slow or unavailable service never holds a request or a SQLite transaction.
"""

from __future__ import annotations

import inspect
import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.plugins.base import PluginStatus, ScrobblerPlugin
from app.core.plugins.manager import PluginManager
from app.core.plugins.storage import load_plugin_state
from app.db.models import Job
from app.services.jobs.types import JobContext

logger = logging.getLogger("hearth.scrobbling.dispatch")

SCROBBLE_PLUGIN_JOB_TYPE = "scrobble.plugin"


async def enqueue_watch_events(
    session: AsyncSession,
    manager: PluginManager,
    *,
    user_id: str,
    item_ids: list[str],
    watched: bool,
    watched_at: datetime | None = None,
    source: str = "manual",
) -> None:
    """Queue one job per active scrobbler plugin for each changed item.

    ``source`` distinguishes an auto-watch at the end of playback from a
    manual toggle. Caller commits the session. No job is created when no
    scrobbler is active.
    """
    plugins = [
        plugin
        for plugin in manager.get_plugins_with_capability("scrobbler")
        if isinstance(plugin, ScrobblerPlugin)
    ]
    if not plugins:
        return

    stamp = (watched_at or datetime.now(UTC)).astimezone(UTC).isoformat()
    for plugin in plugins:
        for item_id in item_ids:
            session.add(
                Job(
                    type=SCROBBLE_PLUGIN_JOB_TYPE,
                    payload={
                        "plugin_id": plugin.manifest.id,
                        "user_id": user_id,
                        "item_id": item_id,
                        "watched": watched,
                        "watched_at": stamp,
                        "source": source,
                    },
                    max_attempts=3,
                )
            )


async def scrobble_plugin_job(context: JobContext) -> dict[str, Any]:
    """Deliver a queued watch event to one scrobbler plugin."""
    payload = context.payload
    plugin_id = payload.get("plugin_id")
    user_id = payload.get("user_id")
    item_id = payload.get("item_id")
    if not plugin_id or not user_id or not item_id:
        raise ValueError("Missing plugin_id, user_id or item_id in scrobble payload")

    plugin = context.plugin_manager.get_plugin(plugin_id)
    if plugin is None or not isinstance(plugin, ScrobblerPlugin):
        return {"status": "skipped", "reason": "plugin_unavailable", "plugin_id": plugin_id}

    # The worker loads plugins once at startup. Re-read persisted state so an
    # admin enabling or configuring the plugin through the API takes effect
    # without a worker restart.
    state = await load_plugin_state(context.sessionmaker, plugin_id)
    if not state.enabled:
        return {"status": "skipped", "reason": "plugin_disabled", "plugin_id": plugin_id}
    try:
        plugin.apply_configuration(state.config or {})
        if plugin.status != PluginStatus.ACTIVE:
            await plugin.initialize()
            plugin.status = PluginStatus.ACTIVE
    except Exception as exc:
        logger.warning(
            "Scrobbler plugin unavailable for job",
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

    watched_at_raw = payload.get("watched_at")
    completed_at = (
        datetime.fromisoformat(str(watched_at_raw)) if watched_at_raw else datetime.now(UTC)
    )
    watched = bool(payload.get("watched", True))
    source = str(payload.get("source") or "manual")
    kwargs: dict[str, Any] = {}
    parameters = inspect.signature(plugin.scrobble).parameters
    if "watched" in parameters:
        kwargs["watched"] = watched
    elif not watched:
        return {"status": "skipped", "reason": "unwatch_unsupported", "plugin_id": plugin_id}
    if "source" in parameters:
        kwargs["source"] = source
    await plugin.scrobble(user_id, item_id, completed_at, **kwargs)
    return {"status": "ok", "plugin_id": plugin_id, "item_id": item_id}
