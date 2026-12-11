"""Store whether a Telegram user has signed out of the bot."""

import sqlalchemy as sa
from alembic import op

revision = "0002_bot_signout"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users", sa.Column("bot_signed_out", sa.Boolean(), nullable=False, server_default=sa.false())
    )


def downgrade():
    op.drop_column("users", "bot_signed_out")
