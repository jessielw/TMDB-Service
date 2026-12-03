"""Add series episode groups and their parts.

Revision ID: 0004_episode_groups
Revises: 0003_title_search_indexes
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_episode_groups"
down_revision = "0003_title_search_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # An unversioned database that already has these tables is stamped at the
    # baseline and replays every migration, so skip what already exists.
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "series_episode_groups" not in existing:
        op.create_table(
            "series_episode_groups",
            sa.Column("id", sa.String(length=64), nullable=False),
            sa.Column("name", sa.String(), nullable=True),
            sa.Column("description", sa.String(), nullable=True),
            sa.Column("type", sa.SmallInteger(), nullable=True),
            sa.Column("episode_count", sa.Integer(), nullable=True),
            sa.Column("group_count", sa.Integer(), nullable=True),
            sa.Column("network_id", sa.BigInteger(), nullable=True),
            sa.Column("series_id", sa.BigInteger(), nullable=True),
            sa.ForeignKeyConstraint(
                ["series_id"],
                ["series.id"],
                name="fk_series_episode_groups_series_id",
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("id"),
        )
    if "series_episode_group_parts" not in existing:
        op.create_table(
            "series_episode_group_parts",
            sa.Column("id", sa.String(length=64), nullable=False),
            sa.Column("name", sa.String(), nullable=True),
            sa.Column("part_order", sa.Integer(), nullable=True),
            sa.Column("locked", sa.Boolean(), nullable=True),
            sa.Column("episode_count", sa.Integer(), nullable=True),
            sa.Column("first_season_number", sa.Integer(), nullable=True),
            sa.Column("first_episode_number", sa.Integer(), nullable=True),
            sa.Column("last_season_number", sa.Integer(), nullable=True),
            sa.Column("last_episode_number", sa.Integer(), nullable=True),
            sa.Column("air_date", sa.DateTime(), nullable=True),
            sa.Column("group_id", sa.String(length=64), nullable=True),
            sa.ForeignKeyConstraint(
                ["group_id"],
                ["series_episode_groups.id"],
                name="fk_series_episode_group_parts_group_id",
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("id"),
        )


def downgrade() -> None:
    op.drop_table("series_episode_group_parts")
    op.drop_table("series_episode_groups")
