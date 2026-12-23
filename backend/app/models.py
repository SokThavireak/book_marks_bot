from datetime import UTC, datetime

from sqlalchemy import (
    BigInteger,
    Column,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    Table,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow():
    return datetime.now(UTC).replace(tzinfo=None)


class Created:
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Updated(Created):
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class User(Updated, Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True, nullable=True, default=None)
    username: Mapped[str | None] = mapped_column(String(255))
    first_name: Mapped[str | None] = mapped_column(String(255))
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True, default=None)
    email_verified_at: Mapped[datetime | None] = mapped_column(default=None)
    email_password_salt: Mapped[bytes | None] = mapped_column(LargeBinary(16), nullable=True, default=None)
    email_password_hash: Mapped[bytes | None] = mapped_column(LargeBinary(32), nullable=True, default=None)
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True, default=None)
    google_email: Mapped[str | None] = mapped_column(String(255), nullable=True, default=None)
    bot_signed_out: Mapped[bool] = mapped_column(server_default=false())
    language: Mapped[str] = mapped_column(String(8), default="en", server_default="en")
    timezone: Mapped[str | None] = mapped_column(String(64), default=None)


class LoginCredential(Created, Base):
    __tablename__ = "login_credentials"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    username: Mapped[str | None] = mapped_column(String(32), unique=True, nullable=True, default=None)
    salt: Mapped[bytes] = mapped_column(LargeBinary(16))
    password_hash: Mapped[bytes] = mapped_column(LargeBinary(32))


class BotLoginPrompt(Base):
    __tablename__ = "bot_login_prompts"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    message_id: Mapped[int] = mapped_column(BigInteger)
    expires_at: Mapped[datetime]
    signed_in: Mapped[bool] = mapped_column(server_default=false())


class Category(Created, Base):
    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint("user_id", "name_key"),
        Index("uq_categories_user_site", "user_id", "site_key", unique=True),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    name_key: Mapped[str] = mapped_column(String(240))
    icon: Mapped[str] = mapped_column(String(64))
    color: Mapped[str] = mapped_column(String(16))
    site_key: Mapped[str | None] = mapped_column(String(253))
    description: Mapped[str | None] = mapped_column(Text)
    keywords: Mapped[str | None] = mapped_column(Text)
    auto_keywords: Mapped[str | None] = mapped_column(Text)


class Tag(Created, Base):
    __tablename__ = "tags"
    __table_args__ = (UniqueConstraint("user_id", "name_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    name_key: Mapped[str] = mapped_column(String(240))
    last_used_at: Mapped[datetime | None]


bookmark_tags = Table(
    "bookmark_tags",
    Base.metadata,
    Column("bookmark_id", ForeignKey("bookmarks.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True, index=True),
)


class Bookmark(Updated, Base):
    __tablename__ = "bookmarks"
    __table_args__ = (
        UniqueConstraint("user_id", "normalized_url"),
        Index("ix_bookmarks_owner_created", "user_id", "created_at"),
        Index("ix_bookmarks_owner_domain", "user_id", "domain"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    url: Mapped[str] = mapped_column(Text)
    normalized_url: Mapped[str] = mapped_column(Text)
    clip_identity: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str] = mapped_column(String(512))
    description: Mapped[str | None] = mapped_column(Text)
    domain: Mapped[str] = mapped_column(String(255))
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), index=True
    )
    category_chosen: Mapped[bool] = mapped_column(server_default=false())
    is_favorite: Mapped[bool] = mapped_column(default=False)
    tags: Mapped[list[Tag]] = relationship(secondary=bookmark_tags, lazy="selectin", order_by=Tag.name)


class VideoReview(Base):
    __tablename__ = "video_reviews"
    bookmark_id: Mapped[int] = mapped_column(
        ForeignKey("bookmarks.id", ondelete="CASCADE"), primary_key=True
    )
    token: Mapped[str] = mapped_column(String(32), unique=True)
    state: Mapped[str] = mapped_column(String(16))
    summary: Mapped[str | None] = mapped_column(Text)
    category_name: Mapped[str | None] = mapped_column(String(80))
    basis: Mapped[str | None] = mapped_column(String(120))


class Capability:
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(index=True)


class LoginToken(Capability, Base):
    __tablename__ = "login_tokens"
    used_at: Mapped[datetime | None]


class UserSession(Capability, Created, Base):
    __tablename__ = "sessions"


class FolderDecision(Created, Base):
    __tablename__ = "folder_decisions"
    __table_args__ = (
        Index("ix_folder_decisions_user_created", "user_id", "created_at"),
        Index("ix_folder_decisions_user_chosen", "user_id", "chosen_category_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    bookmark_id: Mapped[int | None] = mapped_column(ForeignKey("bookmarks.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(24))
    suggested_category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="CASCADE")
    )
    chosen_category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="CASCADE")
    )
    terms: Mapped[str] = mapped_column(Text, default="")


