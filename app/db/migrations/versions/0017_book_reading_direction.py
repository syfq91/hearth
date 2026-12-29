"""add reading_direction to books

Store optional reading direction (``ltr`` or ``rtl``) parsed from
ComicInfo.xml ``<Manga>`` tags so clients can display comics/manga in
the intended page order.

Revision ID: 0017_book_reading_direction
Revises: 0016_drop_user_item_rating
Create Date: 2026-12-29 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017_book_reading_direction"
down_revision: str | None = "0016_drop_user_item_rating"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("books", schema=None) as batch_op:
        batch_op.add_column(sa.Column("reading_direction", sa.String(length=8), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("books", schema=None) as batch_op:
        batch_op.drop_column("reading_direction")
