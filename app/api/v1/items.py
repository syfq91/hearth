"""Item browse and detail endpoints with cursor and offset pagination."""

import base64
import binascii
import hashlib
import json
import logging
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal, cast
from urllib.parse import quote

from fastapi import APIRouter, Query, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, BeforeValidator
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import and_, func, inspect, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import lazyload, selectinload
from sqlalchemy.sql.elements import ColumnElement

from app.core.deps import (
    LibraryAccessDep,
    PluginManagerDep,
    RequireUser,
    user_can_access_library,
)
from app.core.errors import NotFoundError, ValidationError
from app.core.plugins.base import ExternalUrlPlugin
from app.core.plugins.manifest import PluginCapability
from app.db.models import (
    Album,
    Artist,
    Book,
    Episode,
    Genre,
    ItemPerson,
    Library,
    MediaFile,
    MediaItem,
    Person,
    Series,
    Track,
    UserItemState,
)
from app.db.models import (
    Image as ImageModel,
)
from app.db.session import SessionDep
from app.services.media.availability import is_visible
from app.services.media.probe import ProbeResult, ProbeStream
from app.services.ratings import apply_rating_filter, is_rating_permitted
from app.services.subtitles import (
    discover_subtitles,
    encode_subtitle_id,
    normalize_language_code,
    subtitle_language,
)

router = APIRouter(tags=["items"])
logger = logging.getLogger("app.api.v1.items")


def _normalize_enum_query(value: object) -> object:
    return value.strip().lower() if isinstance(value, str) else value


SortKey = Annotated[
    Literal["title", "added", "year", "rating"],
    BeforeValidator(_normalize_enum_query),
]
SortOrder = Annotated[Literal["asc", "desc"], BeforeValidator(_normalize_enum_query)]

_DEFAULT_ORDER: dict[str, SortOrder] = {
    "title": "asc",
    "added": "desc",
    "year": "desc",
    "rating": "desc",
}
_NULL_YEAR = 9999
_NULL_RATING = 11.0


class ImageResponse(BaseModel):
    """A cached artwork original and the URL that serves variants of it."""

    id: str
    kind: str
    width: int
    height: int
    blurhash: str | None = None
    is_primary: bool = False
    url: str


class WatchStateResponse(BaseModel):
    """The current user's progress and flags for an item."""

    watched: bool = False
    position_ms: int = 0
    favorite: bool = False
    play_count: int = 0
    last_played_at: datetime | None = None


class PersonCreditResponse(BaseModel):
    """One cast or crew credit."""

    id: str | None = None
    name: str
    role: str
    character: str | None = None
    ordering: int = 0
    image: ImageResponse | None = None


class SubtitleResponse(BaseModel):
    """A playable external subtitle track."""

    id: str
    name: str
    format: str
    language: str | None = None
    language_code: str | None = None
    url: str


class ExternalUrlResponse(BaseModel):
    """One external link contributed by a plugin."""

    name: str
    url: str


class ExternalUrlsResponse(BaseModel):
    """External links for one catalog item."""

    urls: list[ExternalUrlResponse]


class MediaFileResponse(BaseModel):
    """A file version without exposing its host path."""

    id: str
    container: str | None = None
    duration_seconds: float | None = None
    bit_rate: int | None = None
    size_bytes: int
    version_label: str | None = None
    probe_error: str | None = None
    missing: bool = False
    subtitles: list[SubtitleResponse] = []
    streams: list[ProbeStream] = []


def _probe_streams(media_file: MediaFile) -> list[ProbeStream]:
    """Return the streams stored by the scanner, or none for an unprobed file."""
    stored = media_file.streams_json
    if not isinstance(stored, dict) or "container" not in stored:
        return []
    try:
        return ProbeResult.model_validate(stored).streams
    except PydanticValidationError:
        return []


