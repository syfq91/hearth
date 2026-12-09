"""Integration tests for enqueue_plugin_task and the plugin.task worker handler.

``enqueue_plugin_task`` is the documented entry point external plugins use
to queue durable background work; its dedupe contract (one identical pending
job per plugin/task/user/options) is what lets a periodic plugin tick
without creating duplicate work.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.plugins.base import BasePlugin, PluginContext, TaskPlugin
from app.core.plugins.manifest import PluginManifest
from app.db.models import Job
from app.services.jobs.types import JobContext
from app.services.scrobbling.dispatch import (
    PLUGIN_TASK_JOB_TYPE,
    enqueue_plugin_task,
    plugin_task_job,
)


class _Config(BaseModel):
    pass


class _RecordingTaskPlugin(TaskPlugin[_Config]):
    def __init__(self, context: PluginContext, manifest: PluginManifest) -> None:
        super().__init__(context, manifest)
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    async def run_task(
        self, name: str, user_id: str, options: dict[str, Any] | None = None
    ) -> None:
        self.calls.append((name, user_id, options or {}))


class _PlainPlugin(BasePlugin[_Config]):
    pass


class _FakeManager:
    def __init__(self, plugins: dict[str, Any]) -> None:
        self._plugins = plugins

    def get_plugin(self, plugin_id: str) -> Any:
        return self._plugins.get(plugin_id)


def _manifest(plugin_id: str = "org.test.tasker") -> PluginManifest:
    return PluginManifest(
        id=plugin_id,
        name="Tasker",
        version="1.0.0",
        entrypoint="plugin:Recording",
        capabilities=["task"],
    )


def _context(
    settings: Settings,
    sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
    manifest: PluginManifest,
) -> tuple[PluginContext, PluginManifest]:
    return PluginContext(
        settings=settings,
        sessionmaker=sessionmaker,
        logger=logging.getLogger("test.plugin_task"),
        data_dir=tmp_path,
        plugin_dir=tmp_path,
    ), manifest


def _make_task_plugin(
    settings: Settings,
    sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> _RecordingTaskPlugin:
    context, manifest = _context(settings, sessionmaker, tmp_path, _manifest())
    return _RecordingTaskPlugin(context, manifest)


async def _pending_jobs(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> list[Job]:
    async with sessionmaker() as session:
        rows = await session.scalars(
            select(Job).where(Job.type == PLUGIN_TASK_JOB_TYPE, Job.status == "pending")
        )
        return list(rows)


async def test_enqueue_plugin_task_creates_and_dedupes_pending_job(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    plugin = _make_task_plugin(db_settings, db_sessionmaker, tmp_path)
    manager = _FakeManager({plugin.manifest.id: plugin})

    async with db_sessionmaker() as session:
        job = await enqueue_plugin_task(
            session,
            plugin_id=plugin.manifest.id,
            task="import",
            user_id="user-1",
            options={"full": True},
            manager=manager,
        )
        assert job is not None
        await session.commit()

    assert job.type == PLUGIN_TASK_JOB_TYPE
    assert job.payload == {
        "plugin_id": "org.test.tasker",
        "task": "import",
        "user_id": "user-1",
        "options": {"full": True},
    }
    assert len(await _pending_jobs(db_sessionmaker)) == 1

    # Identical pending work is refused; different options are not identical.
    async with db_sessionmaker() as session:
        duplicate = await enqueue_plugin_task(
            session,
            plugin_id=plugin.manifest.id,
            task="import",
            user_id="user-1",
            options={"full": True},
            manager=manager,
        )
        assert duplicate is None
        await session.commit()

        other = await enqueue_plugin_task(
            session,
            plugin_id=plugin.manifest.id,
            task="import",
            user_id="user-1",
            options={"full": False},
            manager=manager,
        )
        assert other is not None
        await session.commit()

    assert len(await _pending_jobs(db_sessionmaker)) == 2


async def test_enqueue_plugin_task_requeues_after_pending_job_completes(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    plugin = _make_task_plugin(db_settings, db_sessionmaker, tmp_path)

    async with db_sessionmaker() as session:
        first = await enqueue_plugin_task(
            session, plugin_id=plugin.manifest.id, task="check", user_id="user-1"
        )
        assert first is not None
        await session.commit()
        first_id = first.id

    async with db_sessionmaker() as session:
        row = await session.get(Job, first_id)
        assert row is not None
        row.status = "succeeded"
        await session.commit()

        second = await enqueue_plugin_task(
            session, plugin_id=plugin.manifest.id, task="check", user_id="user-1"
        )
        assert second is not None
        assert second.id != first_id
        await session.commit()


async def test_enqueue_plugin_task_manager_guard_rejects_unknown_or_non_task_plugin(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    context, manifest = _context(
        db_settings, db_sessionmaker, tmp_path, _manifest("org.test.plain")
    )
    plain = _PlainPlugin(context, manifest)
    manager = _FakeManager({plain.manifest.id: plain})

    async with db_sessionmaker() as session:
        assert (
            await enqueue_plugin_task(
                session, plugin_id="org.test.missing", task="x", user_id="u", manager=manager
            )
            is None
        )
        assert (
            await enqueue_plugin_task(
                session, plugin_id=plain.manifest.id, task="x", user_id="u", manager=manager
            )
            is None
        )
        await session.commit()

    assert await _pending_jobs(db_sessionmaker) == []


async def test_plugin_task_job_runs_task_on_plugin(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    plugin = _make_task_plugin(db_settings, db_sessionmaker, tmp_path)
    manager = _FakeManager({plugin.manifest.id: plugin})

    async def progress(_value: float) -> None:
        return None

    async def not_cancelled() -> bool:
        return False

    context = JobContext(
        job_id="job-1",
        payload={
            "plugin_id": plugin.manifest.id,
            "task": "import",
            "user_id": "user-1",
            "options": {"full": True},
        },
        report_progress=progress,
        is_cancelled=not_cancelled,
        settings=db_settings,
        sessionmaker=db_sessionmaker,
        plugin_manager=manager,  # type: ignore[arg-type]
    )

    result = await plugin_task_job(context)

    assert result == {"status": "ok", "plugin_id": "org.test.tasker", "task": "import"}
    assert plugin.calls == [("import", "user-1", {"full": True})]
