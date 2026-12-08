"""Runtime configuration overrides persisted in the ``settings`` table."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.models import Setting

logger = logging.getLogger("hearth.runtime_settings")


@dataclass(frozen=True)
class _SettingSpec:
    """Mapping between a ``settings`` table key and a ``Settings`` attribute."""

    key: str
    attr: str
    kind: Literal["bool", "int", "float", "choice"]
    min_value: float | None = None
    max_value: float | None = None
    min_exclusive: bool = False
    choices: tuple[str, ...] = ()


_SPECS: tuple[_SettingSpec, ...] = (
    # Scanner
    _SettingSpec(
        "scanner.scan_interval_hours",
        "scan_interval_hours",
        "float",
        min_value=0.0,
        max_value=720.0,
        min_exclusive=True,
    ),
    _SettingSpec("scanner.scan_scheduler_enabled", "scan_scheduler_enabled", "bool"),
    _SettingSpec("scanner.scan_watch_enabled", "scan_watch_enabled", "bool"),
    _SettingSpec(
        "scanner.scan_missing_grace_hours",
        "scan_missing_grace_hours",
        "float",
        min_value=0.0,
        max_value=720.0,
    ),
    _SettingSpec(
        "scanner.scan_mass_delete_threshold",
        "scan_mass_delete_threshold",
        "float",
        min_value=0.0,
        max_value=1.0,
    ),
    # Transcoding & Trickplay
    _SettingSpec("transcode.force_software", "transcode_force_software", "bool"),
    _SettingSpec("transcode.complex_subtitles", "transcode_complex_subtitles", "bool"),
    _SettingSpec(
        "transcode.max_hw_sessions",
        "transcode_max_hw_sessions",
        "int",
        min_value=1,
        max_value=32,
    ),
    _SettingSpec(
        "transcode.max_sw_sessions",
        "transcode_max_sw_sessions",
        "int",
        min_value=1,
        max_value=32,
    ),
    _SettingSpec(
        "transcode.idle_timeout_seconds",
        "transcode_idle_timeout_seconds",
        "float",
        min_value=10.0,
        max_value=600.0,
    ),
    _SettingSpec(
        "transcode.audio_bitrate_kbps",
        "transcode_audio_bitrate_kbps",
        "int",
        min_value=64,
        max_value=512,
    ),
    _SettingSpec("trickplay.enabled", "trickplay_enabled", "bool"),
    _SettingSpec(
        "trickplay.interval_seconds",
        "trickplay_interval_seconds",
        "int",
        min_value=1,
        max_value=120,
    ),
    _SettingSpec(
        "trickplay.max_frames",
        "trickplay_max_frames",
        "int",
        min_value=1,
        max_value=1000,
    ),
    _SettingSpec(
        "trickplay.disk_budget_mb",
        "trickplay_disk_budget_mb",
        "int",
        min_value=16,
        max_value=8192,
    ),
    # General & Metadata
    _SettingSpec(
        "general.watched_threshold",
        "watched_threshold",
        "float",
        min_value=0.5,
        max_value=1.0,
    ),
    _SettingSpec(
        "general.metadata_match_threshold",
        "metadata_match_threshold",
        "float",
        min_value=0.1,
        max_value=1.0,
    ),
    _SettingSpec("general.listenbrainz_enabled", "listenbrainz_enabled", "bool"),
    _SettingSpec(
        "general.music_genre_source",
        "music_genre_source",
        "choice",
        choices=("provider", "file", "prefer_file"),
    ),
)

_SPEC_BY_KEY = {spec.key: spec for spec in _SPECS}
_SPEC_BY_ATTR = {spec.attr: spec for spec in _SPECS}


def _coerce_value(spec: _SettingSpec, raw: Any) -> bool | int | float | str | None:
    """Validate and coerce a decoded JSON value for ``spec``."""
    if spec.kind == "bool":
        return raw if isinstance(raw, bool) else None

    if spec.kind == "choice":
        return raw if isinstance(raw, str) and raw in spec.choices else None

    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None

    value = int(raw) if spec.kind == "int" else float(raw)
    if spec.kind == "int" and isinstance(raw, float) and not raw.is_integer():
        return None
    if spec.min_value is not None:
        if spec.min_exclusive and value <= spec.min_value:
            return None
        if not spec.min_exclusive and value < spec.min_value:
            return None
    if spec.max_value is not None and value > spec.max_value:
        return None
    return value


async def apply_runtime_settings(settings: Settings, session: AsyncSession) -> None:
    """Apply all persisted runtime overrides from ``settings`` table onto ``settings``."""
    keys = list(_SPEC_BY_KEY.keys())
    rows = (await session.execute(select(Setting).where(Setting.key.in_(keys)))).scalars().all()
    for row in rows:
        spec = _SPEC_BY_KEY.get(row.key)
        if spec is None:
            continue
        try:
            decoded = json.loads(row.value)
        except (TypeError, ValueError):
            logger.warning("invalid runtime setting JSON", extra={"key": row.key})
            continue
        coerced = _coerce_value(spec, decoded)
        if coerced is None:
            logger.warning("out-of-range runtime setting ignored", extra={"key": row.key})
            continue
        setattr(settings, spec.attr, coerced)


async def save_runtime_settings(
    settings: Settings,
    session: AsyncSession,
    updates: dict[str, Any],
) -> None:
    """Persist ``updates`` (keyed by ``Settings`` attribute name) and apply to ``settings``."""
    for attr, raw_value in updates.items():
        if raw_value is None:
            continue
        spec = _SPEC_BY_ATTR.get(attr)
        if spec is None:
            raise KeyError(f"Unknown runtime setting attribute: {attr}")
        coerced = _coerce_value(spec, raw_value)
        if coerced is None:
            raise ValueError(f"Invalid value for runtime setting {attr}: {raw_value!r}")

        setattr(settings, attr, coerced)
        encoded = json.dumps(coerced)
        row = await session.get(Setting, spec.key)
        if row is None:
            session.add(Setting(key=spec.key, value=encoded))
        else:
            row.value = encoded
