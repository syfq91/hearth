"""Genre association writes shared by the scanner and the metadata matcher."""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import new_id
from app.db.models import Genre, ItemGenre


async def replace_item_genres(session: AsyncSession, item_id: str, names: Iterable[str]) -> None:
    """Replace every genre association for ``item_id`` with ``names``.

    Names are matched case-insensitively against the shared ``genres`` table so
    the same genre is never stored twice with different casing. Rows must be
    flushed before the association inserts because SQLite enforces the foreign
    key immediately.
    """
    await session.execute(delete(ItemGenre).where(ItemGenre.item_id == item_id))
    chosen: list[Genre] = []
    existing: dict[str, Genre] | None = None
    for raw_name in dict.fromkeys(names):
        name = raw_name.strip()
        if not name:
            continue
        if existing is None:
            existing = {
                genre.name.casefold(): genre for genre in await session.scalars(select(Genre))
            }
        genre = existing.get(name.casefold())
        if genre is None:
            genre = Genre(id=new_id(), name=name)
            session.add(genre)
            existing[name.casefold()] = genre
        chosen.append(genre)
    if not chosen:
        return
    await session.flush()
    for genre in chosen:
        session.add(ItemGenre(item_id=item_id, genre_id=genre.id))
