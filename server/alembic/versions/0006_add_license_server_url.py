"""Add license server url field to developer settings"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0006_add_license_server_url"
down_revision = "0005_add_planner_api_keys"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "developer_settings",
        sa.Column("license_server_url", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("developer_settings", "license_server_url")
