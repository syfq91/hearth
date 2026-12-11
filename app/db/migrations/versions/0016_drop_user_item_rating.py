"""drop per-user item rating

The personal 1-10 rating on ``user_item_state`` is removed entirely: the
``PUT /items/{id}/rating`` endpoint, the ``rating`` field on
``WatchStateResponse``, and the column itself. Provider scores on
``media_items.rating`` and content ratings are unaffected.

Revision ID: 0016_drop_user_item_rating
Revises: 0015_drop_dead_columns
Create Date: 2026-12-11 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016_drop_user_item_rating"
down_revision: str | None = "0015_drop_dead_columns"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("user_item_state", schema=None) as batch_op:
        batch_op.drop_constraint("rating", type_="check")
        batch_op.drop_column("rating")


def downgrade() -> None:
    with op.batch_alter_table("user_item_state", schema=None) as batch_op:
        batch_op.add_column(sa.Column("rating", sa.Integer(), nullable=True))
        batch_op.create_check_constraint("rating", "rating IS NULL OR rating BETWEEN 1 AND 10")
