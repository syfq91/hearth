"""Administrator metadata search and manual matching endpoints."""

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.deps import PluginManagerDep, RequireAdmin, SessionmakerDep, SettingsDep
from app.core.errors import BadGatewayError, NotFoundError, ValidationError
from app.db.models import MediaItem
from app.db.session import SessionDep
from app.services.audit import record_audit
from app.services.metadata.base import ProviderError, ProviderRateLimited, SearchResult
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
