"""add volume, issue_count, and comic_pages to books

Store optional ComicInfo.xml v2.1 fields on books: ``volume``,
``issue_count`` (ComicInfo ``<Count>``), and ``comic_pages`` (JSON list
of page metadata from ``<Pages><Page .../></Pages>``) so the comic
reader can honor declared double-page spreads, deleted pages, and
bookmarks.

Revision ID: 0018_comic_info_fields
Revises: 0017_book_reading_direction
Create Date: 2026-12-30 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018_comic_info_fields"
down_revision: str | None = "0017_book_reading_direction"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("books", schema=None) as batch_op:
        batch_op.add_column(sa.Column("volume", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("issue_count", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("comic_pages", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("books", schema=None) as batch_op:
        batch_op.drop_column("comic_pages")
        batch_op.drop_column("issue_count")
        batch_op.drop_column("volume")