class ItemSummary(BaseModel):
    """A catalog card."""

    id: str
    type: str = "movie"
    title: str
    sort_title: str
    library_id: str | None = None
    library_name: str | None = None
    year: int | None = None
    overview: str | None = None
    rating: float | None = None
    content_rating: str | None = None
    runtime_seconds: int | None = None
    added_at: datetime
    match_state: str
    genres: list[str] = []
    poster: ImageResponse | None = None
    backdrop: ImageResponse | None = None
    watch_state: WatchStateResponse
    series_id: str | None = None
    series_title: str | None = None
    series_poster: ImageResponse | None = None
    season_number: int | None = None
    episode_number: int | None = None
    episode_count: int | None = None
    volume: str | None = None
    # The album a track belongs to; track cards link and queue through it.
    album_id: str | None = None
    album_artist: str | None = None


class ItemDetail(ItemSummary):
    """Everything the detail page needs for one movie."""

    original_title: str | None = None
    tagline: str | None = None
    release_date: str | None = None
    edition: str | None = None
    part: int | None = None
    provider_ids: dict[str, str] = {}
    files: list[MediaFileResponse] = []
    people: list[PersonCreditResponse] = []
    images: list[ImageResponse] = []


class ItemPage(BaseModel):
    """One page of items with a total count and an opaque next-page cursor.

    Cursor clients use next_cursor; numbered pagination uses total together
    with the offset request parameter.
    """

    items: list[ItemSummary]
    next_cursor: str | None = None
    has_more: bool = False
    total: int = 0


class LibraryFolder(BaseModel):
    """A directory inside a book library and how many books it holds."""

    name: str
    path: str
    item_count: int
    poster: ImageResponse | None = None


class LibraryFolderPage(BaseModel):
    """The subfolders of one directory in a book library."""

    path: str
    parent: str | None = None
    folders: list[LibraryFolder] = []


