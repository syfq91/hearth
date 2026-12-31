"""Home shelves: continue watching, continue reading, recently added and favorites."""

import asyncio
import base64
import binascii
import json
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from app.api.v1.books import BookListItem, _to_book_list_item
from app.api.v1.items import (
    ItemSummary,
    _primary_image,
    card_load_options,
    item_summary,
    watch_state_response,
    watch_states,
)
from app.api.v1.libraries import LibrarySummary, list_libraries
from app.api.v1.music import AlbumSummary, recently_added_albums
from app.api.v1.shows import NextUpShelf, list_next_up
from app.core.deps import (
    RequireUser,
    SessionmakerDep,
    require_library_access,
    restrict_to_accessible_libraries,
)
from app.core.errors import ValidationError
from app.db.models import (
    Book,
    BookProgress,
    Episode,
    Library,
    MediaItem,
    UserItemState,
)
from app.db.session import SessionDep
from app.services.media.availability import is_visible

router = APIRouter(tags=["home"])

DEFAULT_LIMIT = 20
MAX_LIMIT = 100


async def _run_with_session[T](
    sessionmaker: async_sessionmaker[AsyncSession],
    operation: Callable[[AsyncSession], Awaitable[T]],
) -> T:
    """Run one shelf query on its own short-lived session."""
    async with sessionmaker() as shelf_session:
        return await operation(shelf_session)


class HomeShelf(BaseModel):
    """A short, ordered list of items for a home row."""

    items: list[ItemSummary]
    has_more: bool = False


class FavoritesShelf(HomeShelf):
    """Paginated favorites list with optional library filtering."""

    next_cursor: str | None = None
    total: int = 0


class BookShelf(BaseModel):
    """A short, ordered list of books for a home row."""

    items: list[BookListItem]
    has_more: bool = False


class LibraryShelf(BaseModel):
    """A shelf of recently added items for a specific library."""

    library: LibrarySummary
    shelf: HomeShelf


class HomeOverview(BaseModel):
    """Composite response containing all home shelves."""

    continue_watching: HomeShelf
    continue_reading: BookShelf
    next_up: NextUpShelf
    recent_libraries: list[LibraryShelf]
    recent_albums: list[AlbumSummary]


@router.get("/home", response_model=HomeOverview)
async def home_overview(
    user: RequireUser,
    session: SessionDep,
    sessionmaker: SessionmakerDep,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
) -> HomeOverview:
    """Return all home shelves in a single composite response."""
    # Each shelf gets its own session: a single AsyncSession is not safe for
    # concurrent use, and shelves were previously awaited one after another.
    cw, cr, nu, ra, libs = await asyncio.gather(
        _run_with_session(
            sessionmaker, lambda s: continue_watching(user=user, session=s, limit=limit)
        ),
        _run_with_session(
            sessionmaker, lambda s: continue_reading(user=user, session=s, limit=limit)
        ),
        _run_with_session(sessionmaker, lambda s: list_next_up(user=user, session=s, limit=limit)),
        _run_with_session(
            sessionmaker, lambda s: recently_added_albums(user=user, session=s, limit=limit)
        ),
        list_libraries(user=user, session=session),
    )

    async def library_shelf(lib: LibrarySummary) -> LibraryShelf | None:
        if lib.type == "music":
            return None
        shelf = await _run_with_session(
            sessionmaker,
            lambda s: recently_added(user=user, session=s, library_id=lib.id, limit=limit),
        )
        return LibraryShelf(library=lib, shelf=shelf) if shelf.items else None

    built_shelves = await asyncio.gather(*(library_shelf(lib) for lib in libs))
    recent_libs = [shelf for shelf in built_shelves if shelf is not None]

    cw_ids = {item.id for item in cw.items}
    nu = NextUpShelf(items=[item for item in nu.items if item.id not in cw_ids])

    return HomeOverview(
        continue_watching=cw,
        continue_reading=cr,
        next_up=nu,
        recent_libraries=recent_libs,
        recent_albums=ra,
    )


@router.get("/home/continue-watching")
async def continue_watching(
    user: RequireUser,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
) -> HomeShelf:
    """Return the current user's unfinished items, most recently played first."""
    query = (
        select(MediaItem, UserItemState)
        .join(UserItemState, UserItemState.item_id == MediaItem.id)
        .where(
            UserItemState.user_id == user.id,
            UserItemState.played.is_(False),
            UserItemState.position_ms > 0,
            UserItemState.last_played_at.is_not(None),
            MediaItem.type.in_(("movie", "episode")),
            is_visible(),
        )
        .order_by(UserItemState.last_played_at.desc(), MediaItem.id.desc())
        .options(*card_load_options())
    )
    query = restrict_to_accessible_libraries(query, user)
    rows = (await session.execute(query.limit(limit + 1))).all()
    return HomeShelf(
        items=[item_summary(item, state) for item, state in rows[:limit]],
        has_more=len(rows) > limit,
    )


