"""Initial schema and system categories."""

from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def pk():
    return sa.Column("id", sa.Integer, primary_key=True)


def owned(nullable=False, indexed=True):
    return sa.Column(
        "user_id",
        sa.Integer,
        sa.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=nullable,
        index=indexed,
    )


def created():
    return sa.Column("created_at", sa.DateTime, nullable=False)


def updated():
    return sa.Column("updated_at", sa.DateTime, nullable=False)


def name_columns():
    return [
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("name_key", sa.String(240), nullable=False),
        sa.UniqueConstraint("user_id", "name_key"),
    ]


def upgrade():
    op.create_table(
        "users",
        pk(),
        sa.Column("telegram_id", sa.BigInteger, unique=True, nullable=False),
        sa.Column("username", sa.String(255)),
        sa.Column("first_name", sa.String(255)),
        created(),
        updated(),
    )
    categories = op.create_table(
        "categories",
        pk(),
        owned(nullable=True),
        *name_columns(),
        sa.Column("icon", sa.String(64), nullable=False),
        sa.Column("color", sa.String(16), nullable=False),
        created(),
    )
    op.create_table("tags", pk(), owned(), *name_columns(), created())
    op.create_table(
        "bookmarks",
        pk(),
        owned(indexed=False),
        sa.Column("url", sa.Text, nullable=False),
        sa.Column("normalized_url", sa.Text, nullable=False),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("domain", sa.String(255), nullable=False),
        sa.Column(
            "category_id", sa.Integer, sa.ForeignKey("categories.id", ondelete="SET NULL"), index=True
        ),
        sa.Column("is_favorite", sa.Boolean, nullable=False),
        created(),
        updated(),
        sa.UniqueConstraint("user_id", "normalized_url"),
    )
    op.create_index("ix_bookmarks_owner_created", "bookmarks", ["user_id", "created_at"])
    op.create_table(
        "bookmark_tags",
        sa.Column(
            "bookmark_id",
            sa.Integer,
            sa.ForeignKey("bookmarks.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "tag_id",
            sa.Integer,
            sa.ForeignKey("tags.id", ondelete="CASCADE"),
            primary_key=True,
            index=True,
        ),
    )
    for table, extra in (("login_tokens", sa.Column("used_at", sa.DateTime)), ("sessions", created())):
        op.create_table(
            table,
            pk(),
            owned(),
            sa.Column("token_hash", sa.String(64), unique=True, nullable=False),
            sa.Column("expires_at", sa.DateTime, nullable=False, index=True),
            extra,
        )
    records = [
        ("Artificial Intelligence", "brain", "#7C3AED"),
        ("Technology", "cpu", "#2563EB"),
        ("Programming", "code", "#059669"),
        ("Business", "briefcase", "#A16207"),
        ("Education", "graduation-cap", "#0369A1"),
        ("Design", "palette", "#DB2777"),
        ("News", "newspaper", "#B91C1C"),
        ("Finance", "wallet", "#047857"),
        ("Entertainment", "play", "#C2410C"),
        ("Social Media", "users", "#4F46E5"),
        ("Productivity", "check-square", "#0F766E"),
        ("Shopping", "shopping-bag", "#9333EA"),
    ]
    op.bulk_insert(
        categories,
        [
            {
                "name": name,
                "name_key": name.casefold(),
                "icon": icon,
                "color": color,
                "created_at": datetime.now(UTC).replace(tzinfo=None),
            }
            for name, icon, color in records
        ],
    )


def downgrade():
    for table in (
        "sessions",
        "login_tokens",
        "bookmark_tags",
        "bookmarks",
        "tags",
        "categories",
        "users",
    ):
        op.drop_table(table)