@router.get("/libraries/{library_id}/items")
async def list_library_items(
    library: LibraryAccessDep,
    user: RequireUser,
    session: SessionDep,
    sort: Annotated[SortKey, Query()] = "title",
    order: Annotated[SortOrder | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
    offset: Annotated[
        int | None,
        Query(
            ge=0,
            description="Numbered pagination: skip this many items (used when no cursor is given)",
        ),
    ] = None,
    genre: Annotated[str | None, Query(max_length=64)] = None,
    year: Annotated[int | None, Query(ge=1800, le=2100)] = None,
    watched: Annotated[bool | None, Query()] = None,
    folder: Annotated[
        str | None,
        Query(
            max_length=1024,
            description=(
                "Book libraries only: a folder path from /folders. "
                "When omitted, all books in the library are returned."
            ),
        ),
    ] = None,
) -> ItemPage:
    """List a library's items, sorted and filtered.

    Supports two pagination modes: keyset pagination via cursor (the
    default, used by infinite scroll) and numbered pagination via offset
    (used when a client needs page numbers and a total count). Offset is
    ignored when a cursor is supplied.

    For book libraries, passing ``folder`` scopes the result to that single
    directory (pass ``folder=`` or ``folder=.`` for root-only books); omitting
    ``folder`` returns books across the entire library.
    """
    direction: SortOrder = order or _DEFAULT_ORDER[sort]
    key_expression = _sort_expression(sort, direction)

    if library.type == "tv":
        item_type = "series"
    elif library.type == "book":
        item_type = "book"
    elif library.type == "music":
        item_type = "album"
    else:
        item_type = "movie"

    filters: list[ColumnElement[bool]] = [
        MediaItem.library_id == library.id,
        MediaItem.type == item_type,
        is_visible(),
    ]
    if genre is not None:
        wanted = genre.strip().casefold()
        if wanted:
            filters.append(MediaItem.genres.any(func.lower(Genre.name) == wanted))
    if year is not None:
        filters.append(MediaItem.year == year)
    if watched is not None:
        played = MediaItem.user_states.any(
            and_(
                UserItemState.user_id == user.id,
                UserItemState.played.is_(True),
            )
        )
        filters.append(played if watched else ~played)
    if library.type == "book" and folder is not None:
        filters.append(_in_book_folder(library, _clean_folder(folder)))

    count_query = apply_rating_filter(
        select(func.count()).select_from(MediaItem).where(*filters), user
    )
    total = int((await session.scalar(count_query)) or 0)

    query = apply_rating_filter(select(MediaItem).where(*filters), user)
    if cursor is not None:
        cursor_key, cursor_id = _decode_cursor(cursor, sort=sort, direction=direction)
        if direction == "asc":
            query = query.where(
                or_(
                    key_expression > cursor_key,
                    and_(key_expression == cursor_key, MediaItem.id > cursor_id),
                )
            )
        else:
            query = query.where(
                or_(
                    key_expression < cursor_key,
                    and_(key_expression == cursor_key, MediaItem.id < cursor_id),
                )
            )
    elif offset is not None:
        query = query.offset(offset)

    if direction == "asc":
        query = query.order_by(key_expression.asc(), MediaItem.id.asc())
    else:
        query = query.order_by(key_expression.desc(), MediaItem.id.desc())
    query = query.options(*card_load_options())
    rows = list(await session.scalars(query.limit(limit + 1)))

    has_more = len(rows) > limit
    page_items = rows[:limit]
    states = await watch_states(session, user.id, [item.id for item in page_items])

    next_cursor = None
    if has_more and page_items and offset is None:
        last = page_items[-1]
        next_cursor = _encode_cursor(
            sort=sort,
            direction=direction,
            key=_item_key(last, sort, direction),
            item_id=last.id,
        )

    return ItemPage(
        items=[item_summary(item, states.get(item.id)) for item in page_items],
        next_cursor=next_cursor,
        has_more=has_more,
        total=total,
    )


@router.get("/libraries/{library_id}/folders")
async def list_library_folders(
    library: LibraryAccessDep,
    user: RequireUser,
    session: SessionDep,
    path: Annotated[str | None, Query(max_length=1024)] = None,
) -> LibraryFolderPage:
    """List the immediate subfolders of one directory in a book library.

    Folder paths are relative to the library root and are derived from the
    files on disk, so they mirror the directory tree the books came from.
    """
    if library.type != "book":
        raise ValidationError(
            "Folders are only available for book libraries", code="not_a_book_library"
        )

    current = _clean_folder(path)
    prefix = f"{current}/" if current else ""
    counts: dict[str, int] = {}
    candidate_items: dict[str, list[str]] = {}

    for item_id, item_folders in (await _book_folders(session, library, folder=current)).items():
        children: set[str] = set()
        for item_folder in item_folders:
            remainder = item_folder[len(prefix) :] if item_folder.startswith(prefix) else ""
            if remainder:
                children.add(remainder.split("/", 1)[0])
        for child in children:
            counts[child] = counts.get(child, 0) + 1
            candidates = candidate_items.setdefault(child, [])
            if len(candidates) < 10:
                candidates.append(item_id)

    all_candidate_ids = {item_id for ids in candidate_items.values() for item_id in ids}
    posters_by_item: dict[str, ImageResponse] = {}
    if all_candidate_ids:
        image_rows = await session.execute(
            select(ImageModel).where(
                ImageModel.item_id.in_(all_candidate_ids),
                ImageModel.kind == "poster",
            )
        )
        for img in image_rows.scalars().all():
            if img.item_id is None:
                continue
            if img.item_id not in posters_by_item or img.is_primary:
                posters_by_item[img.item_id] = _image_response(img)

    child_posters: dict[str, ImageResponse | None] = {}
    for child, item_ids in candidate_items.items():
        child_posters[child] = next(
            (posters_by_item[item_id] for item_id in item_ids if item_id in posters_by_item),
            None,
        )

    folders = [
        LibraryFolder(
            name=name,
            path=f"{prefix}{name}",
            item_count=count,
            poster=child_posters.get(name),
        )
        for name, count in sorted(counts.items(), key=lambda entry: entry[0].casefold())
    ]
    parent = current.rpartition("/")[0] if current else None
    return LibraryFolderPage(path=current, parent=parent, folders=folders)


@router.get(
    "/items/{item_id}",
    response_model=ItemDetail,
    responses={
        200: {"model": ItemDetail, "description": "Item detail"},
        304: {"description": "Item unchanged (ETag matched)"},
    },
)
async def get_item(
    item_id: str,
    user: RequireUser,
    session: SessionDep,
    request: Request,
    fields: Annotated[
        str | None,
        Query(description="Comma-separated list of field names to include", max_length=500),
    ] = None,
) -> Response:
    """Return one item if the current user can access its library."""
    res = await session.execute(
        select(MediaItem)
        .options(
            selectinload(MediaItem.movie),
            selectinload(MediaItem.series),
            selectinload(MediaItem.episode).selectinload(Episode.file),
            selectinload(MediaItem.episode)
            .selectinload(Episode.series)
            .selectinload(Series.item)
            .selectinload(MediaItem.images),
            selectinload(MediaItem.book).selectinload(Book.series),
            selectinload(MediaItem.files),
            selectinload(MediaItem.images),
            selectinload(MediaItem.genres),
        )
        .where(MediaItem.id == item_id, is_visible())
    )
    item = res.scalar_one_or_none()
    if (
        item is None
        or not await user_can_access_library(session, user, item.library_id)
        or not is_rating_permitted(item.content_rating, user.max_rating)
    ):
        raise NotFoundError("Item not found", code="item_not_found")

    state = await session.scalar(
        select(UserItemState).where(
            UserItemState.user_id == user.id,
            UserItemState.item_id == item.id,
        )
    )

    item_ts = (
        int(item.updated_at.timestamp() * 1000)
        if item.updated_at
        else (int(item.added_at.timestamp() * 1000) if item.added_at else 0)
    )
    state_ts = int(state.updated_at.timestamp() * 1000) if (state and state.updated_at) else 0
    fields_token = fields.strip() if fields else ""
    etag_raw = f"{item.id}:{item_ts}:{state_ts}:{fields_token}"
    etag = f'"{hashlib.sha256(etag_raw.encode("ascii")).hexdigest()[:16]}"'

    if_none_match = request.headers.get("if-none-match")
    if if_none_match and (if_none_match == "*" or if_none_match.strip('"') == etag.strip('"')):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers={"ETag": etag})

    people = await _people(session, item.id)
    summary = item_summary(item, state)
    movie = item.movie
    series = item.series
    episode = item.episode

    original_title = movie.original_title if movie else (series.original_title if series else None)
    release_date = movie.release_date if movie else (episode.air_date if episode else None)

    files_list = (
        sorted(item.files, key=lambda file: file.path)
        if item.files
        else ([episode.file] if episode and episode.file else [])
    )

    detail = ItemDetail(
        **summary.model_dump(),
        original_title=original_title,
        tagline=movie.tagline if movie else None,
        release_date=release_date,
        edition=movie.edition if movie else None,
        part=movie.part if movie else None,
        provider_ids={str(key): str(value) for key, value in (item.provider_ids or {}).items()},
        files=[
            MediaFileResponse(
                id=media_file.id,
                container=media_file.container,
                duration_seconds=media_file.duration_seconds,
                bit_rate=media_file.bit_rate,
                size_bytes=media_file.size_bytes,
                version_label=media_file.version_label,
                probe_error=media_file.probe_error,
                missing=media_file.missing_since is not None,
                subtitles=subtitle_responses(media_file.id, media_file.path),
                streams=_probe_streams(media_file),
            )
            for media_file in files_list
        ],
        people=people,
        images=[_image_response(image) for image in _ordered_images(item)],
    )

    data = detail.model_dump(mode="json")
    if fields is not None:
        wanted = {f.strip() for f in fields.split(",") if f.strip()}
        if wanted:
            wanted.add("id")
            wanted.add("type")
            filtered = {k: v for k, v in data.items() if k in wanted}
            return JSONResponse(
                content=filtered,
                headers={"ETag": etag, "Cache-Control": "private, no-cache"},
            )

    return JSONResponse(
        content=data,
        headers={"ETag": etag, "Cache-Control": "private, no-cache"},
    )