@router.get("/home/continue-reading")
async def continue_reading(
    user: RequireUser,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
) -> BookShelf:
    """Return the current user's unfinished books, most recently read first."""
    query = (
        select(MediaItem, BookProgress)
        .join(BookProgress, BookProgress.book_id == MediaItem.id)
        .where(
            BookProgress.user_id == user.id,
            BookProgress.percentage > 0,
            BookProgress.completed.is_(False),
            MediaItem.type == "book",
            is_visible(),
        )
        .order_by(BookProgress.updated_at.desc(), MediaItem.id.desc())
        .options(
            selectinload(MediaItem.book).selectinload(Book.author),
            selectinload(MediaItem.book).selectinload(Book.series),
            selectinload(MediaItem.files),
            selectinload(MediaItem.images),
        )
    )
    query = restrict_to_accessible_libraries(query, user)
    rows = (await session.execute(query.limit(limit + 1))).all()
    states = await watch_states(session, user.id, [item.id for item, _ in rows[:limit]])
    return BookShelf(
        items=[
            _to_book_list_item(item, progress, states.get(item.id))
            for item, progress in rows[:limit]
        ],
        has_more=len(rows) > limit,
    )


@router.get("/home/recently-added")
async def recently_added(
    user: RequireUser,
    session: SessionDep,
    library_id: Annotated[str | None, Query(max_length=36)] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
) -> HomeShelf:
    """Return recently added items across accessible libraries or one library."""
    if library_id is not None:
        await require_library_access(library_id, user, session)

    id_query = (
        select(MediaItem.id, MediaItem.type, Episode.series_id)
        .outerjoin(Episode, Episode.item_id == MediaItem.id)
        .where(MediaItem.type != "season", is_visible())
        .order_by(MediaItem.added_at.desc(), MediaItem.id.desc())
    )
    if library_id is not None:
        id_query = id_query.where(MediaItem.library_id == library_id)
    else:
        id_query = restrict_to_accessible_libraries(id_query, user)

    fetch_limit = min(limit * 5, 200)
    raw_rows = (await session.execute(id_query.limit(fetch_limit + 1))).all()

    grouped_cards: list[tuple[str, int | None]] = []
    seen_series: dict[str, int] = {}

    for item_id, item_type, series_id in raw_rows:
        if item_type == "episode":
            sid = series_id
            if not sid:
                grouped_cards.append((item_id, 1))
            elif sid in seen_series:
                idx = seen_series[sid]
                card_id, count = grouped_cards[idx]
                if count is None:
                    # The series card was seen before its first new episode. Keep
                    # the episode so the client shows "SxxEyy" instead of the year.
                    grouped_cards[idx] = (item_id, 1)
                else:
                    grouped_cards[idx] = (card_id, count + 1)
            else:
                seen_series[sid] = len(grouped_cards)
                grouped_cards.append((item_id, 1))
        elif item_type == "series":
            if item_id not in seen_series:
                seen_series[item_id] = len(grouped_cards)
                grouped_cards.append((item_id, None))
        else:
            grouped_cards.append((item_id, None))

    page_card_ids = grouped_cards[:limit]
    if not page_card_ids:
        return HomeShelf(items=[], has_more=False)

    selected_ids = [item_id for item_id, _ in page_card_ids]
    items_query = (
        select(MediaItem).where(MediaItem.id.in_(selected_ids)).options(*card_load_options())
    )
    loaded_map = {item.id: item for item in (await session.scalars(items_query)).all()}
    page_cards = [
        (loaded_map[item_id], count) for item_id, count in page_card_ids if item_id in loaded_map
    ]

    states = await watch_states(session, user.id, [item.id for item, _ in page_cards])

    book_ids = [item.id for item, _ in page_cards if item.type == "book"]
    if book_ids:
        book_progs = await session.scalars(
            select(BookProgress).where(
                BookProgress.user_id == user.id,
                BookProgress.book_id.in_(book_ids),
            )
        )
        for bp in book_progs:
            if bp.completed:
                if bp.book_id in states:
                    states[bp.book_id].played = True
                else:
                    states[bp.book_id] = UserItemState(
                        user_id=user.id,
                        item_id=bp.book_id,
                        played=True,
                    )

    series_item_ids: list[str] = []
    for item, ep_count in page_cards:
        if ep_count is not None and ep_count > 1 and item.type == "episode":
            ep = getattr(item, "episode", None)
            if ep is not None:
                series = getattr(ep, "series", None)
                if series is not None and getattr(series, "item", None) is not None:
                    series_item_ids.append(series.item.id)
    series_states = await watch_states(session, user.id, series_item_ids) if series_item_ids else {}

    items: list[ItemSummary] = []
    for item, ep_count in page_cards:
        summary = item_summary(item, states.get(item.id), episode_count=ep_count)
        if ep_count is not None and ep_count > 1 and item.type == "episode":
            ep = getattr(item, "episode", None)
            if ep is not None:
                series = getattr(ep, "series", None)
                if series is not None:
                    series_item = getattr(series, "item", None)
                    if series_item is not None:
                        summary.id = series_item.id
                        summary.type = "series"
                        summary.title = series_item.title
                        summary.sort_title = series_item.sort_title
                        summary.year = series_item.year
                        summary.poster = _primary_image(series_item, "poster") or summary.poster
                        summary.genres = sorted(g.name for g in series_item.genres)
                        series_state = series_states.get(series_item.id)
                        summary.watch_state = (
                            watch_state_response(series_state)
                            if series_state
                            else summary.watch_state
                        )
        elif item.type == "episode" and summary.series_poster:
            summary.poster = summary.series_poster
        items.append(summary)

    return HomeShelf(
        items=items,
        has_more=len(grouped_cards) > limit or len(raw_rows) > fetch_limit,
    )


