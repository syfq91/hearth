"""Serve cached trickplay sprite sheets through scoped media tokens."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Query
from fastapi.responses import Response

from app.core.deps import SettingsDep, ViewerDep
from app.core.errors import NotFoundError
from app.db.session import SessionDep
from app.services.trickplay.access import load_accessible_file
from app.services.trickplay.sprites import is_within, sprite_dir

router = APIRouter(tags=["trickplay"])


@router.get(
    "/trickplay/{file_id}/sprite.jpg",
    response_class=Response,
    responses={
        200: {
            "description": "JPEG sprite sheet",
            "content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
async def trickplay_sprite(
    file_id: str,
    viewer: ViewerDep,
    settings: SettingsDep,
    session: SessionDep,
    interval: int = Query(default=10, ge=1, le=120),
) -> Response:
    """Return a generated sprite for a registered, accessible media file.

    A media token works here, but it is still scoped to the user and item and
    the file must be registered inside a library root. The sprite path is
    derived from the database, never from the URL.
    """
    if not settings.trickplay_enabled or interval != settings.trickplay_interval_seconds:
        raise NotFoundError("Trickplay sprite not found", code="trickplay_not_found")

    media_file = await load_accessible_file(session, viewer, file_id)
    sprite_root = settings.transcode_dir / "trickplay"
    target = sprite_dir(settings.transcode_dir, file_id, media_file.partial_hash, interval)
    if not is_within(sprite_root, target):
        raise NotFoundError("Trickplay sprite not found", code="trickplay_not_found")

    sprite = target / "sprite.jpg"
    try:
        content = await asyncio.to_thread(sprite.read_bytes)
    except OSError:
        raise NotFoundError("Trickplay sprite not found", code="trickplay_not_found") from None
    return Response(
        content=content,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "private, max-age=3600",
            "X-Content-Type-Options": "nosniff",
        },
    )