@router.get("/items/{item_id}/external-urls", response_model=ExternalUrlsResponse)
async def get_external_urls(
    item_id: str,
    user: RequireUser,
    session: SessionDep,
    manager: PluginManagerDep,
) -> ExternalUrlsResponse:
    """Return external links contributed by active plugins for one item."""
    res = await session.execute(select(MediaItem).where(MediaItem.id == item_id, is_visible()))
    item = res.scalar_one_or_none()
    if (
        item is None
        or not await user_can_access_library(session, user, item.library_id)
        or not is_rating_permitted(item.content_rating, user.max_rating)
    ):
        raise NotFoundError("Item not found", code="item_not_found")

    urls: list[ExternalUrlResponse] = []
    for plugin in manager.get_plugins_with_capability(PluginCapability.EXTERNAL_URL):
        # Prefer the typed hook; keep duck-typing for external plugins that
        # predate the ExternalUrlPlugin base class.
        hook: Any = (
            plugin.get_external_urls
            if isinstance(plugin, ExternalUrlPlugin)
            else getattr(plugin, "get_external_urls", None)
        )
        if hook is None:
            continue
        try:
            contributed = [ExternalUrlResponse.model_validate(entry) for entry in hook(item)]
        except Exception:
            plugin_id = getattr(getattr(plugin, "manifest", None), "id", None)
            logger.exception("plugin external-url hook failed", extra={"plugin_id": plugin_id})
            continue
        urls.extend(contributed)
    return ExternalUrlsResponse(urls=urls)


