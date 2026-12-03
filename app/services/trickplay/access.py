"""Scope checks shared by trickplay sprite serving."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Viewer, user_can_access_library
from app.core.errors import NotFoundError
from app.db.models import Episode, LibraryPath, MediaFile, MediaItem, Track
from app.services.libraries import path_is_within_roots
from app.services.ratings import is_rating_permitted


async def load_accessible_file(session: AsyncSession, viewer: Viewer, file_id: str) -> MediaFile:
    """Load a registered file the viewer may see, or raise 404."""
    res = (
        await session.execute(
            select(MediaFile, MediaItem)
            .outerjoin(MediaItem, MediaItem.id == MediaFile.item_id)
            .where(MediaFile.id == file_id)
        )
    ).first()
    if res is None:
        raise NotFoundError("Media file not found", code="file_not_found")
    media_file, item = res
    if media_file.missing_since is not None:
        raise NotFoundError("Media file not found", code="file_not_found")

    if viewer.item_id is not None and viewer.item_id != media_file.item_id:
        is_episode_file = await session.scalar(
            select(func.count(Episode.item_id)).where(
                Episode.item_id == viewer.item_id,
                Episode.file_id == media_file.id,
            )
        )
        is_track_file = await session.scalar(
            select(func.count(Track.item_id)).where(
                Track.item_id == viewer.item_id,
                Track.file_id == media_file.id,
            )
        )
        if not is_episode_file and not is_track_file:
            raise NotFoundError("Media file not found", code="file_not_found")

    if (
        item is None
        or not await user_can_access_library(session, viewer.user, item.library_id)
        or not is_rating_permitted(item.content_rating, viewer.user.max_rating)
    ):
        raise NotFoundError("Media file not found", code="file_not_found")

    roots = list(
        await session.scalars(
            select(LibraryPath.path).where(LibraryPath.library_id == item.library_id)
        )
    )
    if not path_is_within_roots(Path(media_file.path), roots):
        raise NotFoundError("Media file not found", code="file_not_found")
    return media_file
