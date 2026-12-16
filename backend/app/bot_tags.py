"""Personal tag shortcuts shared by Telegram captures and video reviews."""

from sqlalchemy import func, select
from telegram import InlineKeyboardButton

from .categorization import suggest_tags, words
from .models import Bookmark, Tag, bookmark_tags


def ranked_tags(db, uid, item, evidence=""):
    tags = db.scalars(select(Tag).where(Tag.user_id == uid).order_by(Tag.name_key)).all()
    if not tags:
        return [], [], None
    recent = max(
        (tag for tag in tags if tag.last_used_at),
        key=lambda tag: (tag.last_used_at, tag.id),
        default=None,
    )
    attached = {tag["id"] for tag in item["tags"]}
    text = f"{item['title']} {item['description'] or ''} {evidence}"
    matches = {name.casefold() for name in suggest_tags(text, limit=32)}
    normalized = " " + " ".join(words(text)) + " "
    # Learn custom tags that the owner often uses alongside this bookmark's tags.
    counts = {}
    if attached:
        shared = select(bookmark_tags.c.bookmark_id).where(bookmark_tags.c.tag_id.in_(attached))
        counts = dict(db.execute(
            select(bookmark_tags.c.tag_id, func.count())
            .join(Bookmark, Bookmark.id == bookmark_tags.c.bookmark_id)
            .where(Bookmark.user_id == uid, Bookmark.id != item["id"], Bookmark.id.in_(shared))
            .group_by(bookmark_tags.c.tag_id)
        ).all())

    def score(tag):
        phrase = " ".join(words(tag.name))
        direct = tag.name_key in matches or (bool(phrase) and f" {phrase} " in normalized)
        return direct, tag.id in attached, counts.get(tag.id, 0)

    scores = {tag: score(tag) for tag in tags if tag != recent}
    ranked = sorted(scores, key=scores.get, reverse=True)
    choices = [tag for tag in ranked if any(scores[tag])][:4]
    if recent:
        choices.append(recent)
    return choices, [tag for tag in tags if tag not in choices], recent


def shortcuts(db, uid, item, evidence=""):
    choices, _, recent = ranked_tags(db, uid, item, evidence)
    attached = {tag["id"] for tag in item["tags"]}
    buttons = []
    for tag in choices:
        selected = tag.id in attached
        label = "✅ " if selected else ""
        if tag == recent:
            label += "🕘 Last used: "
        action = "tagoff" if selected else "tagon"
        buttons.append(InlineKeyboardButton(
            f"{label}#{tag.name}", callback_data=f"{action}:{item['id']}:{tag.id}"
        ))
    last = [[buttons.pop()]] if recent else []
    return [buttons[i:i + 2] for i in range(0, len(buttons), 2)] + last
