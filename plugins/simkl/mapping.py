"""Pure mapping from Hearth media items to Simkl history payloads."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.db.models import MediaItem

SUPPORTED_ID_KEYS = (
    "simkl",
    "imdb",
    "tmdb",
    "tvdb",
    "mal",
    "anidb",
    "anilist",
    "kitsu",
)


def simkl_ids(provider_ids: dict[str, Any] | None) -> dict[str, Any]:
    """Copy only identifier keys Simkl accepts, with Simkl's expected types."""
    ids: dict[str, Any] = {}
    for key in SUPPORTED_ID_KEYS:
        value = (provider_ids or {}).get(key)
        if value in (None, ""):
            continue
        if key == "simkl":
            try:
                ids[key] = int(value)
            except (TypeError, ValueError):
                continue
        else:
            ids[key] = str(value)
    return ids


def _stamp(watched_at: datetime) -> str:
    return watched_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_history_payload(
    item: MediaItem,
    series_item: MediaItem | None,
    watched_at: datetime,
) -> dict[str, Any] | None:
    """Build a ``/sync/history`` body, or None when the item cannot be matched.

    ``series_item`` is the parent series for episode and season items. Simkl
    identifies an episode through the show plus its season/number coordinates.
    """
    media_type = item.type
    stamp = _stamp(watched_at)

    if media_type == "movie":
        ids = simkl_ids(item.provider_ids)
        if not ids:
            return None
        return {
            "movies": [
                {
                    "ids": ids,
                    "title": item.title,
                    "year": item.year,
                    "watched_at": stamp,
                }
            ]
        }

    if media_type not in ("series", "season", "episode"):
        return None

    show = series_item if series_item is not None else (item if media_type == "series" else None)
    if show is None:
        return None
    ids = simkl_ids(show.provider_ids)
    if not ids:
        return None

    show_object: dict[str, Any] = {"ids": ids, "title": show.title, "year": show.year}

    if media_type == "series":
        show_object["watched_at"] = stamp
        return {"shows": [show_object]}

    if media_type == "season":
        season_number = item.season.season_number if item.season is not None else None
        if season_number is None:
            return None
        show_object["seasons"] = [{"number": season_number, "watched_at": stamp}]
        return {"shows": [show_object]}

    episode = item.episode
    if episode is None or episode.episode_number is None:
        return None
    season_number = episode.season_number
    if season_number is None and episode.season is not None:
        season_number = episode.season.season_number
    if season_number is None:
        return None
    show_object["seasons"] = [
        {
            "number": season_number,
            "episodes": [{"number": episode.episode_number, "watched_at": stamp}],
        }
    ]
    return {"shows": [show_object]}
