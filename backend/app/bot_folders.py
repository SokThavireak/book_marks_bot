"""Shortcuts for choosing a topic from a Telegram bookmark review."""

from sqlalchemy import or_, select
from telegram import InlineKeyboardButton

from .models import Bookmark, Category, FolderDecision


def last_folder(db, uid):
    visible = or_(Category.user_id == uid, Category.user_id.is_(None))
    recent = db.scalar(
        select(Category)
        .join(FolderDecision, FolderDecision.chosen_category_id == Category.id)
        .where(
            FolderDecision.user_id == uid,
            FolderDecision.action.in_(("manual", "created", "accepted", "moved")),
            Category.site_key.is_(None),
            visible,
        )
        .order_by(FolderDecision.created_at.desc(), FolderDecision.id.desc())
        .limit(1)
    )
    if recent:
        return recent
    # Older libraries predate the explicit choice history.
    return db.scalar(
        select(Category)
        .join(Bookmark, Bookmark.category_id == Category.id)
        .where(
            Bookmark.user_id == uid,
            Bookmark.category_chosen.is_(True),
            Category.site_key.is_(None),
            visible,
        )
        .order_by(Bookmark.created_at.desc(), Bookmark.id.desc())
        .limit(1)
    )


def choice_rows(categories, recent, callback, *, primary=None, highlight=False):
    """Reserve a separate row for the last choice, even if it also ranks highly."""
    rows = []
    seen = set()
    if primary:
        seen.add(primary.casefold())
    if recent and recent.name.casefold() not in seen:
        seen.add(recent.name.casefold())
    else:
        recent = None
    for category in categories:
        name = category["name"]
        if category.get("site_key") or name.casefold() in seen:
            continue
        seen.add(name.casefold())
        label = f"✅ Accept {name}" if highlight and category is categories[0] else name
        rows.append([InlineKeyboardButton(label, callback_data=callback(category["id"]))])
        if len(rows) == (3 if primary else 4):
            break
    if recent:
        rows.append([InlineKeyboardButton(f"🕘 Last used: {recent.name}", callback_data=callback(recent.id))])
    return rows
