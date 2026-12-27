"""TV show domain logic: Next-Up calculation and hierarchy helpers."""

from datetime import datetime

from app.db.models import Episode, UserItemState


def select_next_up_episode(
    episodes: list[Episode],
    watch_states: dict[str, UserItemState],
    *,
    visible_item_ids: set[str] | None = None,
) -> Episode | None:
    """Select the next episode to watch for a series.

    Rules:
    - Filters to episodes with valid season and episode numbers.
    - Excludes specials (season 0) if any regular seasons (season > 0) exist.
    - Uses all watched episodes (including unavailable/missing ones when
      ``visible_item_ids`` is supplied) to anchor the last-watched position,
      while only returning episodes in ``visible_item_ids``.
    - If no episodes are watched, returns the first visible episode in order.
    - If episodes are watched, identifies the last-watched episode (by most recent
      ``last_played_at`` or ``updated_at``, breaking ties with season/episode number).
    - Looks for the first unwatched visible episode after that last-watched episode
      in series order (handling season boundaries and out-of-order watching).
    - If all episodes after the last-watched episode are watched (or unavailable),
      falls back to the earliest unwatched visible episode in the series.
    - Returns ``None`` if no eligible visible unwatched episode exists.
    """
    valid = [
        ep for ep in episodes if ep.season_number is not None and ep.episode_number is not None
    ]
    if not valid:
        return None

    regular = [ep for ep in valid if ep.season_number is not None and ep.season_number > 0]
    candidates = regular if regular else valid
    candidates.sort(key=lambda ep: (ep.season_number or 0, ep.episode_number or 0))

    def _is_visible(ep: Episode) -> bool:
        return visible_item_ids is None or ep.item_id in visible_item_ids

    played_items: list[tuple[Episode, UserItemState]] = []
    for ep in candidates:
        state = watch_states.get(ep.item_id)
        if state is not None and state.played:
            played_items.append((ep, state))

    if not played_items:
        for ep in candidates:
            if _is_visible(ep):
                return ep
        return None

    def _sort_key(item: tuple[Episode, UserItemState]) -> tuple[datetime, int, int]:
        ep, state = item
        t = state.last_played_at or state.updated_at
        return (t, ep.season_number or 0, ep.episode_number or 0)

    last_ep, _ = max(played_items, key=_sort_key)
    last_season = last_ep.season_number or 0
    last_episode_num = last_ep.episode_number or 0

    after_episodes = [
        ep
        for ep in candidates
        if (
            (ep.season_number or 0) > last_season
            or (
                (ep.season_number or 0) == last_season
                and (ep.episode_number or 0) > last_episode_num
            )
        )
    ]

    for ep in after_episodes:
        if not _is_visible(ep):
            continue
        st = watch_states.get(ep.item_id)
        if st is None or not st.played:
            return ep

    # Fallback for out-of-order watching where user watched ahead to the end
    for ep in candidates:
        if not _is_visible(ep):
            continue
        st = watch_states.get(ep.item_id)
        if st is None or not st.played:
            return ep

    return None