def _encode_favorites_cursor(updated_at: datetime, item_id: str) -> str:
    payload = {"u": updated_at.isoformat(), "id": item_id}
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _decode_favorites_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
        updated_at = datetime.fromisoformat(str(payload["u"]))
        item_id = payload["id"]
    except (ValueError, KeyError, TypeError, UnicodeDecodeError, binascii.Error):
        raise ValidationError("Invalid cursor", code="invalid_cursor") from None
    if not isinstance(item_id, str) or not item_id:
        raise ValidationError("Invalid cursor", code="invalid_cursor")
    return updated_at, item_id


@router.get("/home/favorites")
async def favorites(
    user: RequireUser,
    session: SessionDep,
    library_id: Annotated[str | None, Query(max_length=36)] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
) -> FavoritesShelf:
    """Return the current user's favorites, most recently changed first."""
    if library_id is not None:
        await require_library_access(library_id, user, session)

    base_filters = [
        UserItemState.user_id == user.id,
        UserItemState.favorite.is_(True),
        is_visible(),
    ]
    if library_id is not None:
        base_filters.append(MediaItem.library_id == library_id)

    count_query = (
        select(func.count(MediaItem.id))
        .join(UserItemState, UserItemState.item_id == MediaItem.id)
        .where(*base_filters)
    )
    if library_id is None:
        count_query = restrict_to_accessible_libraries(count_query, user)
    total = int((await session.scalar(count_query)) or 0)

    query = (
        select(MediaItem, UserItemState)
        .join(UserItemState, UserItemState.item_id == MediaItem.id)
        .where(*base_filters)
    )
    if library_id is None:
        query = restrict_to_accessible_libraries(query, user)

    if cursor is not None:
        cursor_updated, cursor_id = _decode_favorites_cursor(cursor)
        query = query.where(
            or_(
                UserItemState.updated_at < cursor_updated,
                and_(
                    UserItemState.updated_at == cursor_updated,
                    MediaItem.id < cursor_id,
                ),
            )
        )
    elif offset > 0:
        query = query.offset(offset)

    query = query.order_by(UserItemState.updated_at.desc(), MediaItem.id.desc()).options(
        *card_load_options()
    )
    rows = (await session.execute(query.limit(limit + 1))).all()
    page_rows = rows[:limit]
    has_more = len(rows) > limit

    lib_ids = {item.library_id for item, _ in page_rows if item.library_id}
    lib_names: dict[str, str] = {}
    if lib_ids:
        lib_rows = (
            await session.execute(select(Library.id, Library.name).where(Library.id.in_(lib_ids)))
        ).all()
        lib_names = {lid: lname for lid, lname in lib_rows}

    next_cursor: str | None = None
    if has_more and page_rows and offset == 0:
        last_item, last_state = page_rows[-1]
        next_cursor = _encode_favorites_cursor(last_state.updated_at, last_item.id)

    return FavoritesShelf(
        items=[
            item_summary(item, state, library_name=lib_names.get(item.library_id))
            for item, state in page_rows
        ],
        has_more=has_more,
        next_cursor=next_cursor,
        total=total,
    )


__all__ = ["BookShelf", "FavoritesShelf", "HomeOverview", "HomeShelf", "LibraryShelf", "router"]
