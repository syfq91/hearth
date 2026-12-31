"""Administrator metadata search, manual matching, and editing endpoints."""

import logging
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from app.core.config import Settings
from app.core.deps import (
    ImagePipelineDep,
    PluginManagerDep,
    RequireAdmin,
    SessionmakerDep,
    SettingsDep,
)
from app.core.errors import BadGatewayError, NotFoundError, ValidationError
from app.db.models import (
    Author,
    Book,
    BookSeries,
    Episode,
    MediaItem,
    Season,
    Track,
)
from app.db.session import SessionDep
from app.services.audit import record_audit
from app.services.media.genres import replace_item_genres
from app.services.media.titles import sort_title as compute_sort_title
from app.services.metadata.base import (
    ProviderError,
    ProviderImage,
    ProviderRateLimited,
    SearchResult,
)
from app.services.metadata.factory import build_metadata_matcher
from app.services.metadata.matching import MetadataMatcher
from app.services.metadata.urls import UrlResolutionError

router = APIRouter(tags=["metadata"])
logger = logging.getLogger("app.api.v1.metadata")


def build_matcher(
    settings: Settings,
    sessionmaker: async_sessionmaker[AsyncSession],
    plugin_manager: Any,
) -> MetadataMatcher:
    """Construct the matcher for a request; overridable in tests."""
    return build_metadata_matcher(settings, sessionmaker, plugin_manager)


def get_metadata_matcher(
    request: Request,
    settings: SettingsDep,
    sessionmaker: SessionmakerDep,
    plugin_manager: PluginManagerDep,
) -> MetadataMatcher:
    """Reuse one matcher (and its provider HTTP clients) for the whole app."""
    matcher = getattr(request.app.state, "metadata_matcher", None)
    if matcher is None:
        matcher = build_matcher(settings, sessionmaker, plugin_manager)
        request.app.state.metadata_matcher = matcher
    return matcher


MetadataMatcherDep = Annotated[MetadataMatcher, Depends(get_metadata_matcher)]


def _provider_bad_gateway(exc: ProviderError) -> BadGatewayError:
    """Preserve the upstream reason instead of masking it as a missing item.

    These endpoints are admin-only and built-in providers keep their
    messages free of credentials/URLs (status codes and exception type
    names only); plugin authors must do the same — see ``ProviderError``.
    The failure is also logged server-side because callers raise the
    returned error with ``from None``.
    """
    logger.warning(
        "metadata provider request failed",
        extra={"error": str(exc), "provider_error": type(exc).__name__},
    )
    if isinstance(exc, ProviderRateLimited):
        return BadGatewayError(
            str(exc),
            code="metadata_provider_rate_limited",
            details={"retry_after": exc.retry_after} if exc.retry_after is not None else None,
        )
    return BadGatewayError(str(exc), code="metadata_provider_error")


class SearchResultResponse(BaseModel):
    """One candidate returned to an administrator."""

    model_config = ConfigDict(from_attributes=True)

    provider: str
    provider_id: str
    title: str
    year: int | None = None
    overview: str | None = None
    poster_url: str | None = None
    backdrop_url: str | None = None
    popularity: float = 0.0
    source_url: str | None = None
    season_number: int | None = None
    episode_number: int | None = None


class ResolveUrlRequest(BaseModel):
    """A public provider URL pasted into the manual-match search box."""

    item_id: str = Field(min_length=1, max_length=64)
    url: str = Field(min_length=1, max_length=2000)


class MatchRequest(BaseModel):
    """A specific candidate chosen by an administrator."""

    provider: str = Field(min_length=1, max_length=32)
    provider_id: str = Field(min_length=1, max_length=128)
    season_number: int | None = Field(default=None, ge=0, le=1000)
    episode_number: int | None = Field(default=None, ge=0, le=1000)


class MatchResponse(BaseModel):
    """The result of a manual match."""

    item_id: str
    state: str
    provider: str | None = None
    provider_id: str | None = None
    score: float | None = None
    error: str | None = None


