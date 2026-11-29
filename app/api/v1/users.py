"""Administrator user management."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import UserResponse
from app.api.v1.home import _restrict_to_accessible_libraries
from app.api.v1.items import ItemPage, card_load_options, item_summary
from app.core.deps import RequireAdmin, RequireUser, SettingsDep
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.passwords import hash_password_async, validate_password, validate_username
from app.db.models import Library, LibraryAccess, MediaItem, RefreshToken, User, UserItemState
from app.db.session import SessionDep
from app.services.audit import record_audit
from app.services.media.availability import is_visible
from app.services.transcode.session import get_session_manager

router = APIRouter(prefix="/users", tags=["users"])

Role = Literal["admin", "user"]
SubtitleMode = Literal["always", "never", "smart"]
AutoPlayNext = Literal["yes", "no", "prompt"]


class UserCreate(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=1024)
    role: Role = "user"
    max_bitrate: int | None = Field(default=None, ge=1)
    allow_transcode: bool = True
    max_rating: str | None = Field(default=None, max_length=16)
    preferred_audio_language: str | None = Field(default=None, max_length=16)
    preferred_subtitle_language: str | None = Field(default=None, max_length=16)
    subtitle_mode: SubtitleMode = "smart"
    auto_play_next: AutoPlayNext = "prompt"
    library_ids: list[str] = Field(default_factory=list)


class UserUpdate(BaseModel):
    username: str | None = Field(default=None, min_length=1, max_length=64)
    role: Role | None = None
    disabled: bool | None = None
    max_bitrate: int | None = Field(default=None, ge=1)
    allow_transcode: bool | None = None
    max_rating: str | None = Field(default=None, max_length=16)
    preferred_audio_language: str | None = Field(default=None, max_length=16)
    preferred_subtitle_language: str | None = Field(default=None, max_length=16)
    subtitle_mode: SubtitleMode | None = None
    auto_play_next: AutoPlayNext | None = None
    library_ids: list[str] | None = None


class PasswordReset(BaseModel):
    password: str = Field(min_length=1, max_length=1024)


class ListenBrainzStatus(BaseModel):
    configured: bool


class ListenBrainzTokenRequest(BaseModel):
    token: str = Field(min_length=1, max_length=255)


class UserPreferencesResponse(BaseModel):
    preferred_audio_language: str | None = None
    preferred_subtitle_language: str | None = None
    subtitle_mode: str = "smart"
    auto_play_next: str = "prompt"


class UserPreferencesUpdate(BaseModel):
    preferred_audio_language: str | None = Field(default=None, max_length=16)
    preferred_subtitle_language: str | None = Field(default=None, max_length=16)
    subtitle_mode: SubtitleMode | None = None
    auto_play_next: AutoPlayNext | None = None


class UserDetail(BaseModel):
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
    updated_at: datetime
    library_ids: list[str]
    listenbrainz_configured: bool = False


async def _grants_by_user(session: AsyncSession, user_id: str) -> list[str]:
    rows = await session.scalars(
        select(LibraryAccess.library_id)
        .where(LibraryAccess.user_id == user_id)
        .order_by(LibraryAccess.library_id)
    )
    return list(rows)


async def _detail(session: AsyncSession, user: User) -> UserDetail:
    return UserDetail(
        id=user.id,
        username=user.username,
        role=user.role,
        disabled=user.disabled,
        max_bitrate=user.max_bitrate,
        allow_transcode=user.allow_transcode,
        max_rating=user.max_rating,
        preferred_audio_language=user.preferred_audio_language,
        preferred_subtitle_language=user.preferred_subtitle_language,
        subtitle_mode=user.subtitle_mode,
        auto_play_next=user.auto_play_next,
        created_at=user.created_at,
        updated_at=user.updated_at,
        library_ids=await _grants_by_user(session, user.id),
        listenbrainz_configured=bool(user.listenbrainz_token),
    )


async def _load_user(session: AsyncSession, user_id: str) -> User:
    user = await session.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found", code="user_not_found")
    return user


async def _validate_library_ids(session: AsyncSession, library_ids: list[str]) -> list[str]:
    unique = list(dict.fromkeys(library_ids))
    if not unique:
        return []
    found = set((await session.scalars(select(Library.id).where(Library.id.in_(unique)))).all())
    missing = [library_id for library_id in unique if library_id not in found]
    if missing:
        raise NotFoundError(
            "One or more libraries do not exist",
            code="library_not_found",
            details={"missing": missing},
        )
    return unique


async def _replace_grants(session: AsyncSession, user_id: str, library_ids: list[str]) -> None:
    await session.execute(delete(LibraryAccess).where(LibraryAccess.user_id == user_id))
    for library_id in library_ids:
        session.add(LibraryAccess(library_id=library_id, user_id=user_id))


async def _enabled_user_count(session: AsyncSession) -> int:
    return int(
        await session.scalar(select(func.count()).select_from(User).where(User.disabled.is_(False)))
        or 0
    )


async def _enabled_admin_count(session: AsyncSession) -> int:
    return int(
        await session.scalar(
            select(func.count())
            .select_from(User)
            .where(User.role == "admin", User.disabled.is_(False))
        )
        or 0
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreate,
    actor: RequireAdmin,
    session: SessionDep,
    settings: SettingsDep,
) -> UserDetail:
    """Create an account with options and optional library grants."""
    username = validate_username(payload.username)
    validate_password(payload.password, settings)
    library_ids = await _validate_library_ids(session, payload.library_ids)

    existing = await session.scalar(select(User.id).where(User.username == username))
    if existing is not None:
        raise ConflictError("Username is already taken", code="username_taken")

    if await _enabled_user_count(session) >= settings.max_enabled_users:
        raise ConflictError(
            f"At most {settings.max_enabled_users} enabled users are allowed",
            code="user_limit_reached",
        )

    user = User(
        username=username,
        password_hash=await hash_password_async(payload.password),
        role=payload.role,
        max_bitrate=payload.max_bitrate,
        allow_transcode=payload.allow_transcode,
        max_rating=payload.max_rating,
        preferred_audio_language=payload.preferred_audio_language,
        preferred_subtitle_language=payload.preferred_subtitle_language,
        subtitle_mode=payload.subtitle_mode,
        auto_play_next=payload.auto_play_next,
    )
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise ConflictError("Username is already taken", code="username_taken") from exc

    await _replace_grants(session, user.id, library_ids)
    record_audit(
        session,
        actor_id=actor.id,
        action="user.create",
        target_type="user",
        target_id=user.id,
        details={"username": user.username, "role": user.role},
    )
    await session.commit()
    return await _detail(session, user)


@router.get("")
async def list_users(_actor: RequireAdmin, session: SessionDep) -> list[UserDetail]:
    """List all accounts."""
    users = (await session.scalars(select(User).order_by(User.username))).all()
    return [await _detail(session, user) for user in users]


@router.get("/me/listenbrainz")
async def get_my_listenbrainz(user: RequireUser) -> ListenBrainzStatus:
    """Return whether the current user has configured a ListenBrainz token."""
    return ListenBrainzStatus(configured=bool(user.listenbrainz_token))


@router.put("/me/listenbrainz")
async def set_my_listenbrainz(
    body: ListenBrainzTokenRequest,
    user: RequireUser,
    session: SessionDep,
) -> ListenBrainzStatus:
    """Configure or update the current user's ListenBrainz user token."""
    db_user = await session.get(User, user.id)
    if db_user is not None:
        db_user.listenbrainz_token = body.token.strip()
        await session.commit()
    return ListenBrainzStatus(configured=True)


