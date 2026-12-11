"""Remember the Telegram reply to update after dashboard sign-in."""

import sqlalchemy as sa
from alembic import op

revision = "0004_bot_login_prompts"
down_revision = "0003_login_credentials"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "bot_login_prompts",
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("message_id", sa.BigInteger(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
    )


def downgrade():
    op.drop_table("bot_login_prompts")