@router.get("/metadata/search")
async def search_metadata(
    actor: RequireAdmin,
    matcher: MetadataMatcherDep,
    query: Annotated[str, Query(min_length=1, max_length=200)],
    year: Annotated[int | None, Query(ge=1800, le=2100)] = None,
    provider: Annotated[str | None, Query(max_length=32)] = None,
    item_id: Annotated[str | None, Query(max_length=64)] = None,
) -> list[SearchResultResponse]:
    """Search configured metadata providers for a manual match.

    When ``item_id`` is supplied the search is dispatched to providers that
    support that item's media type (books need ``search_book``, for example).
    """

    if provider is not None and matcher.get_provider(provider) is None:
        raise ValidationError(f"Unknown metadata provider {provider!r}", code="unknown_provider")
    try:
        if item_id is not None:
            results = await matcher.search_for_item(item_id, query, year)
        else:
            results = await matcher.search(query, year)
    except ProviderError as exc:
        raise _provider_bad_gateway(exc) from None

    if provider is not None:
        results = [result for result in results if result.provider == provider]
    return [_search_response(result) for result in results]


@router.post("/metadata/resolve", response_model=list[SearchResultResponse])
async def resolve_metadata_url(
    payload: ResolveUrlRequest,
    actor: RequireAdmin,
    matcher: MetadataMatcherDep,
    session: SessionDep,
) -> list[SearchResultResponse]:
    """Fetch the exact item named by a pasted public provider URL."""

    item = await session.get(MediaItem, payload.item_id)
    if item is None:
        raise NotFoundError("Item not found", code="item_not_found")
    try:
        results = await matcher.resolve_url(payload.item_id, payload.url)
    except UrlResolutionError as exc:
        raise ValidationError(str(exc), code="invalid_provider_url") from None
    except ProviderError as exc:
        raise _provider_bad_gateway(exc) from None
    return [_search_response(result) for result in results]


@router.get("/metadata/providers", response_model=list[str])
async def list_metadata_providers(
    _actor: RequireAdmin,
    matcher: MetadataMatcherDep,
) -> list[str]:
    """List enabled online metadata providers available for manual matching.

    The local NFO provider is omitted: it cannot be searched as an online
    source and is useful only during automatic matching.
    """
    return sorted(
        provider.name
        for provider in matcher.providers
        if provider.enabled and provider.name != "local"
    )


@router.post("/items/{item_id}/match")
async def manual_match(
    item_id: str,
    payload: MatchRequest,
    actor: RequireAdmin,
    matcher: MetadataMatcherDep,
    session: SessionDep,
) -> MatchResponse:
    """Attach a specific provider candidate to an item, bypassing scoring."""

    item = await session.get(MediaItem, item_id)
    if item is None:
        raise NotFoundError("Item not found", code="item_not_found")

    try:
        result = await matcher.manual_match(
            item_id,
            payload.provider,
            payload.provider_id,
            season_number=payload.season_number,
            episode_number=payload.episode_number,
        )
    except ProviderError as exc:
        raise _provider_bad_gateway(exc) from None

    if result.error == "Item not found":
        raise NotFoundError("Item not found", code="item_not_found")

    record_audit(
        session,
        actor_id=actor.id,
        action="item.match",
        target_type="item",
        target_id=item_id,
        details={
            "provider": payload.provider,
            "provider_id": payload.provider_id,
            "season_number": payload.season_number,
            "episode_number": payload.episode_number,
            "state": result.state,
        },
    )
    await session.commit()
    return MatchResponse(
        item_id=result.item_id,
        state=result.state,
        provider=result.provider,
        provider_id=result.provider_id,
        score=result.score,
        error=result.error,
    )


def _search_response(result: SearchResult) -> SearchResultResponse:
    return SearchResultResponse(
        provider=result.provider,
        provider_id=result.provider_id,
        title=result.title,
        year=result.year,
        overview=result.overview,
        poster_url=result.poster_url,
        backdrop_url=result.backdrop_url,
        popularity=result.popularity,
        source_url=result.source_url,
        season_number=result.season_number,
        episode_number=result.episode_number,
    )


# ------------------------------------------------------------ metadata editor

_ALLOWED_UPLOAD_MIME_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
}

ArtworkKind = Literal["poster", "backdrop", "still", "thumbnail"]


