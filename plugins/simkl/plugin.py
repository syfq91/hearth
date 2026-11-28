"""Simkl plugin: per-user device linking and watch-status synchronization."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.errors import ConflictError, ValidationError
from app.core.plugins.base import ApiAdapterPlugin, PluginContext, ScrobblerPlugin
from app.core.plugins.manifest import PluginManifest
from app.db.models import Episode, Job, MediaItem, Season, UserItemState
from app.services.scrobbling.dispatch import SCROBBLE_PLUGIN_JOB_TYPE
from plugins.simkl.client import (
    SimklAuthError,
    SimklClient,
    SimklError,
    SimklExpired,
    SimklPending,
)
from plugins.simkl.mapping import build_history_payload
from plugins.simkl.router import create_simkl_router
from plugins.simkl.store import (
    DeviceLink,
    delete_link,
    delete_token,
    load_link,
    load_token,
    save_link,
    save_token,
)

logger = logging.getLogger("hearth.plugins.simkl")

SYNCABLE_TYPES = ("movie", "series", "season", "episode")


class SimklConfig(BaseModel):
    """Administrator-owned Simkl application settings."""

    client_id: str = Field(default="", description="Simkl AUTH V2 client ID")
    client_secret: str = Field(default="", description="Simkl client secret for server apps")
    base_url: str = Field(default="https://api.simkl.com", description="Simkl API base URL")
    timeout_seconds: float = Field(default=10.0, ge=1.0, le=60.0)


class SimklPlugin(ScrobblerPlugin[SimklConfig], ApiAdapterPlugin[SimklConfig]):
    """Push Hearth watch-state changes to each linked user's Simkl account."""

    def __init__(self, context: PluginContext, manifest: PluginManifest) -> None:
        super().__init__(context, manifest)
        self.config = SimklConfig()
        self._client: SimklClient | None = None
        self._router: APIRouter | None = None
        self._user_locks: dict[str, asyncio.Lock] = {}

    def _user_lock(self, user_id: str) -> asyncio.Lock:
        """Serialize one user's token refresh across concurrent worker jobs."""
        lock = self._user_locks.get(user_id)
        if lock is None:
            lock = asyncio.Lock()
            self._user_locks[user_id] = lock
        return lock

    def apply_configuration(self, config_data: dict[str, Any]) -> None:
        self.config = SimklConfig(**config_data)
        if self._client is not None:
            self.context.logger.debug("Simkl configuration updated; client will be rebuilt")
            self._client = None

    def _get_client(self) -> SimklClient:
        if self._client is None:
            config = self.config or SimklConfig()
            self._client = SimklClient(
                client_id=config.client_id,
                client_secret=config.client_secret,
                base_url=config.base_url,
                timeout_seconds=config.timeout_seconds,
            )
        return self._client

    async def initialize(self) -> None:
        if self.config is None:
            self.apply_configuration({})
        self._get_client()

    async def dispose(self) -> None:
        if self._client is not None:
            await self._client.close()
            self._client = None

    def get_router(self) -> APIRouter:
        if self._router is None:
            self._router = create_simkl_router(self)
        return self._router

    async def is_linked(self, user_id: str) -> bool:
        """Return whether the user has a stored Simkl token."""
        return await load_token(self.context.sessionmaker, user_id) is not None

    async def start_link(self, user_id: str) -> DeviceLink:
        """Start a device link and persist its pending code."""
        link = await self._get_client().start_device_link()
        await save_link(self.context.sessionmaker, user_id, link)
        return link

    async def complete_link(self, user_id: str) -> bool:
        """Poll Simkl once and store the token when the user approves."""
        link = await load_link(self.context.sessionmaker, user_id)
        if link is None:
            raise ValidationError("No pending Simkl link", code="simkl_link_missing")
        if link.expired:
            await delete_link(self.context.sessionmaker, user_id)
            raise ConflictError("Simkl link expired; start again", code="simkl_link_expired")

        try:
            token = await self._get_client().exchange_device(link.device_code)
        except SimklExpired as exc:
            await delete_link(self.context.sessionmaker, user_id)
            raise ConflictError(
                "Simkl link expired; start again", code="simkl_link_expired"
            ) from exc
        except SimklPending:
            return False

        await save_token(self.context.sessionmaker, user_id, token)
        await delete_link(self.context.sessionmaker, user_id)
        return True

    async def unlink(self, user_id: str) -> None:
        """Forget all stored credentials for a user."""
        token = await load_token(self.context.sessionmaker, user_id)
        if token is not None:
            try:
                await self._get_client().revoke(token)
            except SimklError as exc:
                self.context.logger.warning("Simkl revoke failed: %s", exc)
        await delete_token(self.context.sessionmaker, user_id)
        await delete_link(self.context.sessionmaker, user_id)

    async def now_playing(self, user_id: str, item_id: str, position_seconds: float) -> None:
        """No-op: this plugin syncs watch status, not live playback position."""
        return None

    async def scrobble(
        self,
        user_id: str,
        item_id: str,
        completed_at: datetime,
        *,
        watched: bool = True,
    ) -> None:
        """Add or remove one watch event on Simkl."""
        # Simkl refresh tokens rotate on use. Serializing per user keeps two
        # concurrent jobs from saving competing refreshed credentials.
        async with self._user_lock(user_id):
            token = await load_token(self.context.sessionmaker, user_id)
            if token is None:
                return

            payload = await self._build_payload(item_id, completed_at)
            if payload is None:
                self.context.logger.debug(
                    "Skipping Simkl sync for unsupported or unmatched item",
                    extra={"item_id": item_id},
                )
                return

            try:
                await self._get_client().sync_history(
                    token,
                    payload,
                    remove=not watched,
                    on_token_refreshed=lambda refreshed: save_token(
                        self.context.sessionmaker, user_id, refreshed
                    ),
                )
            except SimklAuthError:
                # Retrying a revoked token cannot help; the user must relink.
                self.context.logger.warning(
                    "Simkl rejected stored credentials",
                    extra={"user_id": user_id},
                )
            except SimklError as exc:
                self.context.logger.warning(
                    "Simkl sync failed: %s",
                    exc,
                    extra={"user_id": user_id, "item_id": item_id},
                )
                # Let the job worker retry transient HTTP and network failures.
                raise

    async def _build_payload(self, item_id: str, completed_at: datetime) -> dict[str, Any] | None:
        async with self.context.sessionmaker() as session:
            item = await session.get(MediaItem, item_id)
            if item is None:
                return None
            series_item: MediaItem | None = None
            if item.type == "episode":
                episode = await session.get(Episode, item_id)
                if episode is not None:
                    series_item = await session.get(MediaItem, episode.series_id)
            elif item.type == "season":
                season = await session.get(Season, item_id)
                if season is not None:
                    series_item = await session.get(MediaItem, season.series_id)
            return build_history_payload(item, series_item, completed_at)

    async def queue_full_sync(self, user_id: str) -> int:
        """Queue one job for every watched movie/TV item belonging to a user."""
        async with self.context.sessionmaker() as session:
            rows = (
                await session.execute(
                    select(
                        UserItemState.item_id,
                        UserItemState.last_played_at,
                        UserItemState.updated_at,
                    )
                    .join(MediaItem, MediaItem.id == UserItemState.item_id)
                    .where(
                        UserItemState.user_id == user_id,
                        UserItemState.played.is_(True),
                        MediaItem.type.in_(SYNCABLE_TYPES),
                    )
                )
            ).all()
            jobs = [
                Job(
                    type=SCROBBLE_PLUGIN_JOB_TYPE,
                    payload={
                        "plugin_id": self.manifest.id,
                        "user_id": user_id,
                        "item_id": item_id,
                        "watched": True,
                        "watched_at": (played_at or updated_at or datetime.now(UTC)).isoformat(),
                    },
                    max_attempts=3,
                )
                for item_id, played_at, updated_at in rows
            ]
            session.add_all(jobs)
            await session.commit()
            return len(jobs)
