"""F1 — Remind me: timezone-aware bookmark reminders with safe multi-worker claiming.

Delivery semantics for ambiguous confirmation:
If Telegram may have accepted `send_message` over the network but the worker crashes or times
out before receiving confirmation, the reminder row remains in `status='claiming'` with
`claimed_at` recorded. Workers do NOT blindly auto-reclaim `claiming` rows, favoring
at-most-once delivery over duplicate spam. Bounded retries (MAX_ATTEMPTS=3) apply only when
`send_message` raises an explicit delivery error before confirmation.
"""

import logging
import re
from datetime import UTC, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from telegram import InlineKeyboardButton as Button
from telegram.error import TelegramError

from . import service
from .models import Bookmark, BookmarkReminder, User

MAX_ATTEMPTS = 3
TIMEZONE_PROMPT = "Reply with your timezone (for example: Asia/Phnom_Penh, America/New_York, or UTC+7)."
QUICK_TIMEZONES = (
    ("UTC+07:00", "Phnom Penh / Bangkok (UTC+7)"),
    ("UTC+08:00", "Singapore / Beijing (UTC+8)"),
    ("UTC+00:00", "UTC / London (UTC+0)"),
    ("UTC-05:00", "New York (UTC-5)"),
    ("UTC-08:00", "Los Angeles (UTC-8)"),
)
NAMED_OFFSET_FALLBACKS = {
    "asia/phnom_penh": timezone(timedelta(hours=7)),
    "asia/bangkok": timezone(timedelta(hours=7)),
    "asia/ho_chi_minh": timezone(timedelta(hours=7)),
    "asia/singapore": timezone(timedelta(hours=8)),
    "asia/shanghai": timezone(timedelta(hours=8)),
    "asia/tokyo": timezone(timedelta(hours=9)),
    "utc": UTC,
    "etc/utc": UTC,
    "europe/london": UTC,
    "america/new_york": timezone(timedelta(hours=-5)),
    "america/los_angeles": timezone(timedelta(hours=-8)),
}


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def parse_timezone(raw: str):
    """Parse an IANA timezone name or fixed offset like UTC+7 / UTC-05:30. Returns (canonical_name, tzinfo) or None."""
    value = (raw or "").strip()
    if not value or len(value) > 64:
        return None
    if value.upper() in {"UTC", "GMT", "Z"}:
        return "UTC", UTC
    match = re.fullmatch(r"(?:UTC|GMT)?\s*([+-])\s*(\d{1,2})(?::?(\d{2}))?", value, flags=re.IGNORECASE)
    if match:
        sign = 1 if match[1] == "+" else -1
        hours = int(match[2])
        minutes = int(match[3] or 0)
        if hours > 14 or minutes >= 60 or (hours == 14 and minutes > 0):
            return None
        offset = timedelta(hours=sign * hours, minutes=sign * minutes)
        canonical = f"UTC{match[1]}{hours:02d}:{minutes:02d}"
        return canonical, timezone(offset)
    try:
        return value, ZoneInfo(value)
    except ZoneInfoNotFoundError:
        fallback = NAMED_OFFSET_FALLBACKS.get(value.casefold())
        if fallback is not None:
            return value, fallback
        return None


def compute_remind_at(choice: str, tz_name: str, *, now_utc: datetime | None = None) -> datetime:
    """Return naive UTC datetime for '1h' (in 1 hour) or 'tm' (tomorrow 9:00 AM local)."""
    current = (now_utc or utcnow()).replace(tzinfo=UTC)
    parsed = parse_timezone(tz_name)
    tz = parsed[1] if parsed else UTC
    if choice == "1h":
        target = current + timedelta(hours=1)
        return target.astimezone(UTC).replace(tzinfo=None, microsecond=0)
    if choice == "tm":
        local_now = current.astimezone(tz)
        tomorrow = (local_now + timedelta(days=1)).date()
        local_9am = datetime(tomorrow.year, tomorrow.month, tomorrow.day, 9, 0, 0, tzinfo=tz)
        return local_9am.astimezone(UTC).replace(tzinfo=None, microsecond=0)
    raise ValueError("Unsupported reminder option.")


def format_local_time(utc_naive: datetime, tz_name: str) -> str:
    parsed = parse_timezone(tz_name)
    tz = parsed[1] if parsed else UTC
    label = parsed[0] if parsed else "UTC"
    local_dt = utc_naive.replace(tzinfo=UTC).astimezone(tz)
    return local_dt.strftime("%a, %b %d, %Y at %I:%M %p") + f" ({label})"