class EditableImage(BaseModel):
    """Artwork row attached to an editable item."""

    id: str
    kind: str
    is_primary: bool
    provider: str | None = None
    width: int | None = None
    height: int | None = None
    url: str


class MetadataTreeItem(BaseModel):
    """Compact item row for the metadata editor browser tree."""

    id: str
    library_id: str
    type: str
    title: str
    year: int | None = None
    match_state: str
    has_children: bool = False
    primary_image_id: str | None = None
    parent_id: str | None = None
    season_number: int | None = None
    episode_number: int | None = None
    disc_number: int | None = None
    track_number: int | None = None


class MetadataTreeResponse(BaseModel):
    """Paginated slice of metadata editor browser rows."""

    items: list[MetadataTreeItem]
    total: int
    has_more: bool


class EditableMetadataResponse(BaseModel):
    """Full editable metadata snapshot for any catalog item."""

    id: str
    library_id: str
    type: str
    title: str
    sort_title: str
    year: int | None = None
    overview: str | None = None
    rating: float | None = None
    content_rating: str | None = None
    runtime_seconds: int | None = None
    match_state: str
    provider_ids: dict[str, Any] = Field(default_factory=dict)
    genres: list[str] = Field(default_factory=list)
    images: list[EditableImage] = Field(default_factory=list)
    file_paths: list[str] = Field(default_factory=list)

    # Movie / Series shared
    original_title: str | None = None
    # Movie
    edition: str | None = None
    part: int | None = None
    tagline: str | None = None
    release_date: str | None = None
    # Series
    status: str | None = None
    first_air_date: str | None = None
    network: str | None = None
    # Season / Episode
    series_id: str | None = None
    season_id: str | None = None
    season_number: int | None = None
    episode_number: int | None = None
    air_date: str | None = None
    absolute_number: int | None = None
    # Book
    author_name: str | None = None
    series_name: str | None = None
    series_index: float | None = None
    isbn: str | None = None
    publisher: str | None = None
    published_date: str | None = None
    page_count: int | None = None
    language: str | None = None
    # Artist
    sort_name: str | None = None
    country: str | None = None
    disambiguation: str | None = None
    # Album
    album_artist: str | None = None
    total_discs: int | None = None
    total_tracks: int | None = None
    # Track
    disc_number: int | None = None
    track_number: int | None = None
    duration_seconds: float | None = None


class MetadataUpdateRequest(BaseModel):
    """Partial update payload for editing item metadata in the database."""

    title: str | None = Field(default=None, min_length=1, max_length=512)
    sort_title: str | None = Field(default=None, max_length=512)
    year: int | None = Field(default=None, ge=1, le=2200)
    overview: str | None = Field(default=None, max_length=20000)
    rating: float | None = Field(default=None, ge=0.0, le=10.0)
    content_rating: str | None = Field(default=None, max_length=16)
    runtime_seconds: int | None = Field(default=None, ge=0, le=1_000_000)
    genres: list[str] | None = Field(default=None, max_length=100)

    # Movie / Series
    original_title: str | None = Field(default=None, max_length=512)
    edition: str | None = Field(default=None, max_length=64)
    part: int | None = Field(default=None, ge=0, le=1000)
    tagline: str | None = Field(default=None, max_length=512)
    release_date: str | None = Field(default=None, max_length=10)
    status: str | None = Field(default=None, max_length=64)
    first_air_date: str | None = Field(default=None, max_length=10)
    network: str | None = Field(default=None, max_length=128)
    # Season / Episode
    season_number: int | None = Field(default=None, ge=0, le=1000)
    episode_number: int | None = Field(default=None, ge=0, le=10000)
    air_date: str | None = Field(default=None, max_length=10)
    absolute_number: int | None = Field(default=None, ge=0, le=100000)
    # Book
    author_name: str | None = Field(default=None, max_length=255)
    series_name: str | None = Field(default=None, max_length=255)
    series_index: float | None = Field(default=None, ge=0.0, le=100000.0)
    isbn: str | None = Field(default=None, max_length=32)
    publisher: str | None = Field(default=None, max_length=255)
    published_date: str | None = Field(default=None, max_length=32)
    page_count: int | None = Field(default=None, ge=0, le=100000)
    language: str | None = Field(default=None, max_length=16)
    # Artist
    sort_name: str | None = Field(default=None, max_length=512)
    country: str | None = Field(default=None, max_length=64)
    disambiguation: str | None = Field(default=None, max_length=255)
    # Album
    album_artist: str | None = Field(default=None, max_length=512)
    total_discs: int | None = Field(default=None, ge=0, le=1000)
    total_tracks: int | None = Field(default=None, ge=0, le=10000)
    # Track
    disc_number: int | None = Field(default=None, ge=0, le=1000)
    track_number: int | None = Field(default=None, ge=0, le=10000)
    duration_seconds: float | None = Field(default=None, ge=0.0, le=1_000_000.0)


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _primary_image_id(item: MediaItem) -> str | None:
    images = list(item.images or [])
    for img in images:
        if img.is_primary and img.kind == "poster":
            return img.id
    for img in images:
        if img.is_primary:
            return img.id
    return images[0].id if images else None


