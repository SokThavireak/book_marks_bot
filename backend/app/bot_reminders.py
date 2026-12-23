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
MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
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
    elif choice == "dt":
        label = "Select date & time"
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
        if label == "Select date & time":
            return bookmark_id, "dt"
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
    lines = [f"⏰ Read later\n{item['title'][:120]}"]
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
        [
            Button("📅 Select date & time", callback_data=f"rm:dt:{bookmark_id}"),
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


def _format_utc_offset(dt: datetime) -> str:
    offset = dt.utcoffset()
    if offset is None:
        return "UTC"
    total_minutes = int(offset.total_seconds() // 60)
    sign = "+" if total_minutes >= 0 else "-"
    hours, minutes = divmod(abs(total_minutes), 60)
    return f"UTC{sign}{hours:02d}:{minutes:02d}"


def _format_hour_12(hour: int) -> str:
    suffix = "AM" if hour < 12 else "PM"
    h12 = hour % 12 or 12
    return f"{h12} {suffix}"


def resolve_local_datetime(
    year: int,
    month: int,
    day: int,
    hour: int,
    minute: int,
    tz_name: str,
    *,
    fold: int = 0,
    now_utc: datetime | None = None,
):
    """Validate and resolve a local wall-clock date/time in tz_name.

    Returns (utc_naive, local_dt, is_ambiguous, error_message).
    """
    if not (1 <= month <= 12) or not (0 <= hour <= 23) or not (0 <= minute <= 59):
        return None, None, False, "That date or time is invalid."
    try:
        max_day = calendar.monthrange(year, month)[1]
    except ValueError:
        return None, None, False, "That year or month is invalid."
    if not (1 <= day <= max_day):
        return None, None, False, f"{MONTH_NAMES[month - 1]} {year} only has {max_day} days."

    parsed = parse_timezone(tz_name)
    tz = parsed[1] if parsed else UTC
    label = parsed[0] if parsed else "UTC"

    dt0 = datetime(year, month, day, hour, minute, 0, tzinfo=tz, fold=0)
    dt1 = datetime(year, month, day, hour, minute, 0, tzinfo=tz, fold=1)
    utc0 = dt0.astimezone(UTC)
    utc1 = dt1.astimezone(UTC)
    rt0 = utc0.astimezone(tz)
    rt1 = utc1.astimezone(tz)
    want = (year, month, day, hour, minute)
    exists0 = (rt0.year, rt0.month, rt0.day, rt0.hour, rt0.minute) == want
    exists1 = (rt1.year, rt1.month, rt1.day, rt1.hour, rt1.minute) == want
    if not exists0 and not exists1:
        return (
            None,
            None,
            False,
            f"That local time does not exist in {label} because clocks spring forward for Daylight Saving Time. Choose another time.",
        )

    is_ambiguous = utc0 != utc1
    chosen_fold = 1 if (is_ambiguous and fold == 1) else 0
    local_dt = dt1 if chosen_fold == 1 else dt0
    utc_dt = (utc1 if chosen_fold == 1 else utc0).replace(tzinfo=None, microsecond=0)
    current = (now_utc or utcnow()).replace(tzinfo=None, microsecond=0)
    if utc_dt <= current:
        return None, local_dt, is_ambiguous, "That date and time is in the past. Please choose a future time."
    if utc_dt - current > timedelta(days=MAX_TOTAL_DAYS):
        return None, local_dt, is_ambiguous, "Reminder cannot be more than 10 years in the future."
    return utc_dt, local_dt, is_ambiguous, None


def dt_entry_response(db, uid: int, bookmark_id: int, *, now_utc: datetime | None = None):
    service.get_bookmark(db, uid, bookmark_id)
    user = db.get(User, uid)
    if not user or not user.timezone:
        return timezone_picker(bookmark_id, "dt")
    return dt_year_response(db, uid, bookmark_id, now_utc=now_utc)


def dt_year_response(db, uid: int, bookmark_id: int, base_year: int | None = None, *, now_utc: datetime | None = None):
    item = service.get_bookmark(db, uid, bookmark_id)
    user = db.get(User, uid)
    if not user or not user.timezone:
        return timezone_picker(bookmark_id, "dt")
    parsed = parse_timezone(user.timezone)
    tz = parsed[1] if parsed else UTC
    label = parsed[0] if parsed else "UTC"
    local_now = (now_utc or utcnow()).replace(tzinfo=UTC).astimezone(tz)
    min_year = local_now.year
    max_year = local_now.year + 10
    start = min_year if base_year is None else max(min_year, min(base_year, max_year))
    years = list(range(start, min(start + 4, max_year + 1)))
    rows = [
        [Button(str(y), callback_data=f"rm:dtm:{bookmark_id}:{y}") for y in years[i : i + 2]]
        for i in range(0, len(years), 2)
    ]
    nav = []
    if start > min_year:
        nav.append(Button("◀ Prev years", callback_data=f"rm:dty:{bookmark_id}:{max(min_year, start - 4)}"))
    if start + 4 <= max_year:
        nav.append(Button("Next years ▶", callback_data=f"rm:dty:{bookmark_id}:{start + 4}"))
    if nav:
        rows.append(nav)
    rows.append([Button("Cancel", callback_data=f"rm:menu:{bookmark_id}")])
    return (
        f"📅 Select date & time ({label})\n{item['title'][:120]}\n\nStep 1 of 5: Choose a year.",
        rows,
    )


def dt_month_response(db, uid: int, bookmark_id: int, year: int, *, now_utc: datetime | None = None):
    item = service.get_bookmark(db, uid, bookmark_id)
    user = db.get(User, uid)
    if not user or not user.timezone:
        return timezone_picker(bookmark_id, "dt")
    parsed = parse_timezone(user.timezone)
    tz = parsed[1] if parsed else UTC
    label = parsed[0] if parsed else "UTC"
    local_now = (now_utc or utcnow()).replace(tzinfo=UTC).astimezone(tz)
    if year < local_now.year or year > local_now.year + 10:
        return dt_year_response(db, uid, bookmark_id, now_utc=now_utc)
    start_month = local_now.month if year == local_now.year else 1
    months = list(range(start_month, 13))
    rows = [
        [
            Button(MONTH_NAMES[m - 1], callback_data=f"rm:dtd:{bookmark_id}:{year}:{m:02d}")
            for m in months[i : i + 3]
        ]
        for i in range(0, len(months), 3)
    ]
    rows.append(
        [
            Button("Back", callback_data=f"rm:dty:{bookmark_id}:{year}"),
            Button("Cancel", callback_data=f"rm:menu:{bookmark_id}"),
        ]
    )
    return (
        f"📅 Select date & time ({label})\n{item['title'][:120]}\n\nSelected year: {year}\nStep 2 of 5: Choose a month.",
        rows,
    )


def dt_day_response(db, uid: int, bookmark_id: int, year: int, month: int, *, now_utc: datetime | None = None):
    item = service.get_bookmark(db, uid, bookmark_id)
    user = db.get(User, uid)
    if not user or not user.timezone:
        return timezone_picker(bookmark_id, "dt")
    parsed = parse_timezone(user.timezone)
    tz = parsed[1] if parsed else UTC
    label = parsed[0] if parsed else "UTC"
    local_now = (now_utc or utcnow()).replace(tzinfo=UTC).astimezone(tz)
    if not (1 <= month <= 12) or year < local_now.year or year > local_now.year + 10:
        return dt_year_response(db, uid, bookmark_id, now_utc=now_utc)
    if year == local_now.year and month < local_now.month:
        return dt_month_response(db, uid, bookmark_id, year, now_utc=now_utc)
    max_day = calendar.monthrange(year, month)[1]
    start_day = local_now.day if (year == local_now.year and month == local_now.month) else 1
    days = list(range(start_day, max_day + 1))
    rows = [
        [
            Button(str(d), callback_data=f"rm:dth:{bookmark_id}:{year:04d}{month:02d}{d:02d}")
            for d in days[i : i + 7]
        ]
        for i in range(0, len(days), 7)
    ]
    rows.append(
        [
            Button("Back", callback_data=f"rm:dtm:{bookmark_id}:{year}"),
            Button("Cancel", callback_data=f"rm:menu:{bookmark_id}"),
        ]
    )
    return (
        f"📅 Select date & time ({label})\n{item['title'][:120]}\n\nSelected: {MONTH_NAMES[month - 1]} {year}\nStep 3 of 5: Choose a day.",
        rows,
    )


def _parse_ymd(ymd: str) -> tuple[int, int, int] | None:
    if not re.fullmatch(r"\d{8}", ymd or ""):
        return None
    y, m, d = int(ymd[:4]), int(ymd[4:6]), int(ymd[6:8])
    if not (1 <= m <= 12):
        return None
    if not (1 <= d <= calendar.monthrange(y, m)[1]):
        return None
    return y, m, d


def dt_hour_response(db, uid: int, bookmark_id: int, ymd: str, *, now_utc: datetime | None = None):
    item = service.get_bookmark(db, uid, bookmark_id)
    user = db.get(User, uid)
    if not user or not user.timezone:
        return timezone_picker(bookmark_id, "dt")
    parsed_ymd = _parse_ymd(ymd)
    if parsed_ymd is None:
        return dt_year_response(db, uid, bookmark_id, now_utc=now_utc)
    year, month, day = parsed_ymd
    parsed = parse_timezone(user.timezone)
    label = parsed[0] if parsed else "UTC"
    rows = [
        [
            Button(_format_hour_12(h), callback_data=f"rm:dtn:{bookmark_id}:{ymd}:{h:02d}")
            for h in range(row_start, row_start + 4)
        ]
        for row_start in range(0, 24, 4)
    ]
    rows.append(
        [
            Button("Back", callback_data=f"rm:dtd:{bookmark_id}:{year}:{month:02d}"),
            Button("Cancel", callback_data=f"rm:menu:{bookmark_id}"),
        ]
    )
    return (
        (
            f"📅 Select date & time ({label})\n{item['title'][:120]}\n\n"
            f"Selected date: {MONTH_NAMES[month - 1]} {day}, {year}\n"
            "Step 4 of 5: Choose an hour (AM/PM)."
        ),
        rows,
    )


def dt_minute_response(db, uid: int, bookmark_id: int, ymd: str, hour: int, *, now_utc: datetime | None = None):
    item = service.get_bookmark(db, uid, bookmark_id)
    user = db.get(User, uid)
    if not user or not user.timezone:
        return timezone_picker(bookmark_id, "dt")
    parsed_ymd = _parse_ymd(ymd)
    if parsed_ymd is None or not (0 <= hour <= 23):
        return dt_year_response(db, uid, bookmark_id, now_utc=now_utc)
    year, month, day = parsed_ymd
    parsed = parse_timezone(user.timezone)
    label = parsed[0] if parsed else "UTC"
    rows = [
        [
            Button(f":{m:02d}", callback_data=f"rm:dtok:{bookmark_id}:{ymd}{hour:02d}{m:02d}")
            for m in (0, 15, 30, 45)
        ],
        [
            Button("00–09", callback_data=f"rm:dtnr:{bookmark_id}:{ymd}:{hour:02d}:0"),
            Button("10–19", callback_data=f"rm:dtnr:{bookmark_id}:{ymd}:{hour:02d}:1"),
            Button("20–29", callback_data=f"rm:dtnr:{bookmark_id}:{ymd}:{hour:02d}:2"),
        ],
        [
            Button("30–39", callback_data=f"rm:dtnr:{bookmark_id}:{ymd}:{hour:02d}:3"),
            Button("40–49", callback_data=f"rm:dtnr:{bookmark_id}:{ymd}:{hour:02d}:4"),
            Button("50–59", callback_data=f"rm:dtnr:{bookmark_id}:{ymd}:{hour:02d}:5"),
        ],
        [
            Button("Back", callback_data=f"rm:dth:{bookmark_id}:{ymd}"),
            Button("Cancel", callback_data=f"rm:menu:{bookmark_id}"),
        ],
    ]
    return (
        (
            f"📅 Select date & time ({label})\n{item['title'][:120]}\n\n"
            f"Selected: {MONTH_NAMES[month - 1]} {day}, {year} · {_format_hour_12(hour)}\n"
            "Step 5 of 5: Choose a minute (or pick a range for any minute 00–59)."
        ),
        rows,
    )


def dt_minute_range_response(
    db, uid: int, bookmark_id: int, ymd: str, hour: int, tens: int, *, now_utc: datetime | None = None
):
    item = service.get_bookmark(db, uid, bookmark_id)
    user = db.get(User, uid)
    if not user or not user.timezone:
        return timezone_picker(bookmark_id, "dt")
    parsed_ymd = _parse_ymd(ymd)
    if parsed_ymd is None or not (0 <= hour <= 23) or not (0 <= tens <= 5):
        return dt_year_response(db, uid, bookmark_id, now_utc=now_utc)
    year, month, day = parsed_ymd
    parsed = parse_timezone(user.timezone)
    label = parsed[0] if parsed else "UTC"
    start = tens * 10
    rows = [
        [
            Button(f":{m:02d}", callback_data=f"rm:dtok:{bookmark_id}:{ymd}{hour:02d}{m:02d}")
            for m in range(start, start + 5)
        ],
        [
            Button(f":{m:02d}", callback_data=f"rm:dtok:{bookmark_id}:{ymd}{hour:02d}{m:02d}")
            for m in range(start + 5, start + 10)
        ],
        [
            Button("Back", callback_data=f"rm:dtn:{bookmark_id}:{ymd}:{hour:02d}"),
            Button("Cancel", callback_data=f"rm:menu:{bookmark_id}"),
        ],
    ]
    return (
        (
            f"📅 Select date & time ({label})\n{item['title'][:120]}\n\n"
            f"Selected: {MONTH_NAMES[month - 1]} {day}, {year} · {_format_hour_12(hour)}\n"
            f"Choose exact minute ({start:02d}–{start + 9:02d}):"
        ),
        rows,
    )


def dt_confirm_response(
    db, uid: int, bookmark_id: int, stamp: str, fold: int = 0, *, now_utc: datetime | None = None
):
    item = service.get_bookmark(db, uid, bookmark_id)
    user = db.get(User, uid)
    if not user or not user.timezone:
        return timezone_picker(bookmark_id, "dt")
    if not re.fullmatch(r"\d{12}", stamp or ""):
        return dt_year_response(db, uid, bookmark_id, now_utc=now_utc)
    year, month, day, hour, minute = (
        int(stamp[0:4]),
        int(stamp[4:6]),
        int(stamp[6:8]),
        int(stamp[8:10]),
        int(stamp[10:12]),
    )
    ymd = stamp[:8]
    utc_naive, local_dt, is_ambiguous, err = resolve_local_datetime(
        year, month, day, hour, minute, user.timezone, fold=fold, now_utc=now_utc
    )
    if err is not None:
        edit_rows = [
            [
                Button("Edit time", callback_data=f"rm:dth:{bookmark_id}:{ymd}")
                if _parse_ymd(ymd) is not None
                else Button("Edit year", callback_data=f"rm:dty:{bookmark_id}:{year}"),
                Button("Edit date", callback_data=f"rm:dtd:{bookmark_id}:{year}:{month:02d}")
                if (1 <= month <= 12)
                else Button("Cancel", callback_data=f"rm:menu:{bookmark_id}"),
            ],
            [Button("Cancel", callback_data=f"rm:menu:{bookmark_id}")],
        ]
        return f"⏰ Select date & time\n{item['title'][:120]}\n\n⚠️ {err}", edit_rows

    epoch = int(utc_naive.replace(tzinfo=UTC).timestamp())
    parsed = parse_timezone(user.timezone)
    tz_label = parsed[0] if parsed else "UTC"
    when = local_dt.strftime("%a, %b %d, %Y at %I:%M %p") + f" ({tz_label})"
    lines = [
        "⏰ Confirm reminder (Date & time)",
        "",
        item["title"][:120],
        f"📅 {when}",
    ]
    rows = [[Button("✅ Confirm reminder", callback_data=f"rm:confirm:{bookmark_id}:{epoch}")]]
    if is_ambiguous:
        offset_str = _format_utc_offset(local_dt)
        tz_abbr = local_dt.tzname() or offset_str
        which = "2nd occurrence" if fold == 1 else "1st occurrence"
        alt_fold = 0 if fold == 1 else 1
        alt_label = "Use 1st occurrence (DST)" if alt_fold == 0 else "Use 2nd occurrence (Standard)"
        lines.append(
            f"\nℹ️ Note: Because clocks fall back for Daylight Saving Time, this local time occurs twice. "
            f"Using {which} ({tz_abbr}, {offset_str})."
        )
        rows.append([Button(alt_label, callback_data=f"rm:dtok:{bookmark_id}:{stamp}:{alt_fold}")])
    rows.append(
        [
            Button("Edit date", callback_data=f"rm:dtd:{bookmark_id}:{year}:{month:02d}"),
            Button("Edit time", callback_data=f"rm:dth:{bookmark_id}:{ymd}"),
        ]
    )
    rows.append(
        [
            Button("Edit year", callback_data=f"rm:dty:{bookmark_id}:{year}"),
            Button("Cancel", callback_data=f"rm:menu:{bookmark_id}"),
        ]
    )
    return "\n".join(lines), rows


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


def list_upcoming_reminders(db, uid: int) -> list[dict]:
    """Return all owner-only active scheduled/claiming reminders joined with existing bookmarks."""
    user = db.get(User, uid)
    tz_name = (user.timezone if user else None) or "UTC"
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
            BookmarkReminder.status.in_(("scheduled", "claiming")),
        )
        .order_by(BookmarkReminder.remind_at.asc(), BookmarkReminder.id.asc())
    ).all()
    return [
        {
            "id": r.id,
            "bookmark_id": r.bookmark_id,
            "title": r.title,
            "url": r.url,
            "remind_at": r.remind_at.replace(tzinfo=UTC).isoformat(),
            "local_time": format_local_time(r.remind_at, tz_name),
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
        .join(User, User.id == BookmarkReminder.user_id)
        .where(
            BookmarkReminder.status == "scheduled",
            BookmarkReminder.remind_at <= current,
            User.telegram_id.is_not(None),
            User.telegram_id > 0,
        )
        .order_by(BookmarkReminder.remind_at)
        .limit(limit)
    )
    if dialect == "postgresql":
        query = query.with_for_update(of=BookmarkReminder, skip_locked=True)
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
