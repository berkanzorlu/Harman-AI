"""add api key storage to developer settings"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0005_add_planner_api_keys"
down_revision = "0004_add_planner_provider"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "developer_settings",
        sa.Column("openrouter_api_key", sa.Text(), nullable=True),
    )
    op.add_column(
        "developer_settings",
        sa.Column("gemini_api_key", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("developer_settings", "gemini_api_key")
    op.drop_column("developer_settings", "openrouter_api_key")