def _item_load_options() -> tuple[Any, ...]:
    return (
        selectinload(MediaItem.movie),
        selectinload(MediaItem.series),
        selectinload(MediaItem.season),
        selectinload(MediaItem.episode),
        selectinload(MediaItem.artist),
        selectinload(MediaItem.album),
        selectinload(MediaItem.track),
        selectinload(MediaItem.book).selectinload(Book.author),
        selectinload(MediaItem.book).selectinload(Book.series),
        selectinload(MediaItem.genres),
        selectinload(MediaItem.images),
        selectinload(MediaItem.files),
    )


async def _load_editable_item(session: AsyncSession, item_id: str) -> MediaItem | None:
    query = select(MediaItem).where(MediaItem.id == item_id).options(*_item_load_options())
    return await session.scalar(query)


def _to_editable_response(item: MediaItem) -> EditableMetadataResponse:
    images = [
        EditableImage(
            id=img.id,
            kind=img.kind,
            is_primary=img.is_primary,
            provider=img.provider,
            width=img.width,
            height=img.height,
            url=f"/api/v1/images/{img.id}",
        )
        for img in sorted(
            item.images or [],
            key=lambda i: (0 if i.is_primary else 1, i.kind, i.id),
        )
    ]
    data: dict[str, Any] = {
        "id": item.id,
        "library_id": item.library_id,
        "type": item.type,
        "title": item.title,
        "sort_title": item.sort_title,
        "year": item.year,
        "overview": item.overview,
        "rating": item.rating,
        "content_rating": item.content_rating,
        "runtime_seconds": item.runtime_seconds,
        "match_state": item.match_state,
        "provider_ids": dict(item.provider_ids or {}),
        "genres": sorted((g.name for g in item.genres or []), key=str.casefold),
        "images": images,
        "file_paths": sorted(f.path for f in item.files or []),
    }
    if item.movie is not None:
        data.update(
            original_title=item.movie.original_title,
            edition=item.movie.edition,
            part=item.movie.part,
            tagline=item.movie.tagline,
            release_date=item.movie.release_date,
        )
    if item.series is not None:
        data.update(
            original_title=item.series.original_title,
            status=item.series.status,
            first_air_date=item.series.first_air_date,
            network=item.series.network,
        )
    if item.season is not None:
        data.update(
            series_id=item.season.series_id,
            season_number=item.season.season_number,
            air_date=item.season.air_date,
        )
    if item.episode is not None:
        data.update(
            series_id=item.episode.series_id,
            season_id=item.episode.season_id,
            season_number=item.episode.season_number,
            episode_number=item.episode.episode_number,
            air_date=item.episode.air_date,
            absolute_number=item.episode.absolute_number,
        )
    if item.book is not None:
        data.update(
            author_name=item.book.author.name if item.book.author is not None else None,
            series_name=item.book.series.name if item.book.series is not None else None,
            series_index=item.book.series_index,
            isbn=item.book.isbn,
            publisher=item.book.publisher,
            published_date=item.book.published_date,
            page_count=item.book.page_count,
            language=item.book.language,
        )
    if item.artist is not None:
        data.update(
            sort_name=item.artist.sort_name,
            country=item.artist.country,
            disambiguation=item.artist.disambiguation,
        )
    if item.album is not None:
        data.update(
            album_artist=item.album.album_artist,
            release_date=item.album.release_date,
            total_discs=item.album.total_discs,
            total_tracks=item.album.total_tracks,
        )
    if item.track is not None:
        data.update(
            disc_number=item.track.disc_number,
            track_number=item.track.track_number,
            duration_seconds=item.track.duration_seconds,
        )
    return EditableMetadataResponse(**data)


