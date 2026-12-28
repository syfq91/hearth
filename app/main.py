"""FastAPI application factory and ASGI entrypoint."""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import cast

from fastapi import Depends, FastAPI, Response
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import HTTPConnection
from starlette.staticfiles import StaticFiles
from starlette.types import ExceptionHandler

from app import __version__
from app.api.v1 import router as api_v1_router
from app.core.config import Settings, get_settings
from app.core.errors import (
    AppError,
    NotFoundError,
    app_error_handler,
    http_exception_handler,
    unhandled_exception_handler,
    validation_error_handler,
)
from app.core.logging import setup_logging
from app.core.middleware import (
    RequestIDMiddleware,
    RequestSizeLimitMiddleware,
    SecurityHeadersMiddleware,
)
from app.core.ratelimit import SlidingWindowLimiter
from app.core.spa import SpaStaticFiles, find_web_dist
from app.db.migrate import run_migrations_async
from app.db.session import build_engine, build_sessionmaker
from app.services.scanner.settings import apply_scanner_settings
from app.services.transcode.capabilities import probe_transcode_capabilities
from app.services.transcode.session import get_session_manager

logger = logging.getLogger("hearth.main")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build a configured FastAPI application.

    Passing explicit settings keeps the factory testable; production uses the
    cached environment-backed singleton.
    """
    resolved = settings or get_settings()
    setup_logging(resolved.log_level)
    engine = build_engine(resolved)
    sessionmaker = build_sessionmaker(engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Migrations run behind a file lock so concurrent API/worker starts do
        # not race. They are executed in a worker thread because Alembic's env
        # owns its own event loop.
        await run_migrations_async(resolved)
        async with sessionmaker() as session:
            await apply_scanner_settings(resolved, session)
        get_session_manager(resolved).startup_sweep()
        try:
            await probe_transcode_capabilities(resolved)
        except Exception:
            logger.exception("Failed to probe transcode capabilities at startup")

        from app.core.plugins.base import ApiAdapterPlugin
        from app.core.plugins.manager import PluginManager

        plugin_manager = PluginManager(resolved, sessionmaker)
        app.state.plugin_manager = plugin_manager
        try:
            await plugin_manager.discover_and_load()
        except Exception:
            logger.exception("Failed to discover and load plugins at startup")

        for plugin in plugin_manager.list_plugins():
            if isinstance(plugin, ApiAdapterPlugin):
                try:
                    app.include_router(
                        plugin.get_router(),
                        dependencies=[Depends(_make_plugin_active_guard(plugin.manifest.id))],
                    )
                except Exception as exc:  # noqa: BLE001 - plugin router mounting is isolated per plugin
                    logger.warning(
                        "Failed to mount router for plugin",
                        extra={"plugin_id": plugin.manifest.id, "error": str(exc)},
                    )

        # Mounted at startup, after every application route exists, so the SPA
        # fallback can never shadow an API route (see app/core/spa.py).
        _mount_web_ui(app)

        worker_tasks: list[asyncio.Task[None]] = []
        worker_stop: asyncio.Event | None = None
        if resolved.embed_worker:
            from app.services.jobs.worker import JobWorker
            from app.services.scanner.scheduler import ScanScheduler
            from app.services.scanner.watcher import LibraryWatcher

            worker_stop = asyncio.Event()
            worker = JobWorker(resolved, sessionmaker, plugin_manager=plugin_manager)
            worker_tasks.append(asyncio.create_task(worker.run(worker_stop), name="job-worker"))
            if resolved.scan_scheduler_enabled:
                worker_tasks.append(
                    asyncio.create_task(
                        ScanScheduler(resolved, sessionmaker).run(worker_stop),
                        name="scan-scheduler",
                    )
                )
            if resolved.scan_watch_enabled:
                worker_tasks.append(
                    asyncio.create_task(
                        LibraryWatcher(resolved, sessionmaker).run(worker_stop),
                        name="library-watcher",
                    )
                )
            logger.info(
                "embedded worker started",
                extra={
                    "scheduler": resolved.scan_scheduler_enabled,
                    "watcher": resolved.scan_watch_enabled,
                },
            )

        logger.info(
            "hearth starting",
            extra={"env": resolved.env, "version": __version__},
        )
        yield
        logger.info("hearth stopping")
        if worker_stop is not None:
            worker_stop.set()
            for task in worker_tasks:
                task.cancel()
            await asyncio.gather(*worker_tasks, return_exceptions=True)
            logger.info("embedded worker stopped")

        pipeline = getattr(app.state, "image_pipeline", None)
        if pipeline is not None:
            await pipeline.close()
        matcher = getattr(app.state, "metadata_matcher", None)
        if matcher is not None:
            await matcher.close()
        await plugin_manager.dispose_all()
        await get_session_manager(resolved).stop_all()
        await engine.dispose()

    application = FastAPI(
        title="Hearth",
        description="Self-hosted personal media server",
        version=__version__,
        lifespan=lifespan,
    )
    application.state.settings = resolved
    application.state.engine = engine
    application.state.sessionmaker = sessionmaker
    application.state.login_limiter = SlidingWindowLimiter(
        limit=resolved.login_rate_limit_attempts,
        window_seconds=resolved.login_rate_limit_window_seconds,
    )
    from app.services.images.pipeline import ImagePipeline

    image_pipeline = ImagePipeline(resolved, sessionmaker)
    application.state.image_pipeline = image_pipeline

    if resolved.cors_origins:
        from fastapi.middleware.cors import CORSMiddleware

        application.add_middleware(
            CORSMiddleware,
            allow_origins=resolved.cors_origins,
            allow_credentials="*" not in resolved.cors_origins,
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=[
                "ETag",
                "Content-Length",
                "Accept-Ranges",
                "Content-Range",
                "X-Request-ID",
            ],
        )

    application.add_middleware(
        RequestSizeLimitMiddleware,
        max_bytes=resolved.max_request_body_bytes,
    )
    application.add_middleware(RequestIDMiddleware)
    application.add_middleware(SecurityHeadersMiddleware)

    application.add_exception_handler(AppError, cast(ExceptionHandler, app_error_handler))
    application.add_exception_handler(
        RequestValidationError, cast(ExceptionHandler, validation_error_handler)
    )
    application.add_exception_handler(
        StarletteHTTPException, cast(ExceptionHandler, http_exception_handler)
    )
    application.add_exception_handler(
        Exception, cast(ExceptionHandler, unhandled_exception_handler)
    )

    application.include_router(api_v1_router)

    @application.get("/metrics", response_class=Response, include_in_schema=False)
    async def metrics_endpoint() -> Response:
        if not resolved.metrics_enabled:
            raise NotFoundError("Metrics endpoint is disabled", code="metrics_disabled")
        from app.core.metrics import generate_prometheus_metrics

        content = generate_prometheus_metrics(resolved)
        return Response(
            content=content,
            media_type="text/plain; version=0.0.4; charset=utf-8",
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
        )

    testplayer = _testplayer_directory()
    if testplayer is not None:
        application.mount(
            "/testplayer",
            StaticFiles(directory=testplayer, html=True),
            name="testplayer",
        )
    return application


def _make_plugin_active_guard(plugin_id: str) -> Callable[[HTTPConnection], None]:
    """Return a dependency that hides an adapter plugin's routes unless active.

    Annotated as ``HTTPConnection`` (the shared base of ``Request`` and
    ``WebSocket``) so FastAPI injects it on websocket routes too; a
    ``Request``-annotated dependency is silently skipped there.
    """
    from app.core.plugins.base import PluginStatus

    def _guard(request: HTTPConnection) -> None:
        manager = getattr(request.app.state, "plugin_manager", None)
        current = manager.get_plugin(plugin_id) if manager is not None else None
        if current is None or current.status != PluginStatus.ACTIVE:
            raise NotFoundError("Not found", code="not_found")

    return _guard


def _mount_web_ui(application: FastAPI) -> None:
    """Serve the built SPA at `/` when `web/dist` exists.

    Called from the lifespan so the catch-all mount is appended after every
    API route; a route registered afterwards still wins over the SPA shell.
    """
    web_dist = find_web_dist()
    if web_dist is not None:
        application.mount(
            "/",
            SpaStaticFiles(directory=web_dist, html=True),
            name="web",
        )


def _testplayer_directory() -> Path | None:
    """Return the developer test player when running from a source checkout."""
    candidates = (
        Path.cwd() / "tools" / "testplayer",
        Path(__file__).resolve().parents[1] / "tools" / "testplayer",
    )
    for candidate in candidates:
        if (candidate / "index.html").is_file():
            return candidate
    return None


app = create_app()
