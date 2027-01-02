"""Serve cached artwork originals as on-demand variants."""

import asyncio
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse
from sqlalchemy import select

from app.core.deps import (
    ImagePipelineDep,
    ViewerDep,
    user_can_access_library,
)
from app.core.errors import NotFoundError
from app.db.models import Image as ImageModel
from app.db.models import ItemPerson, LibraryPath, MediaItem
from app.db.session import SessionDep
from app.services.libraries import path_is_within_roots
from app.services.media.availability import is_visible
from app.services.ratings import is_rating_permitted

router = APIRouter(prefix="/images", tags=["images"])

_MEDIA_TYPES = {
    "webp": "image/webp",
    "jpeg": "image/jpeg",
    "png": "image/png",
}


@router.get(
    "/{image_id}",
    response_class=FileResponse,
    responses={
        200: {
            "description": "Artwork image variant",
            "content": {
                "image/webp": {"schema": {"type": "string", "format": "binary"}},
                "image/jpeg": {"schema": {"type": "string", "format": "binary"}},
                "image/png": {"schema": {"type": "string", "format": "binary"}},
            },
        }
    },
)
async def get_image(
    image_id: str,
    viewer: ViewerDep,
    pipeline: ImagePipelineDep,
    session: SessionDep,
    width: Annotated[int, Query(ge=16, le=4096)] = 400,
    image_format: Annotated[Literal["webp", "jpeg", "png"], Query(alias="format")] = "webp",
) -> FileResponse:
    """Return a resized artwork variant, authenticating by header or media token."""
    image = await session.get(ImageModel, image_id)
    if image is None:
        raise NotFoundError("Artwork not found", code="image_not_found")

    allowed_roots: list[str]
    if image.item_id is not None:
        if viewer.item_id is not None and viewer.item_id != image.item_id:
            raise NotFoundError("Artwork not found", code="image_not_found")
        item = await session.get(MediaItem, image.item_id)
        if (
            item is None
            or not await user_can_access_library(session, viewer.user, item.library_id)
            or not is_rating_permitted(item.content_rating, viewer.user.max_rating)
        ):
            raise NotFoundError("Artwork not found", code="image_not_found")
        roots = list(
            await session.scalars(
                select(LibraryPath.path).where(LibraryPath.library_id == item.library_id)
            )
        )
        allowed_roots = [str(pipeline.images_dir), *roots]
    elif image.person_id is not None:
        stmt = (
            select(MediaItem)
            .join(ItemPerson, ItemPerson.item_id == MediaItem.id)
            .where(ItemPerson.person_id == image.person_id, is_visible())
        )
        if viewer.item_id is not None:
            stmt = stmt.where(MediaItem.id == viewer.item_id)
        linked_items = list(await session.scalars(stmt))
        accessible = False
        for linked in linked_items:
            if await user_can_access_library(
                session, viewer.user, linked.library_id
            ) and is_rating_permitted(linked.content_rating, viewer.user.max_rating):
                accessible = True
                break
        if not accessible:
            raise NotFoundError("Artwork not found", code="image_not_found")
        allowed_roots = [str(pipeline.images_dir)]
    else:
        raise NotFoundError("Artwork not found", code="image_not_found")

    original = Path(image.local_path)
    if not await asyncio.to_thread(original.is_file):
        raise NotFoundError("Artwork not found", code="image_not_found")
    if not await asyncio.to_thread(path_is_within_roots, original, allowed_roots):
        raise NotFoundError("Artwork not found", code="image_not_found")

    variant = await pipeline.ensure_variant(
        image.id, image.local_path, width=width, image_format=image_format
    )
    return FileResponse(
        variant,
        media_type=_MEDIA_TYPES[image_format],
        headers={
            "Cache-Control": "private, max-age=86400, immutable",
            "X-Content-Type-Options": "nosniff",
        },
    )