@router.get("/admin/metadata/items", response_model=MetadataTreeResponse)
async def list_metadata_editor_items(
    _actor: RequireAdmin,
    session: SessionDep,
    library_id: Annotated[str | None, Query(max_length=64)] = None,
    parent_id: Annotated[str | None, Query(max_length=64)] = None,
    item_type: Annotated[str | None, Query(alias="type", max_length=16)] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    match_state: Annotated[Literal["pending", "matched", "unmatched"] | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> MetadataTreeResponse:
    """List catalog items for the admin metadata editor tree and search."""
    conditions: list[Any] = []
    if library_id:
        conditions.append(MediaItem.library_id == library_id)
    if match_state:
        conditions.append(MediaItem.match_state == match_state)
    if item_type:
        conditions.append(MediaItem.type == item_type)

    query_text = q.strip() if q else ""
    if query_text:
        pattern = f"%{query_text}%"
        conditions.append(
            or_(
                MediaItem.title.ilike(pattern),
                MediaItem.sort_title.ilike(pattern),
            )
        )

    order_by: tuple[Any, ...] = (MediaItem.sort_title.asc(), MediaItem.id.asc())
    if parent_id:
        parent = await session.get(MediaItem, parent_id)
        if parent is None:
            raise NotFoundError("Parent item not found", code="item_not_found")
        if parent.type == "series":
            season_ids = select(Season.item_id).where(Season.series_id == parent.id)
            conditions.append(MediaItem.id.in_(season_ids))
            base = select(MediaItem).join(Season, Season.item_id == MediaItem.id).where(*conditions)
            order_by = (Season.season_number.asc(), MediaItem.id.asc())
        elif parent.type == "season":
            ep_ids = select(Episode.item_id).where(Episode.season_id == parent.id)
            conditions.append(MediaItem.id.in_(ep_ids))
            base = (
                select(MediaItem).join(Episode, Episode.item_id == MediaItem.id).where(*conditions)
            )
            order_by = (
                Episode.season_number.asc(),
                Episode.episode_number.asc(),
                MediaItem.id.asc(),
            )
        elif parent.type == "artist":
            from app.db.models import Album

            album_ids = select(Album.item_id).where(Album.artist_id == parent.id)
            conditions.append(MediaItem.id.in_(album_ids))
            base = select(MediaItem).where(*conditions)
            order_by = (MediaItem.year.asc().nulls_last(), MediaItem.sort_title.asc())
        elif parent.type == "album":
            track_ids = select(Track.item_id).where(Track.album_id == parent.id)
            conditions.append(MediaItem.id.in_(track_ids))
            base = select(MediaItem).join(Track, Track.item_id == MediaItem.id).where(*conditions)
            order_by = (
                Track.disc_number.asc(),
                Track.track_number.asc().nulls_last(),
                MediaItem.id.asc(),
            )
        else:
            return MetadataTreeResponse(items=[], total=0, has_more=False)
    else:
        if not query_text and not item_type and not match_state:
            conditions.append(MediaItem.type.in_(("movie", "series", "artist", "book")))
        base = select(MediaItem).where(*conditions)

    total = int((await session.scalar(select(func.count()).select_from(base.subquery()))) or 0)
    rows = list(
        await session.scalars(
            base.options(
                selectinload(MediaItem.images),
                selectinload(MediaItem.season),
                selectinload(MediaItem.episode),
                selectinload(MediaItem.track),
            )
            .order_by(*order_by)
            .offset(offset)
            .limit(limit)
        )
    )
    items = [
        MetadataTreeItem(
            id=row.id,
            library_id=row.library_id,
            type=row.type,
            title=row.title,
            year=row.year,
            match_state=row.match_state,
            has_children=row.type in ("series", "season", "artist", "album"),
            primary_image_id=_primary_image_id(row),
            parent_id=parent_id,
            season_number=(
                row.season.season_number
                if row.season is not None
                else (row.episode.season_number if row.episode is not None else None)
            ),
            episode_number=row.episode.episode_number if row.episode is not None else None,
            disc_number=row.track.disc_number if row.track is not None else None,
            track_number=row.track.track_number if row.track is not None else None,
        )
        for row in rows
    ]
    return MetadataTreeResponse(
        items=items,
        total=total,
        has_more=offset + len(items) < total,
    )


@router.get("/admin/items/{item_id}/metadata", response_model=EditableMetadataResponse)
async def get_editable_metadata(
    item_id: str,
    _actor: RequireAdmin,
    session: SessionDep,
) -> EditableMetadataResponse:
    """Return the full editable metadata snapshot for one item."""
    item = await _load_editable_item(session, item_id)
    if item is None:
        raise NotFoundError("Item not found", code="item_not_found")
    return _to_editable_response(item)


@router.patch("/admin/items/{item_id}/metadata", response_model=EditableMetadataResponse)
async def update_item_metadata(
    item_id: str,
    payload: MetadataUpdateRequest,
    actor: RequireAdmin,
    session: SessionDep,
) -> EditableMetadataResponse:
    """Partially update editable metadata fields for an item in the database."""
    item = await _load_editable_item(session, item_id)
    if item is None:
        raise NotFoundError("Item not found", code="item_not_found")

    fields_set = payload.model_fields_set
    changed: list[str] = []

    if "title" in fields_set and payload.title is not None:
        cleaned = payload.title.strip()
        if not cleaned:
            raise ValidationError("Title cannot be empty", code="invalid_title")
        item.title = cleaned
        changed.append("title")
        if "sort_title" not in fields_set:
            item.sort_title = compute_sort_title(cleaned)
            changed.append("sort_title")

    if "sort_title" in fields_set:
        cleaned_sort = _clean_text(payload.sort_title)
        item.sort_title = cleaned_sort or compute_sort_title(item.title)
        changed.append("sort_title")

    for common_field in ("year", "rating", "runtime_seconds"):
        if common_field in fields_set:
            setattr(item, common_field, getattr(payload, common_field))
            changed.append(common_field)

    for text_field in ("overview", "content_rating"):
        if text_field in fields_set:
            setattr(item, text_field, _clean_text(getattr(payload, text_field)))
            changed.append(text_field)

    if "genres" in fields_set and payload.genres is not None:
        await replace_item_genres(session, item.id, payload.genres)
        changed.append("genres")

    if item.movie is not None:
        for mf in ("original_title", "edition", "tagline", "release_date"):
            if mf in fields_set:
                setattr(item.movie, mf, _clean_text(getattr(payload, mf)))
                changed.append(mf)
        if "part" in fields_set:
            item.movie.part = payload.part
            changed.append("part")

    if item.series is not None:
        for sf in ("original_title", "status", "first_air_date", "network"):
            if sf in fields_set:
                setattr(item.series, sf, _clean_text(getattr(payload, sf)))
                changed.append(sf)

    if item.season is not None:
        if "season_number" in fields_set and payload.season_number is not None:
            item.season.season_number = payload.season_number
            changed.append("season_number")
        if "air_date" in fields_set:
            item.season.air_date = _clean_text(payload.air_date)
            changed.append("air_date")

    if item.episode is not None:
        for ef in ("season_number", "episode_number", "absolute_number"):
            if ef in fields_set:
                setattr(item.episode, ef, getattr(payload, ef))
                changed.append(ef)
        if "air_date" in fields_set:
            item.episode.air_date = _clean_text(payload.air_date)
            changed.append("air_date")

    if item.book is not None:
        for bf in ("isbn", "publisher", "published_date", "language"):
            if bf in fields_set:
                setattr(item.book, bf, _clean_text(getattr(payload, bf)))
                changed.append(bf)
        for bn in ("series_index", "page_count"):
            if bn in fields_set:
                setattr(item.book, bn, getattr(payload, bn))
                changed.append(bn)
        if "author_name" in fields_set:
            name = _clean_text(payload.author_name)
            if name is None:
                item.book.author_id = None
            else:
                author = await session.scalar(
                    select(Author).where(func.lower(Author.name) == name.lower())
                )
                if author is None:
                    author = Author(name=name, sort_name=name)
                    session.add(author)
                    await session.flush()
                item.book.author_id = author.id
            changed.append("author_name")
        if "series_name" in fields_set:
            sname = _clean_text(payload.series_name)
            if sname is None:
                item.book.series_id = None
            else:
                book_series = await session.scalar(
                    select(BookSeries).where(
                        BookSeries.library_id == item.library_id,
                        func.lower(BookSeries.name) == sname.lower(),
                    )
                )
                if book_series is None:
                    book_series = BookSeries(library_id=item.library_id, name=sname)
                    session.add(book_series)
                    await session.flush()
                item.book.series_id = book_series.id
            changed.append("series_name")

    if item.artist is not None:
        for af in ("sort_name", "country", "disambiguation"):
            if af in fields_set:
                setattr(item.artist, af, _clean_text(getattr(payload, af)))
                changed.append(af)

    if item.album is not None:
        for alf in ("album_artist", "release_date"):
            if alf in fields_set:
                setattr(item.album, alf, _clean_text(getattr(payload, alf)))
                changed.append(alf)
        for aln in ("total_discs", "total_tracks"):
            if aln in fields_set:
                setattr(item.album, aln, getattr(payload, aln))
                changed.append(aln)

    if item.track is not None:
        if "disc_number" in fields_set and payload.disc_number is not None:
            item.track.disc_number = payload.disc_number
            changed.append("disc_number")
        for tn in ("track_number", "duration_seconds"):
            if tn in fields_set:
                setattr(item.track, tn, getattr(payload, tn))
                changed.append(tn)

    record_audit(
        session,
        actor_id=actor.id,
        action="item.metadata.update",
        target_type="item",
        target_id=item.id,
        details={"fields": sorted(set(changed))},
    )
    await session.commit()
    session.expire_all()
    refreshed = await _load_editable_item(session, item_id)
    assert refreshed is not None
    return _to_editable_response(refreshed)


@router.post("/admin/items/{item_id}/images", response_model=EditableImage)
async def upload_item_image(
    item_id: str,
    request: Request,
    actor: RequireAdmin,
    session: SessionDep,
    pipeline: ImagePipelineDep,
    settings: SettingsDep,
    kind: Annotated[ArtworkKind, Query()] = "poster",
) -> EditableImage:
    """Upload a replacement primary artwork image (raw JPEG, PNG, or WebP body)."""
    item = await session.get(MediaItem, item_id)
    if item is None:
        raise NotFoundError("Item not found", code="item_not_found")

    raw_ct = (request.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
    if raw_ct not in _ALLOWED_UPLOAD_MIME_TYPES:
        raise ValidationError(
            "Unsupported image type; expected image/jpeg, image/png, or image/webp",
            code="unsupported_image_type",
        )
    mime_type = "image/jpeg" if raw_ct == "image/jpg" else raw_ct

    limit = settings.image_max_download_bytes
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > limit:
            raise ValidationError(
                f"Image exceeds maximum allowed size of {limit} bytes",
                code="image_too_large",
            )
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise ValidationError("Image payload is empty", code="empty_image")

    try:
        stored = await pipeline.store_image(
            item_id,
            "manual",
            ProviderImage(kind=kind, data=data, mime_type=mime_type, is_primary=True),
        )
    except Exception as exc:  # noqa: BLE001 - reject invalid/corrupt uploads cleanly
        logger.warning(
            "manual image upload failed",
            extra={"item_id": item_id, "kind": kind, "error": type(exc).__name__},
        )
        raise ValidationError("Uploaded file is not a valid image", code="invalid_image") from None

    if stored is None:
        raise ValidationError("Unable to store uploaded image", code="invalid_image")

    record_audit(
        session,
        actor_id=actor.id,
        action="item.image.upload",
        target_type="item",
        target_id=item_id,
        details={"kind": kind, "image_id": stored.id},
    )
    await session.commit()
    return EditableImage(
        id=stored.id,
        kind=stored.kind,
        is_primary=True,
        provider="manual",
        width=stored.width,
        height=stored.height,
        url=f"/api/v1/images/{stored.id}",
    )
