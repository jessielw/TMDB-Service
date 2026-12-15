"""Make series_episode_group_parts.part_order fractional (TMDB sends e.g. 108.5).

Revision ID: 0006_episode_group_part_order_float
Revises: 0005_series_origin_country_text
"""

import sqlalchemy as sa
from alembic import op

revision = "0006_episode_group_part_order_float"
down_revision = "0005_series_origin_country_text"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "series_episode_group_parts",
        "part_order",
        existing_type=sa.Integer(),
        type_=sa.Float(),
        existing_nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "series_episode_group_parts",
        "part_order",
        existing_type=sa.Float(),
        type_=sa.Integer(),
        existing_nullable=True,
        postgresql_using="round(part_order)::integer",
    )
