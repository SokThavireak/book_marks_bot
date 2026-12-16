"""Remember explicit tag selections separately from automatic tags."""

import sqlalchemy as sa
from alembic import op

revision = "0010_tag_last_used"
down_revision = "0009_smart_custom_folders"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("tags", sa.Column("last_used_at", sa.DateTime(), nullable=True))


def downgrade():
    op.drop_column("tags", "last_used_at")
