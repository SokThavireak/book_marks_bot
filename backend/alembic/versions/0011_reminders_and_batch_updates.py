"""Add user timezone, bookmark reminders, processed Telegram updates, and share drafts."""

import sqlalchemy as sa
from alembic import op

revision = "0011_reminders_and_batch_updates"
down_revision = "0010_tag_last_used"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("timezone", sa.String(length=64), nullable=True))

    op.create_table(
        "reminders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("bookmark_id", sa.Integer(), sa.ForeignKey("bookmarks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("remind_at", sa.DateTime(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="scheduled"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("claimed_at", sa.DateTime(), nullable=True),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
        sa.Column("last_error", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_reminders_user_id", "reminders", ["user_id"])
    op.create_index("ix_reminders_bookmark_id", "reminders", ["bookmark_id"])
    op.create_index("ix_reminders_remind_at", "reminders", ["remind_at"])
    op.create_index("ix_reminders_due", "reminders", ["status", "remind_at"])
    op.create_index("ix_reminders_user_bookmark", "reminders", ["user_id", "bookmark_id"])
    op.create_index(
        "uq_reminders_active_user_bookmark",
        "reminders",
        ["user_id", "bookmark_id"],
        unique=True,
        sqlite_where=sa.text("status IN ('scheduled', 'claiming')"),
        postgresql_where=sa.text("status IN ('scheduled', 'claiming')"),
    )

    op.create_table(
        "processed_updates",
        sa.Column("update_id", sa.BigInteger(), primary_key=True),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "share_drafts",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("source_scope", sa.String(length=64), nullable=False, server_default="all"),
        sa.Column("bookmark_ids", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("include_notes", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("preview_hash", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )


def downgrade():
    op.drop_table("share_drafts")
    op.drop_table("processed_updates")
    op.drop_index("uq_reminders_active_user_bookmark", table_name="reminders")
    op.drop_index("ix_reminders_user_bookmark", table_name="reminders")
    op.drop_index("ix_reminders_due", table_name="reminders")
    op.drop_index("ix_reminders_remind_at", table_name="reminders")
    op.drop_index("ix_reminders_bookmark_id", table_name="reminders")
    op.drop_index("ix_reminders_user_id", table_name="reminders")
    op.drop_table("reminders")
    op.drop_column("users", "timezone")
