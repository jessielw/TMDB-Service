"""Widen series.origin_country so long country lists fit.

Revision ID: 0005_series_origin_country_text
Revises: 0004_episode_groups
"""

import sqlalchemy as sa
from alembic import op

revision = "0005_series_origin_country_text"
down_revision = "0004_episode_groups"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "series",
        "origin_country",
        existing_type=sa.String(length=64),
        type_=sa.String(),
        existing_nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "series",
        "origin_country",
        existing_type=sa.String(),
        type_=sa.String(length=64),
        existing_nullable=True,
    )
