"""Runtime scanner configuration and database persistence."""

from __future__ import annotations

import json

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.models import Setting
from app.services.runtime_settings import apply_runtime_settings

SCAN_INTERVAL_KEY = "scanner.scan_interval_hours"


async def save_scan_interval_override(session: AsyncSession, hours: float) -> None:
    """Upsert scan interval override in hours; value is JSON-encoded."""
    row = await session.get(Setting, SCAN_INTERVAL_KEY)
    if row is None:
        session.add(Setting(key=SCAN_INTERVAL_KEY, value=json.dumps(hours)))
    else:
        row.value = json.dumps(hours)


async def apply_scanner_settings(settings: Settings, session: AsyncSession) -> None:
    """Copy stored runtime overrides (including scanner settings) onto ``settings``."""
    await apply_runtime_settings(settings, session)