class DismissedFolderSuggestion(Created, Base):
    __tablename__ = "dismissed_folder_suggestions"
    __table_args__ = (UniqueConstraint("user_id", "topic_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    topic_key: Mapped[str] = mapped_column(String(120))


class BookmarkReminder(Updated, Base):
    __tablename__ = "reminders"
    __table_args__ = (
        Index("ix_reminders_due", "status", "remind_at"),
        Index("ix_reminders_user_bookmark", "user_id", "bookmark_id"),
        Index(
            "uq_reminders_active_user_bookmark",
            "user_id",
            "bookmark_id",
            unique=True,
            sqlite_where=text("status IN ('scheduled', 'claiming')"),
            postgresql_where=text("status IN ('scheduled', 'claiming')"),
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    bookmark_id: Mapped[int] = mapped_column(ForeignKey("bookmarks.id", ondelete="CASCADE"), index=True)
    remind_at: Mapped[datetime] = mapped_column(index=True)
    status: Mapped[str] = mapped_column(String(16), default="scheduled")
    attempts: Mapped[int] = mapped_column(default=0)
    claimed_at: Mapped[datetime | None] = mapped_column(default=None)
    sent_at: Mapped[datetime | None] = mapped_column(default=None)
    last_error: Mapped[str | None] = mapped_column(String(120), default=None)


class ProcessedTelegramUpdate(Created, Base):
    __tablename__ = "processed_updates"
    update_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(BigInteger, default=None)


class ShareDraft(Updated, Base):
    __tablename__ = "share_drafts"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    source_scope: Mapped[str] = mapped_column(String(64), default="all")
    bookmark_ids: Mapped[str] = mapped_column(Text, default="[]")
    include_notes: Mapped[bool] = mapped_column(default=False, server_default=false())
    preview_hash: Mapped[str | None] = mapped_column(String(64), default=None)


class ShareLink(Created, Base):
    __tablename__ = "share_links"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    items_json: Mapped[str] = mapped_column(Text)
    include_notes: Mapped[bool] = mapped_column(default=False, server_default=false())
    expires_at: Mapped[datetime] = mapped_column(index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(default=None)


class EmailVerification(Updated, Base):
    __tablename__ = "email_verifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    attempt_token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    purpose: Mapped[str] = mapped_column(String(24))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    email: Mapped[str] = mapped_column(String(255), index=True)
    code_salt: Mapped[bytes] = mapped_column(LargeBinary(16))
    code_digest: Mapped[str] = mapped_column(String(64))
    password_salt: Mapped[bytes | None] = mapped_column(LargeBinary(16), nullable=True, default=None)
    password_hash: Mapped[bytes | None] = mapped_column(LargeBinary(32), nullable=True, default=None)
    expires_at: Mapped[datetime] = mapped_column(index=True)
    last_sent_at: Mapped[datetime]
    send_count: Mapped[int] = mapped_column(default=1)
    code_attempts: Mapped[int] = mapped_column(default=0)
    total_attempts: Mapped[int] = mapped_column(default=0)
    delivery_failed: Mapped[bool] = mapped_column(default=False, server_default=false())
    completed_at: Mapped[datetime | None] = mapped_column(default=None)


class GoogleLinkChallenge(Created, Base):
    __tablename__ = "google_link_challenges"
    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    target_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    google_sub: Mapped[str] = mapped_column(String(255))
    google_email: Mapped[str] = mapped_column(String(255))
    expires_at: Mapped[datetime] = mapped_column(index=True)
    used_at: Mapped[datetime | None] = mapped_column(default=None)


class TelegramLinkToken(Created, Base):
    __tablename__ = "telegram_link_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(index=True)
    used_at: Mapped[datetime | None] = mapped_column(default=None)
