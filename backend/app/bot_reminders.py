"""F1 — Remind me: timezone-aware bookmark reminders with safe multi-worker claiming.

Delivery semantics for ambiguous confirmation:
If Telegram may have accepted `send_message` over the network but the worker crashes or times
out before receiving confirmation, the reminder row remains in `status='claiming'` with
`claimed_at` recorded. Workers do NOT blindly auto-reclaim `claiming` rows, favoring
at-most-once delivery over duplicate spam. Bounded retries (MAX_ATTEMPTS=3) apply only when
`send_message` raises an explicit delivery error before confirmation.
"""

import calendar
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
UNIT_PROMPT_PREFIX = "Reply with the number of "
UNITS = (
    ("y", "year", "years", "Year", 10),
    ("m", "month", "months", "Month", 120),
    ("d", "day", "days", "Day", 3650),
    ("h", "hour", "hours", "Hr", 8760),
    ("n", "minute", "minutes", "Min", 525600),
)
UNIT_BY_CODE = {u[0]: u for u in UNITS}
UNIT_BY_SINGULAR = {u[1]: u[0] for u in UNITS}
ZERO_SPEC = "y0m0d0h0n0"
MAX_TOTAL_DAYS = 3653  # ~10 years upper bound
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


def parse_offset_spec(spec: str) -> dict[str, int] | None:
    match = re.fullmatch(r"y(\d{1,2})m(\d{1,3})d(\d{1,4})h(\d{1,4})n(\d{1,6})", spec or "")
    if not match:
        return None
    values = dict(zip(("y", "m", "d", "h", "n"), (int(g) for g in match.groups()), strict=True))
    for code, _, _, _, limit in UNITS:
        if not 0 <= values[code] <= limit:
            return None
    return values


def format_offset_spec(values: dict[str, int]) -> str:
    return f"y{values['y']}m{values['m']}d{values['d']}h{values['h']}n{values['n']}"


def format_offset_summary(values: dict[str, int]) -> str:
    parts = []
    for code, singular, plural, _, _ in UNITS:
        val = values[code]
        if val:
            parts.append(f"{val} {singular if val == 1 else plural}")
    return ", ".join(parts)


def parse_offset_summary(summary: str) -> dict[str, int]:
    values = {"y": 0, "m": 0, "d": 0, "h": 0, "n": 0}
    if not summary or summary.strip().lower() == "none":
        return values
    for raw_num, unit_word in re.findall(r"(\d+)\s+(year|month|day|hour|minute)s?", summary.lower()):
        code = UNIT_BY_SINGULAR.get(unit_word)
        if code:
            values[code] = int(raw_num)
    return values


def compute_custom_remind_at(values: dict[str, int], tz_name: str, *, now_utc: datetime | None = None) -> datetime:
    """Compute naive UTC datetime from relative Y/M/D/H/Min with local calendar end-of-month clamping."""
    if sum(values.values()) <= 0:
        raise ValueError("Choose at least one non-zero time unit.")
    current = (now_utc or utcnow()).replace(tzinfo=UTC)
    parsed = parse_timezone(tz_name)
    tz = parsed[1] if parsed else UTC
    local_now = current.astimezone(tz)

    total_months = (local_now.month - 1) + values["y"] * 12 + values["m"]
    target_year = local_now.year + total_months // 12
    target_month = (total_months % 12) + 1
    max_day = calendar.monthrange(target_year, target_month)[1]
    clamped_day = min(local_now.day, max_day)
    anchored = local_now.replace(year=target_year, month=target_month, day=clamped_day, microsecond=0)
    target = anchored + timedelta(days=values["d"], hours=values["h"], minutes=values["n"])
    target_utc = target.astimezone(UTC).replace(tzinfo=None, microsecond=0)
    if target_utc - current.replace(tzinfo=None, microsecond=0) > timedelta(days=MAX_TOTAL_DAYS):
        raise ValueError("Reminder cannot be more than 10 years in the future.")
    return target_utc


def parse_unit_value(unit: str, raw: str) -> tuple[int | None, str | None]:
    meta = UNIT_BY_CODE.get(unit)
    if meta is None:
        return None, "Unsupported unit."
    _, _, plural, _, limit = meta
    cleaned = (raw or "").strip()
    if not re.fullmatch(r"\d{1,7}", cleaned):
        return None, f"Enter a whole number between 0 and {limit} for {plural}."
    val = int(cleaned)
    if val < 0 or val > limit:
        return None, f"Enter a whole number between 0 and {limit} for {plural}."
    return val, None


