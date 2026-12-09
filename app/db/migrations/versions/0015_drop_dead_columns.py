"""drop one-sided dead columns

``libraries.last_scan_status``/``last_scan_error``/``last_scan_stats`` were
written on every scan but never exposed by any API or UI,
``authors.openlibrary_id`` was never written or read, and
``authors.overview`` / ``book_series.description`` were returned by the
books API but never populated (always null). Scan outcomes already travel
in the durable job result and returned ``ScanStats``.

Revision ID: 0015_drop_dead_columns
Revises: 0014_query_indexes
Create Date: 2026-12-09 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015_drop_dead_columns"
down_revision: str | None = "0014_query_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("libraries", schema=None) as batch_op:
        batch_op.drop_column("last_scan_status")
        batch_op.drop_column("last_scan_error")
        batch_op.drop_column("last_scan_stats")
    with op.batch_alter_table("authors", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_authors_openlibrary_id"))
        batch_op.drop_column("openlibrary_id")
        batch_op.drop_column("overview")
    with op.batch_alter_table("book_series", schema=None) as batch_op:
        batch_op.drop_column("description")


def downgrade() -> None:
    with op.batch_alter_table("book_series", schema=None) as batch_op:
        batch_op.add_column(sa.Column("description", sa.Text(), nullable=True))
    with op.batch_alter_table("authors", schema=None) as batch_op:
        batch_op.add_column(sa.Column("overview", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("openlibrary_id", sa.String(length=32), nullable=True))
        batch_op.create_index(
            batch_op.f("ix_authors_openlibrary_id"), ["openlibrary_id"], unique=False
        )
    with op.batch_alter_table("libraries", schema=None) as batch_op:
        batch_op.add_column(sa.Column("last_scan_status", sa.String(length=16), nullable=True))
        batch_op.add_column(sa.Column("last_scan_error", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column(
                "last_scan_stats",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'{}'"),
            )
        )