# ------------------------------------------------------------------- helpers


def _clean_folder(folder: str | None) -> str:
    """Normalize a library-relative folder path, rejecting escapes."""
    if not folder:
        return ""
    parts = [part for part in folder.replace("\\", "/").split("/") if part not in ("", ".")]
    if any(part == ".." for part in parts):
        raise ValidationError("Folder path cannot leave the library root", code="invalid_folder")
    return "/".join(parts)


def _relative_folder(path: Path, roots: list[Path]) -> str | None:
    """Return the folder holding ``path`` relative to its library root."""
    for root in sorted(roots, key=lambda item: len(item.parts), reverse=True):
        try:
            relative = path.parent.relative_to(root).as_posix()
        except ValueError:
            continue
        return "" if relative == "." else relative
    return None


async def _book_folders(
    session: AsyncSession, library: Library, folder: str = ""
) -> dict[str, set[str]]:
    """Map books in ``folder`` (or the whole library if empty) to the folders that hold their files.

    Keys are ordered by MediaItem.sort_title.asc(), MediaItem.id.asc().
    """
    stmt = (
        select(MediaItem.id, MediaFile.path)
        .join(MediaFile, MediaFile.item_id == MediaItem.id)
        .where(
            MediaItem.library_id == library.id,
            MediaItem.type == "book",
            MediaFile.missing_since.is_(None),
        )
    )
    if folder:
        conditions = []
        for root in library.paths:
            base = _escape_like(str(Path(root.path) / folder))
            conditions.append(MediaFile.path.like(f"{base}/%", escape="\\"))
        if conditions:
            stmt = stmt.where(or_(*conditions))

    stmt = stmt.order_by(MediaItem.sort_title.asc(), MediaItem.id.asc())
    rows = await session.execute(stmt)
    roots = [Path(root.path) for root in library.paths]
    folders: dict[str, set[str]] = {}
    for item_id, file_path in rows.all():
        folder_rel = _relative_folder(Path(file_path), roots)
        if folder_rel is not None:
            folders.setdefault(item_id, set()).add(folder_rel)
    return folders


