"""Add developer settings table"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0003_add_developer_settings"
down_revision = "0002_add_allow_self_update"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "developer_settings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("maintenance_mode", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("banned_keywords", sa.Text(), nullable=False, server_default=""),
        sa.Column("banned_actions", sa.Text(), nullable=False, server_default=""),
        sa.Column("announcement", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.execute(
        "INSERT INTO developer_settings (maintenance_mode, banned_keywords, banned_actions, announcement) "
        "VALUES (0, '', '', NULL)"
    )


def downgrade() -> None:
    op.drop_table("developer_settings")
