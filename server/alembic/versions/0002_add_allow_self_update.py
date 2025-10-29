"""add allow_self_update flag to users"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0002_add_allow_self_update"
down_revision = "0001_create_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("allow_self_update", sa.Boolean(), server_default=sa.text("1")))


def downgrade() -> None:
    op.drop_column("users", "allow_self_update")
