"""add person_id to images for cast/person profile avatars

Revision ID: 0020_person_profile_images
Revises: 0019_scope_book_series_by_library
Create Date: 2027-01-02 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020_person_profile_images"
down_revision: str | None = "0019_scope_book_series_by_library"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("images", schema=None) as batch_op:
        batch_op.alter_column(
            "item_id",
            existing_type=sa.String(length=36),
            nullable=True,
        )
        batch_op.add_column(sa.Column("person_id", sa.String(length=36), nullable=True))
        batch_op.create_foreign_key(
            op.f("fk_images_person_id_people"),
            "people",
            ["person_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch_op.create_index(op.f("ix_images_person_id"), ["person_id"], unique=False)
        batch_op.create_index("ix_images_person_kind", ["person_id", "kind"], unique=False)


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM images WHERE item_id IS NULL"))
    with op.batch_alter_table("images", schema=None) as batch_op:
        batch_op.drop_index("ix_images_person_kind")
        batch_op.drop_index(op.f("ix_images_person_id"))
        batch_op.drop_constraint(op.f("fk_images_person_id_people"), type_="foreignkey")
        batch_op.drop_column("person_id")
        batch_op.alter_column(
            "item_id",
            existing_type=sa.String(length=36),
            nullable=False,
        )
