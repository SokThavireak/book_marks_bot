"""Track the sign-in state shown by the bot's latest menu."""

import sqlalchemy as sa
from alembic import op

revision = "0005_bot_menu_state"
down_revision = "0004_bot_login_prompts"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "bot_login_prompts",
        sa.Column("signed_in", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade():
    op.drop_column("bot_login_prompts", "signed_in")
