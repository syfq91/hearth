"""scope book_series to library_id

Add ``library_id`` to ``book_series`` so series names in different book
libraries (for example Manga and Novels) do not collide and merge unrelated
entries. Existing series spanning multiple libraries are split into one row
per library while keeping the original ID on the library with the most books.

Revision ID: 0019_scope_book_series_by_library
Revises: 0018_comic_info_fields
Create Date: 2026-12-31 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core.ids import new_id

revision: str = "0019_scope_book_series_by_library"
down_revision: str | None = "0018_comic_info_fields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("book_series", schema=None) as batch_op:
        batch_op.add_column(sa.Column("library_id", sa.String(length=36), nullable=True))

    conn = op.get_bind()
    series_rows = conn.execute(sa.text("SELECT id, name FROM book_series")).fetchall()

    for series_id, series_name in series_rows:
        lib_counts = conn.execute(
            sa.text(
                """
                SELECT m.library_id, COUNT(*) AS cnt
                FROM books b
                JOIN media_items m ON m.id = b.item_id
                WHERE b.series_id = :series_id
                GROUP BY m.library_id
                ORDER BY cnt DESC, m.library_id ASC
                """
            ),
            {"series_id": series_id},
        ).fetchall()

        if not lib_counts:
            conn.execute(
                sa.text("DELETE FROM book_series WHERE id = :series_id"),
                {"series_id": series_id},
            )
            continue

        primary_lib_id = lib_counts[0][0]
        conn.execute(
            sa.text("UPDATE book_series SET library_id = :library_id WHERE id = :series_id"),
            {"library_id": primary_lib_id, "series_id": series_id},
        )

        for other_lib_id, _cnt in lib_counts[1:]:
            split_id = new_id()
            conn.execute(
                sa.text(
                    "INSERT INTO book_series (id, name, library_id) "
                    "VALUES (:id, :name, :library_id)"
                ),
                {"id": split_id, "name": series_name, "library_id": other_lib_id},
            )
            conn.execute(
                sa.text(
                    """
                    UPDATE books
                    SET series_id = :new_series_id
                    WHERE series_id = :old_series_id
                      AND item_id IN (
                          SELECT id FROM media_items WHERE library_id = :library_id
                      )
                    """
                ),
                {
                    "new_series_id": split_id,
                    "old_series_id": series_id,
                    "library_id": other_lib_id,
                },
            )

    with op.batch_alter_table("book_series", schema=None) as batch_op:
        batch_op.alter_column(
            "library_id",
            existing_type=sa.String(length=36),
            nullable=False,
        )
        batch_op.create_foreign_key(
            op.f("fk_book_series_library_id_libraries"),
            "libraries",
            ["library_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch_op.create_index(
            op.f("ix_book_series_library_id"),
            ["library_id"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("book_series", schema=None) as batch_op:
        batch_op.drop_index(op.f("ix_book_series_library_id"))
        batch_op.drop_constraint(
            op.f("fk_book_series_library_id_libraries"),
            type_="foreignkey",
        )
        batch_op.drop_column("library_id")
