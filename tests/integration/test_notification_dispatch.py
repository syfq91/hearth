"""Integration tests for durable notification plugin dispatch and lifecycle events."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.plugins.base import NotificationPlugin, PluginContext, PluginStatus, ServerEvent
from app.core.plugins.manager import PluginManager
from app.core.plugins.manifest import PluginCapability, PluginManifest
from app.core.plugins.storage import save_plugin_state
from app.db.models import Job, Library, LibraryPath
from app.services.events import get_broadcaster, publish_event
from app.services.jobs.handlers import REGISTRY, JobSpec
from app.services.jobs.types import JobContext
from app.services.jobs.worker import JobWorker
from app.services.notifications.dispatch import NOTIFY_PLUGIN_JOB_TYPE
from app.services.scanner.jobs import SCAN_JOB_TYPE, scan_library_job


class _NotifierConfig(BaseModel):
    webhook_url: str = ""


class _FakeNotifierPlugin(NotificationPlugin[_NotifierConfig]):
    def __init__(
        self,
        context: PluginContext,
        *,
        fail_times: int = 0,
        require_webhook: bool = False,
    ) -> None:
        schema: dict[str, Any] = {
            "type": "object",
            "properties": {"webhook_url": {"type": "string", "secret": True}},
        }
        if require_webhook:
            schema["required"] = ["webhook_url"]
        manifest = PluginManifest(
            id="org.hearth.tests.notifier",
            name="Test Notifier",
            version="1.0.0",
            entrypoint="plugin:FakeNotifier",
            capabilities=[PluginCapability.NOTIFICATION],
            config_schema=schema,
        )
        super().__init__(context, manifest)
        self.config = _NotifierConfig()
        self.events: list[ServerEvent] = []
        self._remaining_failures = fail_times
        self.status = PluginStatus.ACTIVE

    async def initialize(self) -> None:
        return None

    async def dispose(self) -> None:
        return None

    def apply_configuration(self, config_data: dict[str, Any]) -> None:
        self.config = _NotifierConfig.model_validate(config_data)

    async def on_event(self, event: ServerEvent) -> None:
        if self._remaining_failures > 0:
            self._remaining_failures -= 1
            raise RuntimeError("transient webhook timeout")
        self.events.append(event)


def _make_manager(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    plugin: _FakeNotifierPlugin,
) -> PluginManager:
    manager = PluginManager(db_settings, db_sessionmaker)
    manager._plugins[plugin.manifest.id] = plugin  # noqa: SLF001
    return manager


def _make_plugin(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    *,
    fail_times: int = 0,
    require_webhook: bool = False,
) -> _FakeNotifierPlugin:
    import logging

    ctx = PluginContext(
        settings=db_settings,
        sessionmaker=db_sessionmaker,
        logger=logging.getLogger("test.notifier"),
        plugin_dir=Path(db_settings.data_dir),
        data_dir=Path(db_settings.data_dir),
    )
    return _FakeNotifierPlugin(
        ctx,
        fail_times=fail_times,
        require_webhook=require_webhook,
    )


@pytest.mark.asyncio
async def test_publish_event_enqueues_durable_job_and_skips_progress(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    plugin = _make_plugin(db_settings, db_sessionmaker)
    manager = _make_manager(db_settings, db_sessionmaker, plugin)
    await save_plugin_state(db_sessionmaker, plugin.manifest.id, enabled=True, config={})

    queue = await get_broadcaster().subscribe()
    try:
        async with db_sessionmaker() as session:
            await publish_event(
                "playback.progress",
                {"item_id": "item_1", "position_ms": 5000},
                manager,
                session=session,
            )
            await publish_event(
                "playback.active",
                {"item_id": "item_1", "title": "Arrival"},
                manager,
                session=session,
            )
            await session.commit()

        # Both reached SSE, only playback.active created a durable job.
        assert queue.get_nowait()["event"] == "playback.progress"
        assert queue.get_nowait()["event"] == "playback.active"
    finally:
        await get_broadcaster().unsubscribe(queue)

    async with db_sessionmaker() as session:
        jobs = list(
            await session.scalars(select(Job).where(Job.type == NOTIFY_PLUGIN_JOB_TYPE))
        )
    assert len(jobs) == 1
    assert jobs[0].payload["event_type"] == "playback.active"
    assert jobs[0].payload["plugin_id"] == plugin.manifest.id

    worker = JobWorker(db_settings, db_sessionmaker, plugin_manager=manager)
    await worker.drain()

    assert len(plugin.events) == 1
    assert plugin.events[0].event_type == "playback.active"
    assert plugin.events[0].payload == {"item_id": "item_1", "title": "Arrival"}


@pytest.mark.asyncio
async def test_notify_plugin_job_retries_on_failure_and_skips_disabled(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    db_settings.job_retry_base_seconds = 0.0
    db_settings.job_retry_max_seconds = 0.0

    plugin = _make_plugin(db_settings, db_sessionmaker, fail_times=1)
    manager = _make_manager(db_settings, db_sessionmaker, plugin)
    await save_plugin_state(db_sessionmaker, plugin.manifest.id, enabled=True, config={})

    async with db_sessionmaker() as session:
        await publish_event(
            "media.added",
            {"library_id": "lib_1", "added_items": 2},
            manager,
            session=session,
        )
        await session.commit()

    worker = JobWorker(db_settings, db_sessionmaker, plugin_manager=manager)
    await worker.drain()

    assert len(plugin.events) == 1
    assert plugin.events[0].event_type == "media.added"

    async with db_sessionmaker() as session:
        job = await session.scalar(select(Job).where(Job.type == NOTIFY_PLUGIN_JOB_TYPE))
    assert job is not None
    assert job.status == "succeeded"
    assert job.attempts == 2

    # Now disable the plugin in SQLite and verify the worker skips without calling on_event.
    await save_plugin_state(db_sessionmaker, plugin.manifest.id, enabled=False, config={})
    async with db_sessionmaker() as session:
        await publish_event("playback.stopped", {"item_id": "item_2"}, manager, session=session)
        await session.commit()

    await worker.drain()
    assert len(plugin.events) == 1


@pytest.mark.asyncio
async def test_notify_plugin_job_skips_when_required_config_missing(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    plugin = _make_plugin(db_settings, db_sessionmaker, require_webhook=True)
    manager = _make_manager(db_settings, db_sessionmaker, plugin)
    await save_plugin_state(db_sessionmaker, plugin.manifest.id, enabled=True, config={})

    async with db_sessionmaker() as session:
        await publish_event("media.added", {"library_id": "lib_1"}, manager, session=session)
        await session.commit()

    worker = JobWorker(db_settings, db_sessionmaker, plugin_manager=manager)
    await worker.drain()

    assert plugin.events == []
    async with db_sessionmaker() as session:
        job = await session.scalar(select(Job).where(Job.type == NOTIFY_PLUGIN_JOB_TYPE))
    assert job is not None
    assert job.status == "succeeded"
    assert job.result == {
        "status": "skipped",
        "reason": "config_required",
        "plugin_id": plugin.manifest.id,
    }


@pytest.mark.asyncio
async def test_scan_completion_and_permanent_job_failure_emit_notifications(
    db_settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    plugin = _make_plugin(db_settings, db_sessionmaker)
    manager = _make_manager(db_settings, db_sessionmaker, plugin)
    await save_plugin_state(db_sessionmaker, plugin.manifest.id, enabled=True, config={})

    # Seed a library with one dummy video file? Even simpler: fake scan_library_job via
    # a real Library row + empty dir for scan.completed, and test permanent failure via worker.
    media_dir = tmp_path / "movies"
    media_dir.mkdir()
    async with db_sessionmaker() as session:
        lib = Library(name="Movies", type="movie")
        lib.paths.append(LibraryPath(path=str(media_dir)))
        session.add(lib)
        await session.flush()
        lib_id = lib.id
        scan_job = Job(type=SCAN_JOB_TYPE, payload={"library_id": lib_id})
        session.add(scan_job)
        await session.commit()

    worker = JobWorker(db_settings, db_sessionmaker, plugin_manager=manager)
    await worker.drain()

    event_types = [ev.event_type for ev in plugin.events]
    assert "scan.completed" in event_types
    completed_ev = next(ev for ev in plugin.events if ev.event_type == "scan.completed")
    assert completed_ev.payload["library_id"] == lib_id
    assert completed_ev.payload["library_name"] == "Movies"

    # Test permanent failure on a job emits job.failed (and scan.failed for scan.library)
    async def _always_fail(_ctx: JobContext) -> dict[str, Any]:
        raise RuntimeError("disk offline")

    custom_registry = dict(REGISTRY)
    custom_registry[SCAN_JOB_TYPE] = JobSpec(handler=_always_fail, concurrency=1)

    async with db_sessionmaker() as session:
        bad_scan = Job(
            type=SCAN_JOB_TYPE,
            payload={"library_id": lib_id},
            max_attempts=1,
        )
        session.add(bad_scan)
        await session.commit()

    fail_worker = JobWorker(
        db_settings,
        db_sessionmaker,
        registry=custom_registry,
        plugin_manager=manager,
    )
    await fail_worker.drain()

    event_types = [ev.event_type for ev in plugin.events]
    assert "job.failed" in event_types
    assert "scan.failed" in event_types
    assert scan_library_job is not None