def active_reminder(db, uid: int, bookmark_id: int) -> BookmarkReminder | None:
    return db.scalar(
        select(BookmarkReminder)
        .where(
            BookmarkReminder.user_id == uid,
            BookmarkReminder.bookmark_id == bookmark_id,
            BookmarkReminder.status.in_(("scheduled", "claiming")),
        )
        .order_by(BookmarkReminder.id.desc())
    )


def schedule_reminder(db, uid: int, bookmark_id: int, remind_at: datetime) -> BookmarkReminder:
    """Upsert so repeated or concurrent taps leave strictly one active (scheduled/claiming) reminder."""
    service.get_bookmark(db, uid, bookmark_id)

    def _find_active():
        return db.scalar(
            select(BookmarkReminder)
            .where(
                BookmarkReminder.user_id == uid,
                BookmarkReminder.bookmark_id == bookmark_id,
                BookmarkReminder.status.in_(("scheduled", "claiming")),
            )
            .order_by(BookmarkReminder.id.desc())
        )

    existing = _find_active()
    if existing is not None:
        if existing.status == "scheduled":
            existing.remind_at = remind_at
            existing.attempts = 0
            existing.last_error = None
            db.commit()
        return existing

    row = BookmarkReminder(
        user_id=uid,
        bookmark_id=bookmark_id,
        remind_at=remind_at,
        status="scheduled",
        attempts=0,
    )
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
    except IntegrityError:
        # Another concurrent session inserted an active reminder first; update idempotently.
        winner = _find_active()
        if winner is not None:
            if winner.status == "scheduled":
                winner.remind_at = remind_at
                winner.attempts = 0
                winner.last_error = None
                db.commit()
            return winner
        raise
    db.commit()
    return row


def cancel_reminder(db, uid: int, bookmark_id: int) -> int:
    result = db.execute(
        update(BookmarkReminder)
        .where(
            BookmarkReminder.user_id == uid,
            BookmarkReminder.bookmark_id == bookmark_id,
            BookmarkReminder.status == "scheduled",
        )
        .values(status="cancelled")
    )
    db.commit()
    return result.rowcount


def menu_response(db, uid: int, bookmark_id: int):
    item = service.get_bookmark(db, uid, bookmark_id)
    user = db.get(User, uid)
    tz_name = user.timezone if user else None
    current = active_reminder(db, uid, bookmark_id)
    lines = [f"⏰ Remind me\n{item['title'][:120]}"]
    rows = [
        [
            Button("In 1 hour", callback_data=f"rm:pick:{bookmark_id}:1h"),
            Button("Tomorrow morning", callback_data=f"rm:pick:{bookmark_id}:tm"),
        ]
    ]
    if current is not None:
        when = format_local_time(current.remind_at, tz_name or "UTC")
        lines.append(f"\nCurrent reminder: {when}\nChoose a new time to reschedule or cancel below.")
        rows.append([Button("❌ Cancel reminder", callback_data=f"rm:cancel:{bookmark_id}")])
    rows.append([Button("Back", callback_data=f"card:{bookmark_id}")])
    return "\n".join(lines), rows


def timezone_picker(bookmark_id: int, choice: str):
    rows = [
        [Button(label, callback_data=f"rm:tz:{bookmark_id}:{choice}:{tz_val}")]
        for tz_val, label in QUICK_TIMEZONES
    ]
    rows.append([Button("Other timezone…", callback_data=f"rm:tzask:{bookmark_id}:{choice}")])
    rows.append([Button("Back", callback_data=f"rm:menu:{bookmark_id}")])
    return (
        "Set your timezone once so reminders use your local time:",
        rows,
    )


def confirmation_response(db, uid: int, bookmark_id: int, choice: str, *, now_utc: datetime | None = None):
    item = service.get_bookmark(db, uid, bookmark_id)
    user = db.get(User, uid)
    if not user or not user.timezone:
        return timezone_picker(bookmark_id, choice)
    target = compute_remind_at(choice, user.timezone, now_utc=now_utc)
    epoch = int(target.replace(tzinfo=UTC).timestamp())
    when = format_local_time(target, user.timezone)
    label = "In 1 hour" if choice == "1h" else "Tomorrow morning (9:00 AM)"
    text = (
        f"⏰ Confirm reminder ({label})\n\n"
        f"{item['title'][:120]}\n"
        f"📅 {when}"
    )
    rows = [
        [Button("✅ Confirm reminder", callback_data=f"rm:confirm:{bookmark_id}:{epoch}")],
        [
            Button("Change time", callback_data=f"rm:menu:{bookmark_id}"),
            Button("Cancel", callback_data=f"card:{bookmark_id}"),
        ],
    ]
    return text, rows


