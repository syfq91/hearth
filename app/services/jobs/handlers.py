"""Job handler registry and the built-in handlers."""

import asyncio
from typing import Any

from app.services.jobs.types import JobCancelled, JobContext, JobHandler, JobSpec
from app.services.notifications.dispatch import NOTIFY_PLUGIN_JOB_TYPE, notify_plugin_job
from app.services.scanner.jobs import (
    REFRESH_METADATA_JOB_TYPE,
    SCAN_JOB_TYPE,
    refresh_metadata_job,
    scan_library_job,
)
from app.services.scrobbling.dispatch import (
    PLUGIN_TASK_JOB_TYPE,
    SCROBBLE_PLUGIN_JOB_TYPE,
    plugin_task_job,
    scrobble_plugin_job,
)
from app.services.scrobbling.listenbrainz import (
    LISTENBRAINZ_SCROBBLE_JOB_TYPE,
    scrobble_listenbrainz_job,
)
from app.services.trickplay.jobs import TRICKPLAY_JOB_TYPE, trickplay_generate_job

__all__ = [
    "LISTENBRAINZ_SCROBBLE_JOB_TYPE",
    "NOTIFY_PLUGIN_JOB_TYPE",
    "PLUGIN_TASK_JOB_TYPE",
    "REFRESH_METADATA_JOB_TYPE",
    "REGISTRY",
    "SCAN_JOB_TYPE",
    "SCROBBLE_PLUGIN_JOB_TYPE",
    "TRICKPLAY_JOB_TYPE",
    "JobCancelled",
    "JobContext",
    "JobHandler",
    "JobSpec",
    "noop",
]


async def noop(context: JobContext) -> dict[str, Any]:
    """Deterministic test job that reports progress and honours cancellation."""
    steps = int(context.payload.get("steps", 4))
    steps = max(1, min(steps, 50))
    delay = float(context.payload.get("delay", 0.02))
    delay = max(0.0, min(delay, 1.0))

    for step in range(1, steps + 1):
        await asyncio.sleep(delay)
        if await context.is_cancelled():
            raise JobCancelled
        await context.report_progress(step / steps)
    return {"steps": steps}


REGISTRY: dict[str, JobSpec] = {
    "noop": JobSpec(handler=noop, concurrency=2),
    SCAN_JOB_TYPE: JobSpec(handler=scan_library_job, concurrency=1),
    REFRESH_METADATA_JOB_TYPE: JobSpec(handler=refresh_metadata_job, concurrency=1),
    LISTENBRAINZ_SCROBBLE_JOB_TYPE: JobSpec(handler=scrobble_listenbrainz_job, concurrency=2),
    SCROBBLE_PLUGIN_JOB_TYPE: JobSpec(handler=scrobble_plugin_job, concurrency=2),
    NOTIFY_PLUGIN_JOB_TYPE: JobSpec(handler=notify_plugin_job, concurrency=2),
    PLUGIN_TASK_JOB_TYPE: JobSpec(handler=plugin_task_job, concurrency=2),
    TRICKPLAY_JOB_TYPE: JobSpec(handler=trickplay_generate_job, concurrency=1),
}
