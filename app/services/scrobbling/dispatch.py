"""Durable fan-out of watch-state changes to active scrobbler plugins.

Routes only insert job rows; the worker performs plugin network calls, so a
slow or unavailable service never holds a request or a SQLite transaction.
"""

from __future__ import annotations

import inspect
import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.plugins.base import PluginStatus, ScrobblerPlugin, TaskPlugin
from app.core.plugins.manager import PluginManager
from app.core.plugins.manifest import PluginCapability
from app.core.plugins.storage import load_plugin_state
from app.db.models import Job
from app.services.jobs.types import JobContext

logger = logging.getLogger("hearth.scrobbling.dispatch")

SCROBBLE_PLUGIN_JOB_TYPE = "scrobble.plugin"
PLUGIN_TASK_JOB_TYPE = "plugin.task"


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
        for plugin in manager.get_plugins_with_capability(PluginCapability.SCROBBLER)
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


async def enqueue_plugin_task(
    session: AsyncSession,
    *,
    plugin_id: str,
    task: str,
    user_id: str,
    options: dict[str, Any] | None = None,
    manager: PluginManager | None = None,
) -> Job | None:
    """Queue a named plugin task if an equivalent job is not already pending.

    This is the entry point external plugins use to queue durable work.
    Caller commits the session. Returns ``None`` when the task was already
    queued, so a periodic plugin can tick without creating duplicate work.
    ``manager`` is optional for callers such as a plugin scheduler that runs
    inside the worker and already knows the plugin is installed.
    """
    if manager is not None:
        plugin = manager.get_plugin(plugin_id)
        if plugin is None or not isinstance(plugin, TaskPlugin):
            return None

    payload = {
        "plugin_id": plugin_id,
        "task": task,
        "user_id": user_id,
        "options": options or {},
    }
    pending = await session.scalars(
        select(Job).where(Job.type == PLUGIN_TASK_JOB_TYPE, Job.status == "pending")
    )
    for job in pending:
        if (
            job.payload.get("plugin_id") == plugin_id
            and job.payload.get("task") == task
            and job.payload.get("user_id") == user_id
            and job.payload.get("options") == (options or {})
        ):
            return None

    job = Job(type=PLUGIN_TASK_JOB_TYPE, payload=payload, max_attempts=3)
    session.add(job)
    return job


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
    except Exception as exc:  # noqa: BLE001 - plugin isolation: failure is logged and reported as skipped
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


async def plugin_task_job(context: JobContext) -> dict[str, Any]:
    """Run a named task on a plugin in the worker process."""
    payload = context.payload
    plugin_id = payload.get("plugin_id")
    task = payload.get("task")
    user_id = payload.get("user_id")
    if not plugin_id or not task or not user_id:
        raise ValueError("Missing plugin_id, task or user_id in plugin task payload")

    plugin = context.plugin_manager.get_plugin(plugin_id)
    if plugin is None or not isinstance(plugin, TaskPlugin):
        return {"status": "skipped", "reason": "plugin_unavailable", "plugin_id": plugin_id}

    state = await load_plugin_state(context.sessionmaker, plugin_id)
    if not state.enabled:
        return {"status": "skipped", "reason": "plugin_disabled", "plugin_id": plugin_id}
    try:
        plugin.apply_configuration(state.config or {})
        if plugin.status != PluginStatus.ACTIVE:
            await plugin.initialize()
            plugin.status = PluginStatus.ACTIVE
    except Exception as exc:  # noqa: BLE001 - plugin isolation: failure is logged and reported as skipped
        logger.warning(
            "Plugin unavailable for task job",
            extra={"plugin_id": plugin_id, "error": str(exc)},
        )
        return {"status": "skipped", "reason": "plugin_unavailable", "plugin_id": plugin_id}

    await plugin.run_task(str(task), str(user_id), payload.get("options") or {})
    return {"status": "ok", "plugin_id": plugin_id, "task": task}
