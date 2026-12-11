"""Track website folders and protect categories already chosen by users."""

import sqlalchemy as sa
from alembic import op

revision = "0006_source_categories"
down_revision = "0005_bot_menu_state"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("categories", sa.Column("site_key", sa.String(253), nullable=True))
    op.create_index("uq_categories_user_site", "categories", ["user_id", "site_key"], unique=True)
    op.add_column(
        "bookmarks",
        sa.Column("category_chosen", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute(sa.text("UPDATE bookmarks SET category_chosen = TRUE WHERE category_id IS NOT NULL"))
    op.create_index("ix_bookmarks_owner_domain", "bookmarks", ["user_id", "domain"])


def downgrade():
    op.drop_index("ix_bookmarks_owner_domain", table_name="bookmarks")
    op.drop_column("bookmarks", "category_chosen")
    op.drop_index("uq_categories_user_site", table_name="categories")
    op.drop_column("categories", "site_key")