def unit_prompt_response(bookmark_id: int, unit: str, spec: str, error: str = ""):
    meta = UNIT_BY_CODE[unit]
    _, singular, plural, _, limit = meta
    values = parse_offset_spec(spec) or parse_offset_spec(ZERO_SPEC)
    current_summary = format_offset_summary(values) or "none"
    text = (
        f"{UNIT_PROMPT_PREFIX}{plural} (0 to clear, max {limit}).\n"
        f"Bookmark #{bookmark_id} · Unit: {singular} · Current: {current_summary}"
    )
    if error:
        text += f"\n\n{error}"
    return text


def parse_unit_prompt_reply(prompt: str) -> tuple[int, str, str] | None:
    lines = (prompt or "").split("\n", 2)
    if len(lines) < 2:
        return None
    match = re.fullmatch(
        r"Bookmark #([1-9][0-9]{0,17}) · Unit: (year|month|day|hour|minute) · Current: (.+)",
        lines[1].strip(),
    )
    if not match:
        return None
    bookmark_id = int(match[1])
    unit_code = UNIT_BY_SINGULAR[match[2]]
    values = parse_offset_summary(match[3])
    return bookmark_id, unit_code, format_offset_spec(values)


def timezone_prompt_response(bookmark_id: int, choice: str, error: str = "") -> str:
    if choice == "1h":
        label = "In 1 hour"
    elif choice == "tm":
        label = "Tomorrow morning"
    elif choice.startswith("c:"):
        values = parse_offset_spec(choice[2:]) or parse_offset_spec(ZERO_SPEC)
        label = format_offset_summary(values) or "none"
    else:
        label = choice
    text = f"{TIMEZONE_PROMPT}\nBookmark #{bookmark_id} · Reminder: {label}"
    if error:
        text += f"\n\n{error}"
    return text


def parse_timezone_prompt_reply(prompt: str) -> tuple[int, str] | None:
    lines = (prompt or "").split("\n", 2)
    if len(lines) < 2:
        return None
    line = lines[1].strip()
    if match := re.fullmatch(r"Bookmark #([1-9][0-9]{0,17}) · Reminder: (.+)", line):
        bookmark_id = int(match[1])
        label = match[2].strip()
        if label == "In 1 hour":
            return bookmark_id, "1h"
        if label == "Tomorrow morning":
            return bookmark_id, "tm"
        return bookmark_id, f"c:{format_offset_spec(parse_offset_summary(label))}"
    if line.startswith("Reminder #"):
        spec = line.removeprefix("Reminder #")
        if ":" in spec:
            raw_id, choice = spec.split(":", 1)
            if raw_id.isdigit():
                return int(raw_id), choice
    return None


def unit_action_menu(db, uid: int, bookmark_id: int, unit: str, spec: str):
    item = service.get_bookmark(db, uid, bookmark_id)
    meta = UNIT_BY_CODE[unit]
    _, singular, plural, _, _ = meta
    values = parse_offset_spec(spec) or parse_offset_spec(ZERO_SPEC)
    val = values[unit]
    cleared = dict(values)
    cleared[unit] = 0
    current_unit = f"{val} {singular if val == 1 else plural}" if val else "none"
    total_summary = format_offset_summary(values) or "none"
    text = (
        f"⏰ Edit {singular}\n{item['title'][:120]}\n\n"
        f"Current {singular}: {current_unit}\n"
        f"Selected total: {total_summary}"
    )
    rows = [
        [
            Button(f"Edit {singular}", callback_data=f"rm:unit:{bookmark_id}:{unit}:{spec}"),
            Button(f"Cancel {singular}", callback_data=f"rm:cmenu:{bookmark_id}:{format_offset_spec(cleared)}"),
        ],
        [Button("Back", callback_data=f"rm:cmenu:{bookmark_id}:{spec}")],
    ]
    return text, rows