@router.delete("/me/listenbrainz", status_code=status.HTTP_204_NO_CONTENT)
async def delete_my_listenbrainz(
    user: RequireUser,
    session: SessionDep,
) -> None:
    """Remove the current user's ListenBrainz token."""
    db_user = await session.get(User, user.id)
    if db_user is not None:
        db_user.listenbrainz_token = None
        await session.commit()


@router.get("/me/preferences")
async def get_my_preferences(user: RequireUser) -> UserPreferencesResponse:
    """Return the current user's playback preferences."""
    return UserPreferencesResponse(
        preferred_audio_language=user.preferred_audio_language,
        preferred_subtitle_language=user.preferred_subtitle_language,
        subtitle_mode=user.subtitle_mode,
        auto_play_next=user.auto_play_next,
    )


@router.get("/me/history")
async def get_my_history(
    user: RequireUser,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ItemPage:
    """List the current user's played items, most recently active first.

    History is derived from ``user_item_state``. It records the latest state
    and a play count, not an immutable log of every play event.
    """
    query = (
        select(MediaItem, UserItemState)
        .join(UserItemState, UserItemState.item_id == MediaItem.id)
        .where(
            UserItemState.user_id == user.id,
            or_(
                UserItemState.played.is_(True),
                UserItemState.play_count > 0,
                UserItemState.last_played_at.is_not(None),
            ),
            is_visible(),
        )
    )
    query = _restrict_to_accessible_libraries(query, user)
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    rows = (
        await session.execute(
            query.order_by(
                UserItemState.last_played_at.desc(),
                UserItemState.updated_at.desc(),
                MediaItem.id.desc(),
            )
            .options(*card_load_options())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return ItemPage(
        items=[item_summary(item, state) for item, state in rows],
        total=total or 0,
        has_more=offset + len(rows) < (total or 0),
    )


@router.patch("/me/preferences")
async def update_my_preferences(
    payload: UserPreferencesUpdate,
    user: RequireUser,
    session: SessionDep,
) -> UserResponse:
    """Update current user's preferences."""
    db_user = await session.get(User, user.id)
    if db_user is None:
        raise NotFoundError("User not found", code="user_not_found")
    changes = payload.model_fields_set
    if "preferred_audio_language" in changes:
        val = payload.preferred_audio_language.strip() if payload.preferred_audio_language else None
        db_user.preferred_audio_language = val or None
    if "preferred_subtitle_language" in changes:
        sub_val = (
            payload.preferred_subtitle_language.strip()
            if payload.preferred_subtitle_language
            else None
        )
        db_user.preferred_subtitle_language = sub_val or None
    if payload.subtitle_mode is not None:
        db_user.subtitle_mode = payload.subtitle_mode
    if payload.auto_play_next is not None:
        db_user.auto_play_next = payload.auto_play_next
    await session.commit()
    await session.refresh(db_user)
    return UserResponse.model_validate(db_user)


@router.get("/{user_id}")
async def get_user(user_id: str, _actor: RequireAdmin, session: SessionDep) -> UserDetail:
    """Return one account."""
    return await _detail(session, await _load_user(session, user_id))


@router.patch("/{user_id}")
async def update_user(
    user_id: str,
    payload: UserUpdate,
    actor: RequireAdmin,
    session: SessionDep,
    settings: SettingsDep,
) -> UserDetail:
    """Edit username, role, options, enabled state and library grants."""
    user = await _load_user(session, user_id)
    changes = payload.model_fields_set
    was_disabled = user.disabled

    if "username" in changes and payload.username is not None:
        username = validate_username(payload.username)
        clash = await session.scalar(
            select(User.id).where(User.username == username, User.id != user.id)
        )
        if clash is not None:
            raise ConflictError("Username is already taken", code="username_taken")
        user.username = username

    removing_admin = user.role == "admin" and (payload.role == "user" or payload.disabled is True)
    if removing_admin and user.id == actor.id:
        raise ForbiddenError(
            "Administrators cannot disable or demote their own account",
            code="cannot_modify_self",
        )
    if removing_admin and await _enabled_admin_count(session) <= 1:
        raise ConflictError(
            "At least one enabled administrator is required",
            code="last_admin",
        )

    if payload.disabled is not None:
        if payload.disabled and not was_disabled:
            # Invalidate access tokens after re-enabling and kill refresh tokens.
            user.token_version += 1
            await session.execute(
                update(RefreshToken)
                .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
                .values(revoked_at=datetime.now(UTC), revoked_reason="account_disabled")
            )
            await get_session_manager(settings).stop_user_sessions(user.id)
        if (
            not payload.disabled
            and was_disabled
            and (await _enabled_user_count(session) >= settings.max_enabled_users)
        ):
            raise ConflictError(
                f"At most {settings.max_enabled_users} enabled users are allowed",
                code="user_limit_reached",
            )
        user.disabled = payload.disabled

    if payload.role is not None:
        user.role = payload.role
    if "max_bitrate" in changes:
        user.max_bitrate = payload.max_bitrate
    if payload.allow_transcode is not None:
        user.allow_transcode = payload.allow_transcode
    if "max_rating" in changes:
        user.max_rating = payload.max_rating
    if "preferred_audio_language" in changes:
        user.preferred_audio_language = payload.preferred_audio_language
    if "preferred_subtitle_language" in changes:
        user.preferred_subtitle_language = payload.preferred_subtitle_language
    if payload.subtitle_mode is not None:
        user.subtitle_mode = payload.subtitle_mode
    if payload.auto_play_next is not None:
        user.auto_play_next = payload.auto_play_next

    if payload.library_ids is not None:
        library_ids = await _validate_library_ids(session, payload.library_ids)
        await _replace_grants(session, user.id, library_ids)

    record_audit(
        session,
        actor_id=actor.id,
        action="user.update",
        target_type="user",
        target_id=user.id,
        details={"fields": sorted(changes)},
    )
    await session.commit()
    return await _detail(session, user)


@router.post("/{user_id}/password")
async def reset_password(
    user_id: str,
    payload: PasswordReset,
    actor: RequireAdmin,
    session: SessionDep,
    settings: SettingsDep,
) -> UserDetail:
    """Reset a password and revoke every existing session for that account."""
    user = await _load_user(session, user_id)
    validate_password(payload.password, settings)

    user.password_hash = await hash_password_async(payload.password)
    user.token_version += 1
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC), revoked_reason="password_reset")
    )
    record_audit(
        session,
        actor_id=actor.id,
        action="user.password_reset",
        target_type="user",
        target_id=user.id,
        details={"username": user.username},
    )
    await session.commit()
    return await _detail(session, user)
