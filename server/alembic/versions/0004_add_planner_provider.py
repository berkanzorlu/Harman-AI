"""Add planner provider column to developer settings."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "0004_add_planner_provider"
down_revision = "0003_add_developer_settings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "developer_settings",
        sa.Column("planner_provider", sa.Text(), nullable=False, server_default="maverick"),
    )
    op.execute("UPDATE developer_settings SET planner_provider='maverick' WHERE planner_provider IS NULL")
    op.alter_column(
        "developer_settings",
        "planner_provider",
        server_default=None,
    )


def downgrade() -> None:
    op.drop_column("developer_settings", "planner_provider")
