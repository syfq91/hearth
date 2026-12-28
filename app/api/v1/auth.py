"""Authentication endpoints: first-run setup, login, refresh, logout and me."""

import asyncio
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any, cast

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.deps import (
    CurrentUser,
    KeysDep,
    LoginLimiterDep,
    SettingsDep,
    client_ip,
)
from app.core.errors import (
    ConflictError,
    ForbiddenError,
    RateLimitError,
    UnauthorizedError,
)
from app.core.ids import uuid7
from app.core.passwords import (
    hash_password,
    hash_password_async,
    needs_rehash,
    validate_password,
    validate_username,
    verify_password_async,
)
from app.core.secrets import Keys
from app.core.tokens import (
    create_access_token,
    create_media_token,
    generate_refresh_token,
    hash_refresh_token,
    refresh_expiry,
)
from app.db.models import RefreshToken, User
from app.db.session import SessionDep
from app.services.audit import record_audit

router = APIRouter(prefix="/auth", tags=["auth"])
_setup_lock = asyncio.Lock()


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=1024)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=256)


class TokenPair(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_token: str
    refresh_expires_in: int


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    username: str
    role: str
    disabled: bool
    max_bitrate: int | None
    allow_transcode: bool
    max_rating: str | None
    preferred_audio_language: str | None = None
    preferred_subtitle_language: str | None = None
    subtitle_mode: str = "smart"
    auto_play_next: str = "prompt"
    created_at: datetime


class MediaTokenRequest(BaseModel):
    item_id: str | None = Field(default=None, max_length=36)


class MediaTokenResponse(BaseModel):
    token: str
    expires_at: datetime
    expires_in: int
    item_id: str | None


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    """A real hash used to equalize timing when the username is unknown."""
    return hash_password("hearth-timing-equalization-placeholder")


def _issue_pair(
    session: AsyncSession,
    user: User,
    *,
    settings: Settings,
    keys: Keys,
    user_agent: str | None,
    family_id: str | None = None,
) -> tuple[TokenPair, RefreshToken]:
    """Create a refresh-token row and a fresh access token."""
    raw_refresh = generate_refresh_token()
    row = RefreshToken(
        user_id=user.id,
        family_id=family_id or uuid7(),
        token_hash=hash_refresh_token(raw_refresh),
        expires_at=refresh_expiry(settings),
        user_agent=user_agent[:255] if user_agent else None,
    )
    session.add(row)
    access_token, _expires_at = create_access_token(
        user_id=user.id,
        role=user.role,
        token_version=user.token_version,
        settings=settings,
        key=keys.jwt,
    )
    pair = TokenPair(
        access_token=access_token,
        expires_in=settings.access_token_minutes * 60,
        refresh_token=raw_refresh,
        refresh_expires_in=settings.refresh_token_days * 24 * 60 * 60,
    )
    return pair, row


async def _revoke_family(
    session: AsyncSession, family_id: str, *, reason: str, now: datetime
) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now, revoked_reason=reason)
    )


class SetupStatusResponse(BaseModel):
    """Public status of initial server setup."""

    has_admin: bool
    setup_required: bool


@router.get("/setup", response_model=SetupStatusResponse)
async def get_setup_status(session: SessionDep) -> SetupStatusResponse:
    """Return whether the server has at least one admin account created."""
    admin_count = await session.scalar(
        select(func.count()).select_from(User).where(User.role == "admin")
    )
    has_admin = bool(admin_count and admin_count > 0)
    return SetupStatusResponse(
        has_admin=has_admin,
        setup_required=not has_admin,
    )


@router.post("/setup", status_code=status.HTTP_201_CREATED)
async def setup(
    payload: Credentials,
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    keys: KeysDep,
) -> TokenPair:
    """Create the first administrator. Only allowed while no accounts exist."""
    async with _setup_lock:
        user_count = await session.scalar(select(func.count()).select_from(User))
        if user_count:
            raise ConflictError(
                "Initial setup has already been completed",
                code="setup_complete",
            )

        username = validate_username(payload.username)
        validate_password(payload.password, settings)

        user = User(
            username=username,
            password_hash=await hash_password_async(payload.password),
            role="admin",
        )
        session.add(user)
        await session.flush()
        record_audit(
            session,
            actor_id=user.id,
            action="auth.setup",
            target_type="user",
            target_id=user.id,
            details={"username": username},
        )
        pair, _row = _issue_pair(
            session,
            user,
            settings=settings,
            keys=keys,
            user_agent=request.headers.get("user-agent"),
        )
        await session.commit()
        return pair


