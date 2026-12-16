"""Store folder metadata and owner-specific choices."""

import sqlalchemy as sa
from alembic import op

revision = "0009_smart_custom_folders"
down_revision = "0008_user_language"
branch_labels = None
depends_on = None


def upgrade():
    for name in ("description", "keywords", "auto_keywords"):
        op.add_column("categories", sa.Column(name, sa.Text()))
    op.create_table(
        "folder_decisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("bookmark_id", sa.Integer(), sa.ForeignKey("bookmarks.id", ondelete="SET NULL")),
        sa.Column("action", sa.String(24), nullable=False),
        sa.Column("suggested_category_id", sa.Integer(), sa.ForeignKey("categories.id", ondelete="CASCADE")),
        sa.Column("chosen_category_id", sa.Integer(), sa.ForeignKey("categories.id", ondelete="CASCADE")),
        sa.Column("terms", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_folder_decisions_user_id", "folder_decisions", ["user_id"])
    op.create_index("ix_folder_decisions_user_created", "folder_decisions", ["user_id", "created_at"])
    op.create_index("ix_folder_decisions_user_chosen", "folder_decisions", ["user_id", "chosen_category_id"])
    op.create_table(
        "dismissed_folder_suggestions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("topic_key", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", "topic_key"),
    )
    op.create_index("ix_dismissed_folder_suggestions_user_id", "dismissed_folder_suggestions", ["user_id"])


def downgrade():
    op.drop_table("dismissed_folder_suggestions")
    op.drop_table("folder_decisions")
    for name in ("auto_keywords", "keywords", "description"):
        op.drop_column("categories", name)