def custom_menu_response(
    db, uid: int, bookmark_id: int, spec: str = ZERO_SPEC, *, error: str = "", now_utc: datetime | None = None
):
    item = service.get_bookmark(db, uid, bookmark_id)
    user = db.get(User, uid)
    values = parse_offset_spec(spec)
    if values is None:
        values = parse_offset_spec(ZERO_SPEC)
        spec = ZERO_SPEC
    tz_name = user.timezone if user else None
    has_any = sum(values.values()) > 0
    if has_any and not tz_name:
        return timezone_picker(bookmark_id, f"c:{spec}")

    lines = [f"⏰ Custom reminder\n{item['title'][:120]}"]
    rows = []
    if has_any:
        summary = format_offset_summary(values)
        try:
            target = compute_custom_remind_at(values, tz_name or "UTC", now_utc=now_utc)
        except ValueError as exc:
            error = str(exc)
            target = None
        lines.append(f"\nSelected: {summary}")
        if target is not None:
            when = format_local_time(target, tz_name or "UTC")
            epoch = int(target.replace(tzinfo=UTC).timestamp())
            lines.append(f"📅 {when}")
            rows.append([Button("✅ Confirm reminder", callback_data=f"rm:confirm:{bookmark_id}:{epoch}")])
    else:
        lines.append("\nPick one or more units below to build your reminder time.")
    if error:
        lines.append(f"\n⚠️ {error}")

    unit_buttons = []
    for code, singular, _, short_label, _ in UNITS:
        val = values[code]
        if val:
            unit_buttons.append(
                Button(f"Change {singular} ({val})", callback_data=f"rm:uchoose:{bookmark_id}:{code}:{spec}")
            )
        else:
            unit_buttons.append(
                Button(short_label, callback_data=f"rm:unit:{bookmark_id}:{code}:{spec}")
            )
    rows.append(unit_buttons[:3])
    rows.append(unit_buttons[3:])
    rows.append([Button("Cancel draft", callback_data=f"rm:menu:{bookmark_id}")])
    return "\n".join(lines), rows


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
        ],
        [
            Button("Year", callback_data=f"rm:unit:{bookmark_id}:y:{ZERO_SPEC}"),
            Button("Month", callback_data=f"rm:unit:{bookmark_id}:m:{ZERO_SPEC}"),
            Button("Day", callback_data=f"rm:unit:{bookmark_id}:d:{ZERO_SPEC}"),
        ],
        [
            Button("Hr", callback_data=f"rm:unit:{bookmark_id}:h:{ZERO_SPEC}"),
            Button("Min", callback_data=f"rm:unit:{bookmark_id}:n:{ZERO_SPEC}"),
        ],
    ]
    if current is not None:
        when = format_local_time(current.remind_at, tz_name or "UTC")
        lines.append(f"\nCurrent reminder: {when}\nChoose a new time to reschedule or cancel below.")
        rows.append([Button("❌ Cancel reminder", callback_data=f"rm:cancel:{bookmark_id}")])
    rows.append([Button("Back", callback_data=f"card:{bookmark_id}")])
    return "\n".join(lines), rows


def timezone_picker(bookmark_id: int, choice: str):
    is_custom = choice.startswith("c:")
    rows = [
        [Button(label, callback_data=f"rm:tz:{bookmark_id}:{choice}:{idx if is_custom else tz_val}")]
        for idx, (tz_val, label) in enumerate(QUICK_TIMEZONES)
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


def list_due_notifications(db, uid: int, *, now_utc: datetime | None = None, limit: int = 25) -> list[dict]:
    """Return owner-only due reminders for dashboard notifications (excluding deleted/cancelled)."""
    current = (now_utc or utcnow()).replace(tzinfo=None)
    rows = db.execute(
        select(
            BookmarkReminder.id,
            BookmarkReminder.bookmark_id,
            BookmarkReminder.remind_at,
            BookmarkReminder.status,
            Bookmark.title,
            Bookmark.url,
        )
        .join(Bookmark, Bookmark.id == BookmarkReminder.bookmark_id)
        .where(
            BookmarkReminder.user_id == uid,
            Bookmark.user_id == uid,
            BookmarkReminder.status.in_(("scheduled", "claiming", "sent", "failed")),
            BookmarkReminder.remind_at <= current,
        )
        .order_by(BookmarkReminder.remind_at.desc(), BookmarkReminder.id.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": r.id,
            "bookmark_id": r.bookmark_id,
            "title": r.title,
            "url": r.url,
            "remind_at": r.remind_at.replace(tzinfo=UTC).isoformat(),
            "status": r.status,
        }
        for r in rows
    ]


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