@router.post("/login")
async def login(
    payload: Credentials,
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    keys: KeysDep,
    limiter: LoginLimiterDep,
) -> TokenPair:
    """Authenticate with username and password and issue a token pair."""
    username = payload.username.strip().lower()
    ip_key = f"ip:{client_ip(request, settings)}"
    user_key = f"user:{username}"
    retry_after = max(limiter.retry_after(ip_key), limiter.retry_after(user_key))
    if retry_after > 0:
        raise RateLimitError(retry_after)

    user = await session.scalar(select(User).where(User.username == username))
    if user is None:
        # Verify against a real hash so unknown usernames are not cheaper. The
        # cached placeholder itself is created in a worker on first use too.
        dummy_hash = await asyncio.to_thread(_dummy_hash)
        await verify_password_async(dummy_hash, payload.password)
        limiter.hit(ip_key)
        limiter.hit(user_key)
        raise UnauthorizedError("Invalid username or password", code="invalid_credentials")
    if not await verify_password_async(user.password_hash, payload.password):
        limiter.hit(ip_key)
        limiter.hit(user_key)
        raise UnauthorizedError("Invalid username or password", code="invalid_credentials")
    if user.disabled:
        limiter.hit(ip_key)
        limiter.hit(user_key)
        raise ForbiddenError("Account is disabled", code="account_disabled")

    limiter.reset(user_key)
    user.last_login_at = datetime.now(UTC)
    # Transparent parameter upgrade: a successful verification is the only
    # moment the plaintext is available, so rehash stale hashes here.
    if needs_rehash(user.password_hash):
        user.password_hash = await hash_password_async(payload.password)
    pair, _row = _issue_pair(
        session,
        user,
        settings=settings,
        keys=keys,
        user_agent=request.headers.get("user-agent"),
    )
    await session.commit()
    return pair


@router.post("/refresh")
async def refresh(
    payload: RefreshRequest,
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    keys: KeysDep,
) -> TokenPair:
    """Rotate a refresh token.

    Presenting an already-revoked token is treated as theft: every live token
    in that family is revoked before returning 401.
    """
    now = datetime.now(UTC)
    token_hash = hash_refresh_token(payload.refresh_token)
    row = await session.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if row is None:
        raise UnauthorizedError("Invalid refresh token", code="invalid_refresh_token")

    if row.revoked_at is not None:
        await _revoke_family(session, row.family_id, reason="reuse_detected", now=now)
        await session.commit()
        raise UnauthorizedError(
            "Refresh token reuse detected; all sessions revoked",
            code="refresh_token_reuse",
        )

    if row.expires_at <= now:
        row.revoked_at = now
        row.revoked_reason = "expired"
        await session.commit()
        raise UnauthorizedError("Refresh token expired", code="invalid_refresh_token")

    user = await session.get(User, row.user_id)
    if user is None or user.disabled:
        await _revoke_family(session, row.family_id, reason="account_disabled", now=now)
        await session.commit()
        raise UnauthorizedError("Account is unavailable", code="account_disabled")

    # Conditional update closes the race where two refreshes present the same
    # token concurrently; exactly one can win.
    result = cast(
        CursorResult[Any],
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.id == row.id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now, revoked_reason="rotated")
        ),
    )
    if result.rowcount != 1:
        await _revoke_family(session, row.family_id, reason="reuse_detected", now=now)
        await session.commit()
        raise UnauthorizedError(
            "Refresh token reuse detected; all sessions revoked",
            code="refresh_token_reuse",
        )

    pair, _new_row = _issue_pair(
        session,
        user,
        settings=settings,
        keys=keys,
        user_agent=request.headers.get("user-agent"),
        family_id=row.family_id,
    )
    await session.commit()
    return pair


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    payload: RefreshRequest,
    user: CurrentUser,
    session: SessionDep,
) -> Response:
    """Revoke the presented refresh-token family for the current user."""
    token_hash = hash_refresh_token(payload.refresh_token)
    row = await session.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if row is not None and row.user_id == user.id:
        await _revoke_family(session, row.family_id, reason="logout", now=datetime.now(UTC))
        await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me")
async def me(user: CurrentUser) -> UserResponse:
    """Return the authenticated account."""
    return UserResponse.model_validate(user)


@router.post("/media-tokens", status_code=status.HTTP_201_CREATED)
async def mint_media_token(
    payload: MediaTokenRequest,
    user: CurrentUser,
    settings: SettingsDep,
    keys: KeysDep,
) -> MediaTokenResponse:
    """Mint a short-lived token for URL-based media elements.

    These tokens are scoped to the current user, optionally to a single item,
    and are separate from access tokens so a URL cannot be used to call the
    management API.
    """
    token, expires_at = create_media_token(
        user_id=user.id,
        token_version=user.token_version,
        settings=settings,
        key=keys.media,
        item_id=payload.item_id,
    )
    return MediaTokenResponse(
        token=token,
        expires_at=expires_at,
        expires_in=settings.media_token_seconds,
        item_id=payload.item_id,
    )
