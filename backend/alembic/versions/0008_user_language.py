"""Add per-user bot language preference."""

import sqlalchemy as sa
from alembic import op

revision = "0008_user_language"
down_revision = "0007_video_reviews"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users",
        sa.Column("language", sa.String(length=8), nullable=False, server_default="en"),
    )


def downgrade():
    op.drop_column("users", "language")
