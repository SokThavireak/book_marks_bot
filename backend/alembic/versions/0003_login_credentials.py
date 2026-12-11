"""Add username and password credentials tied to each library owner."""

import sqlalchemy as sa
from alembic import op

revision = "0003_login_credentials"
down_revision = "0002_bot_signout"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "login_credentials",
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("username", sa.String(32), nullable=False, unique=True),
        sa.Column("salt", sa.LargeBinary(16), nullable=False),
        sa.Column("password_hash", sa.LargeBinary(32), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )


def downgrade():
    op.drop_table("login_credentials")
