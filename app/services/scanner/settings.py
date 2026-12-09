"""Runtime scanner configuration and database persistence."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.services.runtime_settings import apply_runtime_settings


async def apply_scanner_settings(settings: Settings, session: AsyncSession) -> None:
    """Copy stored runtime overrides (including scanner settings) onto ``settings``."""
    await apply_runtime_settings(settings, session)