def _escape_like(value: str) -> str:
    """Escape LIKE wildcards in a literal path prefix."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _in_book_folder(library: Library, folder: str) -> ColumnElement[bool]:
    """Match books with a file directly inside ``folder``."""
    conditions = []
    for root in library.paths:
        base = _escape_like(str(Path(root.path) / folder) if folder else str(Path(root.path)))
        prefix = f"{base}/%"
        conditions.append(
            and_(
                MediaFile.path.like(prefix, escape="\\"),
                MediaFile.path.not_like(f"{prefix}/%", escape="\\"),
            )
        )
    return MediaItem.files.any(and_(MediaFile.missing_since.is_(None), or_(*conditions)))


def _sort_expression(sort: str, direction: SortOrder) -> Any:
    if sort == "title":
        return cast(ColumnElement[Any], MediaItem.sort_title)
    if sort == "added":
        return cast(ColumnElement[Any], MediaItem.added_at)
    if sort == "year":
        year_sentinel = -_NULL_YEAR if direction == "desc" else _NULL_YEAR
        return func.coalesce(MediaItem.year, year_sentinel)
    rating_sentinel = -_NULL_RATING if direction == "desc" else _NULL_RATING
    return func.coalesce(MediaItem.rating, rating_sentinel)


def _item_key(item: MediaItem, sort: str, direction: SortOrder) -> Any:
    if sort == "title":
        return item.sort_title
    if sort == "added":
        return item.added_at
    if sort == "year":
        return (
            item.year
            if item.year is not None
            else (-_NULL_YEAR if direction == "desc" else _NULL_YEAR)
        )
    return (
        item.rating
        if item.rating is not None
        else (-_NULL_RATING if direction == "desc" else _NULL_RATING)
    )


def _encode_cursor(*, sort: str, direction: SortOrder, key: Any, item_id: str) -> str:
    value = key.isoformat() if isinstance(key, datetime) else key
    payload = {"s": sort, "d": direction, "k": value, "id": item_id}
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _decode_cursor(cursor: str, *, sort: str, direction: SortOrder) -> tuple[Any, str]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
    except ValueError, UnicodeDecodeError, binascii.Error:
        raise ValidationError("Invalid cursor", code="invalid_cursor") from None
    if not isinstance(payload, dict) or payload.get("s") != sort or payload.get("d") != direction:
        raise ValidationError("Cursor does not match the requested sort", code="invalid_cursor")
    item_id = payload.get("id")
    value = payload.get("k")
    if not isinstance(item_id, str) or not item_id:
        raise ValidationError("Invalid cursor", code="invalid_cursor")
    if sort == "title":
        if not isinstance(value, str):
            raise ValidationError("Invalid cursor", code="invalid_cursor")
    elif sort == "added":
        try:
            value = datetime.fromisoformat(str(value))
        except ValueError:
            raise ValidationError("Invalid cursor", code="invalid_cursor") from None
    elif isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError("Invalid cursor", code="invalid_cursor")
    return value, item_id


async def watch_states(
    session: AsyncSession, user_id: str, item_ids: list[str]
) -> dict[str, UserItemState]:
    if not item_ids:
        return {}
    rows = await session.scalars(
        select(UserItemState).where(
            UserItemState.user_id == user_id,
            UserItemState.item_id.in_(item_ids),
        )
    )
    return {state.item_id: state for state in rows}


def watch_state_response(state: UserItemState | None) -> WatchStateResponse:
    if state is None:
        return WatchStateResponse()
    return WatchStateResponse(
        watched=state.played,
        position_ms=state.position_ms,
        favorite=state.favorite,
        play_count=state.play_count,
        last_played_at=state.last_played_at,
    )


def subtitle_responses(
    file_id: str, video_path: str, *, token: str | None = None
) -> list[SubtitleResponse]:
    """Describe the sidecars next to a file, optionally with a media token."""
    query = f"?token={quote(token, safe='')}" if token else ""
    responses: list[SubtitleResponse] = []
    for path in discover_subtitles(video_path):
        subtitle_id = encode_subtitle_id(file_id, path.name)
        suffix = path.suffix.casefold()
        # ASS/SSA sidecars advertise their raw endpoint so styled clients
        # (JASSUB, ass-media) render positioning/fonts; everything else is
        # served as the WebVTT conversion.
        extension = "ass" if suffix in (".ass", ".ssa") else "vtt"
        lang = subtitle_language(video_path, path)
        responses.append(
            SubtitleResponse(
                id=subtitle_id,
                name=path.name,
                format=suffix.lstrip("."),
                language=lang,
                language_code=normalize_language_code(lang),
                url=f"/api/v1/subtitles/{subtitle_id}.{extension}{query}",
            )
        )
    return responses


def _ordered_images(item: MediaItem) -> list[ImageModel]:
    return sorted(item.images, key=lambda image: (image.kind, not image.is_primary, image.id))


def _image_response(image: ImageModel) -> ImageResponse:
    return ImageResponse(
        id=image.id,
        kind=image.kind,
        width=image.width,
        height=image.height,
        blurhash=image.blurhash,
        is_primary=image.is_primary,
        url=f"/api/v1/images/{image.id}",
    )


def _primary_image(item: MediaItem, kind: str) -> ImageResponse | None:
    candidates = [image for image in item.images if image.kind == kind]
    if candidates:
        primary = next((image for image in candidates if image.is_primary), candidates[0])
        return _image_response(primary)
    if item.type == "episode" and kind == "poster":
        stills = [image for image in item.images if image.kind in ("still", "thumbnail")]
        if stills:
            return _image_response(stills[0])
    return None


def _is_loaded(instance: object, attr: str) -> bool:
    try:
        insp = inspect(instance)
        if insp is None or not hasattr(insp, "unloaded"):
            return True
        return attr not in insp.unloaded
    except Exception:  # noqa: BLE001 - inspect() is best-effort here; assume the attribute is loaded
        return True


# MediaItem declares every subtype relation lazy="selectin". Without an
# override, a page of cards also loads movies, seasons, files and the whole
# nested series/season/episode graph, none of which item_summary reads.
_CARD_LAZY_RELATIONSHIPS = (
    lazyload(MediaItem.movie),
    lazyload(MediaItem.series),
    lazyload(MediaItem.season),
    lazyload(MediaItem.artist),
    lazyload(MediaItem.files),
)


def card_load_options() -> tuple[Any, ...]:
    """Eager-load only what :func:`item_summary` reads for a catalog card.

    Use on any query whose rows are passed to ``item_summary``. Detail
    endpoints need their full relationship graph and must not use this.
    """
    nested_item = (
        *_CARD_LAZY_RELATIONSHIPS,
        lazyload(MediaItem.album),
        lazyload(MediaItem.book),
        lazyload(MediaItem.track),
        lazyload(MediaItem.episode),
        selectinload(MediaItem.images),
    )
    series = (
        lazyload(Series.seasons),
        lazyload(Series.episodes),
        selectinload(Series.item).options(*nested_item, selectinload(MediaItem.genres)),
    )
    album = (
        lazyload(Album.tracks),
        selectinload(Album.item).options(*nested_item, selectinload(MediaItem.genres)),
    )
    album_card = (
        lazyload(Album.tracks),
        selectinload(Album.artist).selectinload(Artist.item).options(*nested_item),
    )
    return (
        *_CARD_LAZY_RELATIONSHIPS,
        selectinload(MediaItem.images),
        selectinload(MediaItem.genres),
        selectinload(MediaItem.book).selectinload(Book.series),
        selectinload(MediaItem.album).options(*album_card),
        selectinload(MediaItem.track).options(
            lazyload(Track.file),
            lazyload(Track.artist),
            selectinload(Track.album).options(*album),
        ),
        selectinload(MediaItem.episode).options(
            lazyload(Episode.file),
            lazyload(Episode.season),
            selectinload(Episode.series).options(*series),
        ),
    )


def item_summary(
    item: MediaItem,
    state: UserItemState | None,
    episode_count: int | None = None,
    *,
    library_name: str | None = None,
) -> ItemSummary:
    series_id: str | None = None
    series_title: str | None = None
    series_poster: ImageResponse | None = None
    season_number: int | None = None
    episode_number: int | None = None
    volume: str | None = None
    album_id: str | None = None
    album_artist: str | None = None
    poster: ImageResponse | None = _primary_image(item, "poster")
    if item.type == "episode":
        ep = getattr(item, "episode", None)
        if ep is not None:
            series_id = ep.series_id
            season_number = ep.season_number
            episode_number = ep.episode_number
            series = getattr(ep, "series", None) if _is_loaded(ep, "series") else None
            if series is not None:
                series_item = getattr(series, "item", None) if _is_loaded(series, "item") else None
                if series_item is not None:
                    series_title = series_item.title
                    series_poster = _primary_image(series_item, "poster")
    elif item.type == "book":
        book = getattr(item, "book", None)
        if book is not None:
            if book.series_id is not None:
                series_id = book.series_id
                if _is_loaded(book, "series") and book.series is not None:
                    series_title = book.series.name
            if book.series_index is not None:
                idx = book.series_index
                volume = f"Vol. {int(idx)}" if idx == int(idx) else f"Vol. {idx}"
    elif item.type in ("album", "music"):
        alb = getattr(item, "album", None) if _is_loaded(item, "album") else None
        if alb is not None:
            album_artist = alb.album_artist
            if not album_artist and _is_loaded(alb, "artist") and alb.artist is not None:
                artist_item = alb.artist.item if _is_loaded(alb.artist, "item") else None
                if artist_item is not None:
                    album_artist = artist_item.title
    elif item.type == "track":
        # Track items have no artwork of their own; the album cover is the art
        # shown on cards, and the album id is what links/queues the track.
        tr = getattr(item, "track", None) if _is_loaded(item, "track") else None
        if tr is not None:
            album_id = tr.album_id
            if _is_loaded(tr, "album") and tr.album is not None:
                album_artist = tr.album.album_artist
                if (
                    not album_artist
                    and _is_loaded(tr.album, "artist")
                    and tr.album.artist is not None
                ):
                    artist_item = (
                        tr.album.artist.item if _is_loaded(tr.album.artist, "item") else None
                    )
                    if artist_item is not None:
                        album_artist = artist_item.title
                if poster is None:
                    album_item = tr.album.item if _is_loaded(tr.album, "item") else None
                    if album_item is not None:
                        poster = _primary_image(album_item, "poster")

    return ItemSummary(
        id=item.id,
        type=item.type,
        library_id=item.library_id,
        library_name=library_name,
        title=item.title,
        sort_title=item.sort_title,
        year=item.year,
        overview=item.overview,
        rating=item.rating,
        content_rating=item.content_rating,
        runtime_seconds=item.runtime_seconds,
        added_at=item.added_at,
        match_state=item.match_state,
        genres=sorted(genre.name for genre in item.genres),
        poster=poster,
        backdrop=_primary_image(item, "backdrop"),
        watch_state=watch_state_response(state),
        series_id=series_id,
        series_title=series_title,
        series_poster=series_poster,
        season_number=season_number,
        episode_number=episode_number,
        episode_count=episode_count,
        volume=volume,
        album_id=album_id,
        album_artist=album_artist,
    )


async def person_profile_images(
    session: AsyncSession, person_ids: Sequence[str]
) -> dict[str, ImageResponse]:
    """Batch-load primary profile images for the given person IDs."""
    if not person_ids:
        return {}
    rows = await session.scalars(
        select(ImageModel)
        .where(ImageModel.person_id.in_(person_ids), ImageModel.kind == "profile")
        .order_by(ImageModel.is_primary.desc(), ImageModel.id)
    )
    by_person: dict[str, ImageResponse] = {}
    for img in rows.all():
        if img.person_id is not None and img.person_id not in by_person:
            by_person[img.person_id] = _image_response(img)
    return by_person


async def _people(session: AsyncSession, item_id: str) -> list[PersonCreditResponse]:
    rows = (
        await session.execute(
            select(
                Person.id,
                Person.name,
                ItemPerson.role,
                ItemPerson.character,
                ItemPerson.ordering,
            )
            .join(ItemPerson, ItemPerson.person_id == Person.id)
            .where(ItemPerson.item_id == item_id)
            .order_by(ItemPerson.role, ItemPerson.ordering, Person.name)
        )
    ).all()
    images = await person_profile_images(session, [row[0] for row in rows])
    return [
        PersonCreditResponse(
            id=person_id,
            name=name,
            role=role,
            character=character,
            ordering=ordering,
            image=images.get(person_id),
        )
        for person_id, name, role, character, ordering in rows
    ]


__all__ = ["ItemDetail", "ItemPage", "ItemSummary", "router"]