def claim_due_reminders(db, *, now_utc: datetime | None = None, limit: int = 10) -> list[dict]:
    """Atomically claim due reminders safely even when two workers poll concurrently."""
    current = now_utc or utcnow()
    dialect = db.bind.dialect.name if db.bind is not None else ""
    query = (
        select(BookmarkReminder.id)
        .where(
            BookmarkReminder.status == "scheduled",
            BookmarkReminder.remind_at <= current,
        )
        .order_by(BookmarkReminder.remind_at)
        .limit(limit)
    )
    if dialect == "postgresql":
        query = query.with_for_update(skip_locked=True)
    candidate_ids = list(db.scalars(query))
    claimed = []
    for rid in candidate_ids:
        res = db.execute(
            update(BookmarkReminder)
            .where(
                BookmarkReminder.id == rid,
                BookmarkReminder.status == "scheduled",
                BookmarkReminder.remind_at <= current,
            )
            .values(
                status="claiming",
                claimed_at=current,
                attempts=BookmarkReminder.attempts + 1,
            )
        )
        if res.rowcount != 1:
            continue
        row = db.execute(
            select(
                BookmarkReminder.id,
                BookmarkReminder.attempts,
                User.telegram_id,
                Bookmark.title,
                Bookmark.url,
            )
            .join(User, User.id == BookmarkReminder.user_id)
            .join(Bookmark, Bookmark.id == BookmarkReminder.bookmark_id)
            .where(BookmarkReminder.id == rid)
        ).first()
        if row is None:
            # Bookmark or user was deleted before dispatch; cancel cleanly.
            db.execute(
                update(BookmarkReminder).where(BookmarkReminder.id == rid).values(status="cancelled")
            )
            continue
        claimed.append(
            {
                "id": row.id,
                "attempts": row.attempts,
                "telegram_id": row.telegram_id,
                "title": row.title,
                "url": row.url,
            }
        )
    db.commit()
    return claimed


def mark_sent(db, reminder_id: int, *, now_utc: datetime | None = None):
    db.execute(
        update(BookmarkReminder)
        .where(BookmarkReminder.id == reminder_id, BookmarkReminder.status == "claiming")
        .values(status="sent", sent_at=now_utc or utcnow(), last_error=None)
    )
    db.commit()


def mark_failed(db, reminder_id: int, attempts: int, error_name: str, *, now_utc: datetime | None = None):
    current = now_utc or utcnow()
    if attempts < MAX_ATTEMPTS:
        backoff = timedelta(seconds=60 * attempts)
        db.execute(
            update(BookmarkReminder)
            .where(BookmarkReminder.id == reminder_id, BookmarkReminder.status == "claiming")
            .values(status="scheduled", remind_at=current + backoff, last_error=error_name[:120])
        )
    else:
        db.execute(
            update(BookmarkReminder)
            .where(BookmarkReminder.id == reminder_id, BookmarkReminder.status == "claiming")
            .values(status="failed", last_error=error_name[:120])
        )
    db.commit()


async def dispatch_due_reminders(bot_client, session_factory, *, now_utc: datetime | None = None) -> int:
    """Claim and send all due reminders; returns number sent."""
    with session_factory() as db:
        due = claim_due_reminders(db, now_utc=now_utc)
    sent_count = 0
    for item in due:
        text = f"⏰ Reminder\n\n{item['title'][:200]}\n{item['url']}"
        try:
            await bot_client.send_message(
                chat_id=item["telegram_id"],
                text=text,
                disable_web_page_preview=True,
            )
        except (TelegramError, OSError) as exc:
            logging.getLogger(__name__).warning(
                "Reminder delivery failed (%s)", type(exc).__name__
            )
            with session_factory() as db:
                mark_failed(db, item["id"], item["attempts"], type(exc).__name__, now_utc=now_utc)
        else:
            with session_factory() as db:
                mark_sent(db, item["id"], now_utc=now_utc)
            sent_count += 1
    return sent_count
