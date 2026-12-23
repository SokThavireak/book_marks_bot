"""Focused tests for F1 (Remind me), F2 (Batch save), and F3 (Share selected links)."""

import asyncio
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app import auth, bot, bot_reminders, bot_share, service
from app.db import Base
from app.models import BookmarkReminder, User
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from telegram import MessageEntity
from telegram.error import TelegramError

PASSWORD = "correct horse battery staple"


@pytest.fixture
def env(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'tools.db'}", connect_args={"check_same_thread": False}
    )

    @event.listens_for(engine, "connect")
    def fk(conn, _):
        conn.execute("pragma foreign_keys=on")

    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    Base.metadata.create_all(engine)
    with sessions() as db:
        service.seed_categories(db)
        for tg_id, name in ((101, "alice"), (202, "bob")):
            u = service.get_or_create_user(db, tg_id, name, name.title())
            assert auth.set_up_password(db, auth.issue_token(db, u.id), name, PASSWORD)
    monkeypatch.setattr(bot, "SessionLocal", sessions)
    monkeypatch.setattr(bot, "fetch_metadata", lambda url: bot.PageMetadata())
    monkeypatch.setattr(bot.bot_video, "fetch_metadata", lambda url: bot.PageMetadata())
    yield sessions
    engine.dispose()


def send(
    text="",
    *,
    user=101,
    callback=None,
    caption=False,
    entities=(),
    reply_to=None,
    update_id=None,
):
    message = SimpleNamespace(
        text=None if caption else text,
        caption=text if caption else None,
        entities=() if caption else entities,
        caption_entities=entities if caption else (),
        reply_text=AsyncMock(return_value=SimpleNamespace(message_id=77)),
        video=None,
        reply_to_message=reply_to,
        reply_markup=None,
    )
    query = (
        None
        if callback is None
        else SimpleNamespace(data=callback, answer=AsyncMock(), edit_message_text=AsyncMock())
    )
    update = SimpleNamespace(
        update_id=update_id,
        effective_message=message,
        callback_query=query,
        effective_user=SimpleNamespace(id=user, first_name="Alice", username="alice"),
        effective_chat=SimpleNamespace(type="private", id=user),
    )
    context = SimpleNamespace(bot_data={}, bot=SimpleNamespace(id=405))
    asyncio.run(bot.handle(update, context))
    return query.edit_message_text if (query and query.edit_message_text.await_count) else message.reply_text, message.reply_text


# ---- F1: Remind me ----


def test_f1_remind_me_timezone_confirm_reschedule_and_cancel(env):
    reply, _ = send("https://docs.python.org/3/tutorial/")
    buttons = [b for row in reply.await_args.kwargs["reply_markup"].inline_keyboard for b in row]
    remind_cb = next(b.callback_data for b in buttons if b.text == "⏰ Read later")
    item_id = int(remind_cb.split(":")[2])

    # Existing bookmark view (card:{id}) also exposes Remind me
    card_call, _ = send(callback=f"card:{item_id}")
    card_cbs = [b.callback_data for row in card_call.await_args.kwargs["reply_markup"].inline_keyboard for b in row]
    assert f"rm:menu:{item_id}" in card_cbs

    # Menu offers In 1 hour and Tomorrow morning
    menu_call, _ = send(callback=remind_cb)
    menu_texts = [b.text for row in menu_call.await_args.kwargs["reply_markup"].inline_keyboard for b in row]
    assert "In 1 hour" in menu_texts and "Tomorrow morning" in menu_texts

    # Unknown timezone prompts once and saves it
    tz_call, _ = send(callback=f"rm:pick:{item_id}:tm")
    assert "timezone" in tz_call.await_args.args[0].lower()
    confirm_prompt, _ = send(callback=f"rm:tz:{item_id}:tm:UTC+07:00")
    assert "09:00 AM (UTC+07:00)" in confirm_prompt.await_args.args[0]
    confirm_cb = confirm_prompt.await_args.kwargs["reply_markup"].inline_keyboard[0][0].callback_data
    assert confirm_cb.startswith(f"rm:confirm:{item_id}:")

    # Saved timezone is reused without asking again
    with env() as db:
        u = db.scalar(select(User).where(User.telegram_id == 101))
        assert u.timezone == "UTC+07:00"

    # Repeated taps leave only one active reminder per user and bookmark
    send(callback=confirm_cb)
    send(callback=confirm_cb)
    with env() as db:
        uid = service.get_or_create_user(db, 101).id
        active = db.scalars(
            select(BookmarkReminder).where(
                BookmarkReminder.user_id == uid,
                BookmarkReminder.bookmark_id == item_id,
                BookmarkReminder.status == "scheduled",
            )
        ).all()
        assert len(active) == 1

    # Reschedule to In 1 hour keeps 1 active reminder
    one_hour_prompt, _ = send(callback=f"rm:pick:{item_id}:1h")
    one_hour_cb = one_hour_prompt.await_args.kwargs["reply_markup"].inline_keyboard[0][0].callback_data
    send(callback=one_hour_cb)
    with env() as db:
        uid = service.get_or_create_user(db, 101).id
        active = db.scalars(
            select(BookmarkReminder).where(
                BookmarkReminder.user_id == uid,
                BookmarkReminder.bookmark_id == item_id,
                BookmarkReminder.status == "scheduled",
            )
        ).all()
        assert len(active) == 1

    # Cancel prevents dispatch
    send(callback=f"rm:cancel:{item_id}")
    with env() as db:
        assert bot_reminders.claim_due_reminders(db, now_utc=bot_reminders.utcnow() + timedelta(days=5)) == []


def test_f1_worker_safe_concurrent_claim_deleted_skip_and_bounded_retries(env):
    with env() as db:
        uid = service.get_or_create_user(db, 101).id
        item, _ = service.create_bookmark(db, uid, "https://example.org/read-later", title="Read Later Guide")
        deleted_item, _ = service.create_bookmark(db, uid, "https://example.org/gone", title="Gone")
        due_time = bot_reminders.utcnow() - timedelta(minutes=2)
        bot_reminders.schedule_reminder(db, uid, item["id"], due_time)
        bot_reminders.schedule_reminder(db, uid, deleted_item["id"], due_time)
        # Deleting bookmark cascades/skips reminder
        service.delete_bookmark(db, uid, deleted_item["id"])

    # Two workers claiming at once: only the first gets the job
    with env() as db1, env() as db2:
        first_claim = bot_reminders.claim_due_reminders(db1)
        second_claim = bot_reminders.claim_due_reminders(db2)
        assert len(first_claim) == 1
        assert second_claim == []
        assert first_claim[0]["url"] == "https://example.org/read-later"
        # Reset to scheduled to test full dispatch + bounded retries
        row = db1.get(BookmarkReminder, first_claim[0]["id"])
        row.status = "scheduled"
        row.attempts = 0
        db1.commit()

    # Failing Telegram delivery retries up to MAX_ATTEMPTS (3) then marks failed
    failing_bot = SimpleNamespace(send_message=AsyncMock(side_effect=TelegramError("network")))
    now_t = bot_reminders.utcnow()
    for step in range(bot_reminders.MAX_ATTEMPTS):
        asyncio.run(bot_reminders.dispatch_due_reminders(failing_bot, env, now_utc=now_t + timedelta(minutes=step * 10)))
    assert failing_bot.send_message.await_count == bot_reminders.MAX_ATTEMPTS
    with env() as db:
        row = db.scalar(select(BookmarkReminder))
        assert row.status == "failed" and row.attempts == bot_reminders.MAX_ATTEMPTS

    # Successful dispatch sends title and original URL to owner private chat
    with env() as db:
        row = db.scalar(select(BookmarkReminder))
        row.status = "scheduled"
        row.attempts = 0
        row.remind_at = bot_reminders.utcnow() - timedelta(seconds=10)
        db.commit()
    ok_bot = SimpleNamespace(send_message=AsyncMock())
    sent = asyncio.run(bot_reminders.dispatch_due_reminders(ok_bot, env))
    assert sent == 1
    sent_kwargs = ok_bot.send_message.await_args.kwargs
    assert sent_kwargs["chat_id"] == 101
    assert "Read Later Guide" in sent_kwargs["text"]
    assert "https://example.org/read-later" in sent_kwargs["text"]


# ---- F2: Batch save ----


def test_f2_batch_save_counts_isolation_hidden_links_retry_and_idempotency(env, monkeypatch):
    # Another user saves the same URLs first — must NOT affect Alice's counts
    send("https://example.org/one https://example.org/two", user=202)
    # Alice already saved 2 URLs before the batch
    send("https://example.org/a1 https://example.org/a2", user=101)

    # Simulate a per-URL save error on one URL to verify successful saves are preserved and retry is identified
    real_create = service.create_bookmark

    def flaky_create(db, uid, url, **kwargs):
        if "will-fail" in url:
            raise service.ServiceError(500, "Temporary storage error")
        return real_create(db, uid, url, **kwargs)

    monkeypatch.setattr(service, "create_bookmark", flaky_create)

    # Batch with 4 new distinct URLs (including caption + hidden TEXT_LINK + duplicate) + 2 already saved + 1 failing
    hidden = [
        SimpleNamespace(type=MessageEntity.TEXT_LINK, url="https://example.org/hidden4"),
    ]
    text = (
        "https://example.org/one https://example.org/two https://example.org/three "
        "https://example.org/one https://example.org/a1 https://example.org/a2 "
        "https://example.org/will-fail"
    )
    reply, _ = send(text, user=101, caption=True, entities=hidden, update_id=9001)
    summary = reply.await_args.args[0]
    assert "4 saved · 2 already in your bookmarks." in summary
    assert "https://example.org/will-fail" in summary

    # Repeated delivery of the same Telegram update_id sends NO second summary and creates NO duplicates
    dup_reply, _ = send(text, user=101, caption=True, entities=hidden, update_id=9001)
    dup_reply.assert_not_awaited()
    with env() as db:
        uid = service.get_or_create_user(db, 101).id
        _, total = service.list_bookmarks(db, uid, limit=50)
        assert total == 6


# ---- F3: Share selected links ----


def test_f3_share_selected_links_across_pages_split_and_recheck(env):
    with env() as db:
        uid = service.get_or_create_user(db, 101).id
        folder = service.create_category(db, uid, "Reading List")
        created_ids = []
        for i in range(1, 11):
            item, _ = service.create_bookmark(
                db,
                uid,
                f"https://example.org/article-{i}",
                title=f"Article Number {i}",
                description=f"Detailed private note for article {i}.",
                category_id=folder["id"] if i <= 3 else None,
            )
            created_ids.append(item["id"])

    # Action appears in All bookmarks and inside collections
    all_reply, _ = send("/bookmarks")
    assert any(
        (b.callback_data or "").startswith("share:open:all:")
        for row in all_reply.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
    )
    # Open share mode from All bookmarks: Notes off by default
    open_call, _ = send(callback="share:open:all:0")
    assert "Notes: Off" in open_call.await_args.args[0]
    assert "Selected: 0" in open_call.await_args.args[0]

    # Select item on page 0, navigate to page 1, select another item -> count is 2 across pages
    first_id, second_id = created_ids[-1], created_ids[0]  # newest first: page 0 vs page 1
    p0_call, _ = send(callback=f"share:toggle:{first_id}:0")
    assert "Selected: 1" in p0_call.await_args.args[0]
    p1_call, _ = send(callback="share:page:1")
    assert "Selected: 1" in p1_call.await_args.args[0]
    p1_sel, _ = send(callback=f"share:toggle:{second_id}:1")
    assert "Selected: 2" in p1_sel.await_args.args[0]

    # Preview shows titles + original URLs without notes by default
    prev_call, _ = send(callback="share:preview")
    prev_text = prev_call.await_args.args[0]
    assert f"https://example.org/article-{10}" in prev_text
    assert f"https://example.org/article-{1}" in prev_text
    assert "Detailed private note" not in prev_text
    confirm_cb = next(
        b.callback_data
        for row in prev_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
        if (b.callback_data or "").startswith("share:confirm:")
    )

    # Mutate one selected bookmark before Confirm -> must show revised preview instead of sending stale text
    with env() as db:
        uid = service.get_or_create_user(db, 101).id
        service.update_bookmark(db, uid, second_id, title="Updated Article One")
    recheck_call, raw_reply = send(callback=confirm_cb)
    assert "changed or disappeared" in recheck_call.await_args.args[0].lower()
    assert "Updated Article One" in recheck_call.await_args.args[0]
    raw_reply.assert_not_awaited()

    # Old confirm button from before the mutation still cannot send after revised preview
    stale_call, stale_reply = send(callback=confirm_cb)
    assert "older preview" in stale_call.await_args.args[0].lower()
    stale_reply.assert_not_awaited()

    # Confirming the revised preview with its bound token sends the final shareable message in private chat
    revised_confirm_cb = next(
        b.callback_data
        for row in recheck_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
        if (b.callback_data or "").startswith("share:confirm:")
    )
    final_edit, final_reply = send(callback=revised_confirm_cb)
    assert "Ready to forward" in final_edit.await_args.args[0]
    assert final_reply.await_count == 1
    assert "Updated Article One" in final_reply.await_args.args[0]
    assert "https://example.org/article-1" in final_reply.await_args.args[0]

    # Multi-message split keeps each title with its URL
    items = [
        {"id": i, "title": f"Long Title {i} " + ("x" * 60), "url": f"https://example.org/u/{i}", "description": None}
        for i in range(1, 6)
    ]
    chunks = bot_share.build_share_messages(items, include_notes=False, max_chars=240)
    assert len(chunks) >= 2
    for i in range(1, 6):
        containing = [c for c in chunks if f"Long Title {i}" in c]
        assert len(containing) == 1
        assert f"https://example.org/u/{i}" in containing[0]


def test_f1_concurrent_inserts_and_taps_during_claiming_enforce_single_active_reminder(env):
    from concurrent.futures import ThreadPoolExecutor

    with env() as db:
        uid = service.get_or_create_user(db, 101).id
        item, _ = service.create_bookmark(db, uid, "https://example.org/race", title="Race Test")
        item_id = item["id"]

    target = bot_reminders.utcnow() + timedelta(hours=1)

    def worker_schedule(offset_minutes: int):
        with env() as db:
            return bot_reminders.schedule_reminder(
                db, uid, item_id, target + timedelta(minutes=offset_minutes)
            ).id

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(worker_schedule, 0)
        f2 = pool.submit(worker_schedule, 5)
        f1.result()
        f2.result()

    with env() as db:
        active = db.scalars(
            select(BookmarkReminder).where(
                BookmarkReminder.user_id == uid,
                BookmarkReminder.bookmark_id == item_id,
                BookmarkReminder.status.in_(("scheduled", "claiming")),
            )
        ).all()
        assert len(active) == 1
        # Simulate active dispatch (status='claiming') and repeated tap during dispatch
        active[0].status = "claiming"
        db.commit()
        during_dispatch = bot_reminders.schedule_reminder(db, uid, item_id, target + timedelta(hours=2))
        assert during_dispatch.id == active[0].id
        active_after = db.scalars(
            select(BookmarkReminder).where(
                BookmarkReminder.user_id == uid,
                BookmarkReminder.bookmark_id == item_id,
                BookmarkReminder.status.in_(("scheduled", "claiming")),
            )
        ).all()
        assert len(active_after) == 1


def test_f2_mixed_batch_failed_facebook_reel_and_successful_regular_url(env, monkeypatch):
    # Pre-save one regular URL
    send("https://example.org/already-there", user=101)

    def fail_video(db, uid, url, **kwargs):
        raise service.ServiceError(500, "Facebook reel capture failed")

    monkeypatch.setattr(bot.video_review, "capture_video", fail_video)

    reply, _ = send(
        "https://www.facebook.com/reel/999888777 https://example.org/new-article https://example.org/already-there",
        user=101,
        update_id=9555,
    )
    text = reply.await_args.args[0]
    assert "1 saved · 1 already in your bookmarks." in text
    assert "https://www.facebook.com/reel/999888777" in text
    assert "Failed to save" in text


def test_f3_paged_preview_shows_all_splits_including_final_message_and_blocks_old_confirm(env):
    with env() as db:
        uid = service.get_or_create_user(db, 101).id
        ids = []
        for i in range(1, 33):
            item, _ = service.create_bookmark(
                db,
                uid,
                f"https://example.org/collection/category/topic/long-article-path-{i:02d}/" + ("segment-" * 8),
                title=f"Comprehensive Bookmark Title #{i:02d} " + ("Topic " * 30),
                description=f"Detailed summary note for bookmark #{i:02d} " + ("context " * 40),
            )
            ids.append(item["id"])

    send(callback="share:open:all:0")
    # Enable notes and select all 32 items
    send(callback="share:notes:0")
    for bid in ids:
        send(callback=f"share:toggle:{bid}:0")

    # Page 0 of preview shows Message 1 of N (N >= 5)
    p0, _ = send(callback="share:preview")
    p0_text = p0.await_args.args[0]
    assert "Message 1 of " in p0_text
    # Extract total message count N and verify every single message up to N of N is viewable without truncation
    import re as _re

    m = _re.search(r"Message 1 of (\d+)", p0_text)
    assert m is not None
    total_splits = int(m[1])
    assert total_splits >= 5

    last_page_call, _ = send(callback=f"share:prevpage:{total_splits - 1}")
    last_text = last_page_call.await_args.args[0]
    assert f"Message {total_splits} of {total_splits}" in last_text
    assert "long-article-path-32" in last_text

    # Confirm button from this preview cannot send after user changes selection to another draft
    old_confirm = next(
        b.callback_data
        for row in last_page_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
        if (b.callback_data or "").startswith("share:confirm:")
    )
    send(callback=f"share:toggle:{ids[0]}:0")
    send(callback="share:preview")
    blocked, blocked_reply = send(callback=old_confirm)
    assert "older preview" in blocked.await_args.args[0].lower()
    blocked_reply.assert_not_awaited()


# ---- F1 Extension: Custom offset builder & Dashboard due notifications ----


def test_f1_custom_offset_builder_cumulative_change_cancel_and_placeholders(env):
    reply, _ = send("https://docs.python.org/3/library/calendar.html", user=101)
    buttons = [b for row in reply.await_args.kwargs["reply_markup"].inline_keyboard for b in row]
    remind_cb = next(b.callback_data for b in buttons if b.text == "⏰ Read later")
    item_id = int(remind_cb.split(":")[2])

    # Menu shows Year, Month, Day, Hr, Min alongside In 1 hour and Tomorrow morning
    menu_call, _ = send(callback=remind_cb, user=101)
    menu_buttons = [b for row in menu_call.await_args.kwargs["reply_markup"].inline_keyboard for b in row]
    menu_labels = {b.text: b.callback_data for b in menu_buttons}
    for label in ("In 1 hour", "Tomorrow morning", "Year", "Month", "Day", "Hr", "Min"):
        assert label in menu_labels

    # Tapping empty Year goes straight to numeric ForceReply with numeric placeholder & human-readable prompt
    year_prompt_call, _ = send(callback=menu_labels["Year"], user=101)
    year_prompt_text = year_prompt_call.await_args.args[0]
    year_markup = year_prompt_call.await_args.kwargs["reply_markup"]
    assert year_markup.input_field_placeholder == "Enter a number"
    assert "y0m0" not in year_prompt_text
    assert f"Bookmark #{item_id} · Unit: year · Current: none" in year_prompt_text

    # Reply "1" triggers timezone onboarding (user has no saved timezone yet)
    replied_msg = SimpleNamespace(text=year_prompt_text, from_user=SimpleNamespace(id=405))
    tz_call, _ = send("1", user=101, reply_to=replied_msg)
    assert "timezone" in tz_call.await_args.args[0].lower()
    tz_buttons = [b for row in tz_call.await_args.kwargs["reply_markup"].inline_keyboard for b in row]
    for b in tz_buttons:
        assert len((b.callback_data or "").encode("utf-8")) <= 64
    tz_choice_cb = tz_buttons[0].callback_data

    # Choosing preset timezone saves it and returns custom preview with 1 year
    y1_call, _ = send(callback=tz_choice_cb, user=101)
    y1_text = y1_call.await_args.args[0]
    assert "Selected: 1 year" in y1_text
    y1_buttons = {
        b.text: b.callback_data
        for row in y1_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
    }
    assert "Change year (1)" in y1_buttons
    assert "Month" in y1_buttons
    assert "✅ Confirm reminder" in y1_buttons

    # Tap empty Month -> numeric prompt shows human-readable current value
    m_prompt_call, _ = send(callback=y1_buttons["Month"], user=101)
    m_prompt_text = m_prompt_call.await_args.args[0]
    assert "Current: 1 year" in m_prompt_text
    assert "y1m0" not in m_prompt_text

    # Reply "1" -> cumulative 1 year, 1 month
    y1m1_call, _ = send(
        "1",
        user=101,
        reply_to=SimpleNamespace(text=m_prompt_text, from_user=SimpleNamespace(id=405)),
    )
    assert "Selected: 1 year, 1 month" in y1m1_call.await_args.args[0]
    y1m1_buttons = {
        b.text: b.callback_data
        for row in y1m1_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
    }
    assert "Change year (1)" in y1m1_buttons
    assert "Change month (1)" in y1m1_buttons

    # Tapping Change year (1) opens Edit year / Cancel year / Back submenu
    sub_call, _ = send(callback=y1m1_buttons["Change year (1)"], user=101)
    sub_buttons = {
        b.text: b.callback_data
        for row in sub_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
    }
    assert "Edit year" in sub_buttons
    assert "Cancel year" in sub_buttons
    assert "Back" in sub_buttons

    # Edit year -> reply "2" replaces year while preserving month=1
    edit_y_prompt, _ = send(callback=sub_buttons["Edit year"], user=101)
    y2m1_call, _ = send(
        "2",
        user=101,
        reply_to=SimpleNamespace(text=edit_y_prompt.await_args.args[0], from_user=SimpleNamespace(id=405)),
    )
    assert "Selected: 2 years, 1 month" in y2m1_call.await_args.args[0]
    y2m1_buttons = {
        b.text: b.callback_data
        for row in y2m1_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
    }

    # Tap Change month (1) -> Cancel month clears only month, preserving 2 years
    sub_m_call, _ = send(callback=y2m1_buttons["Change month (1)"], user=101)
    sub_m_buttons = {
        b.text: b.callback_data
        for row in sub_m_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
    }
    y2_call, _ = send(callback=sub_m_buttons["Cancel month"], user=101)
    assert "Selected: 2 years" in y2_call.await_args.args[0]
    assert "month" not in y2_call.await_args.args[0].lower()

    # Stale past confirm timestamp is rejected without scheduling
    past_epoch = int((bot_reminders.utcnow() - timedelta(minutes=5)).replace(tzinfo=bot.UTC).timestamp())
    stale_call, _ = send(callback=f"rm:confirm:{item_id}:{past_epoch}", user=101)
    assert "already passed" in stale_call.await_args.args[0].lower()
    with env() as db:
        uid = service.get_or_create_user(db, 101).id
        assert db.scalars(select(BookmarkReminder).where(BookmarkReminder.user_id == uid)).all() == []

    # Valid confirm schedules one persistent reminder
    confirm_cb = next(
        b.callback_data
        for row in y2_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
        if b.text == "✅ Confirm reminder"
    )
    ok_call, _ = send(callback=confirm_cb, user=101)
    assert "Reminder set for" in ok_call.await_args.args[0]
    with env() as db:
        uid = service.get_or_create_user(db, 101).id
        rows = db.scalars(select(BookmarkReminder).where(BookmarkReminder.user_id == uid)).all()
        assert len(rows) == 1 and rows[0].status == "scheduled"


def test_f1_custom_offset_calendar_clamping_bounds_callbacks_and_owner_checks(env):
    from datetime import datetime

    # Jan 31 + 1 month -> Feb 28 (non-leap) and Feb 29 (leap)
    t_nonleap = bot_reminders.compute_custom_remind_at(
        {"y": 0, "m": 1, "d": 0, "h": 0, "n": 0}, "UTC", now_utc=datetime(2027, 1, 31, 10, 30)
    )
    assert (t_nonleap.year, t_nonleap.month, t_nonleap.day, t_nonleap.hour, t_nonleap.minute) == (2027, 2, 28, 10, 30)
    t_leap = bot_reminders.compute_custom_remind_at(
        {"y": 0, "m": 1, "d": 0, "h": 0, "n": 0}, "UTC", now_utc=datetime(2028, 1, 31, 10, 30)
    )
    assert (t_leap.year, t_leap.month, t_leap.day) == (2028, 2, 29)
    # Feb 29 2028 + 1 year -> Feb 28 2029
    t_feb = bot_reminders.compute_custom_remind_at(
        {"y": 1, "m": 0, "d": 0, "h": 0, "n": 0}, "UTC", now_utc=datetime(2028, 2, 29, 8, 0)
    )
    assert (t_feb.year, t_feb.month, t_feb.day) == (2029, 2, 28)

    # Bounds validation
    assert bot_reminders.parse_unit_value("y", "-1")[0] is None
    assert bot_reminders.parse_unit_value("y", "abc")[0] is None
    assert bot_reminders.parse_unit_value("y", "11")[0] is None
    assert bot_reminders.parse_unit_value("y", "10")[0] == 10
    with pytest.raises(ValueError):
        bot_reminders.compute_custom_remind_at(
            {"y": 10, "m": 0, "d": 10, "h": 0, "n": 0}, "UTC", now_utc=datetime(2027, 1, 1, 0, 0)
        )

    # Worst-case callback length <= 64 bytes even with 18-digit bookmark ID & max 5 units
    max_id = 999999999999999999
    max_spec = "y10m120d3650h8760n525600"
    _, tz_rows = bot_reminders.timezone_picker(max_id, f"c:{max_spec}")
    for row in tz_rows:
        for b in row:
            assert len((b.callback_data or "").encode("utf-8")) <= 64

    # Owner check: Bob (202) cannot access Alice's (101) bookmark custom reminder actions
    reply, _ = send("https://example.org/alice-private", user=101)
    item_id = int(
        next(
            b.callback_data
            for row in reply.await_args.kwargs["reply_markup"].inline_keyboard
            for b in row
            if b.text == "⏰ Read later"
        ).split(":")[2]
    )
    bob_call, _ = send(callback=f"rm:unit:{item_id}:y:{bot_reminders.ZERO_SPEC}", user=202)
    assert "unavailable" in bob_call.await_args.args[0].lower()


def test_f1_due_notifications_api_owner_only_and_includes_failed(env, monkeypatch):
    from app import main
    from fastapi.testclient import TestClient

    monkeypatch.setattr(main, "SessionLocal", env)
    now = bot_reminders.utcnow()

    with env() as db:
        alice = service.get_or_create_user(db, 101)
        bob = service.get_or_create_user(db, 202)
        b_sched, _ = service.create_bookmark(db, alice.id, "https://example.org/sched", title="Scheduled Due")
        b_sent, _ = service.create_bookmark(db, alice.id, "https://example.org/sent", title="Sent Due")
        b_fail, _ = service.create_bookmark(db, alice.id, "https://example.org/fail", title="Failed Due")
        b_fut, _ = service.create_bookmark(db, alice.id, "https://example.org/future", title="Future Item")
        b_canc, _ = service.create_bookmark(db, alice.id, "https://example.org/cancel", title="Cancelled Item")
        b_bob, _ = service.create_bookmark(db, bob.id, "https://example.org/bob", title="Bob Due")

        db.add_all([
            BookmarkReminder(user_id=alice.id, bookmark_id=b_sched["id"], remind_at=now - timedelta(minutes=1), status="scheduled"),
            BookmarkReminder(user_id=alice.id, bookmark_id=b_sent["id"], remind_at=now - timedelta(minutes=2), status="sent"),
            BookmarkReminder(user_id=alice.id, bookmark_id=b_fail["id"], remind_at=now - timedelta(minutes=3), status="failed"),
            BookmarkReminder(user_id=alice.id, bookmark_id=b_fut["id"], remind_at=now + timedelta(hours=2), status="scheduled"),
            BookmarkReminder(user_id=alice.id, bookmark_id=b_canc["id"], remind_at=now - timedelta(minutes=4), status="cancelled"),
            BookmarkReminder(user_id=bob.id, bookmark_id=b_bob["id"], remind_at=now - timedelta(minutes=1), status="sent"),
        ])
        db.commit()

    client = TestClient(main.app)
    # Unauthenticated is rejected
    assert client.get("/api/v1/notifications/reminders").status_code == 401

    # Alice sees scheduled, sent, and failed due reminders only (no future, cancelled, or Bob's)
    login = client.post("/api/v1/auth/login", json={"username": "alice", "password": PASSWORD})
    assert login.status_code == 200
    resp = client.get("/api/v1/notifications/reminders")
    assert resp.status_code == 200
    titles = {item["title"] for item in resp.json()["items"]}
    assert titles == {"Scheduled Due", "Sent Due", "Failed Due"}

    # Bob sees only Bob's due reminder
    bob_client = TestClient(main.app)
    assert bob_client.post("/api/v1/auth/login", json={"username": "bob", "password": PASSWORD}).status_code == 200
    bob_titles = {item["title"] for item in bob_client.get("/api/v1/notifications/reminders").json()["items"]}
    assert bob_titles == {"Bob Due"}


def test_f1_select_datetime_flow_frozen_clock_exact_minute_navigation_and_confirm(env, monkeypatch):
    from datetime import datetime

    # Frozen clock: 2026-12-23 03:59 UTC == 2026-12-23 10:59 AM UTC+07:00
    frozen = datetime(2026, 12, 23, 3, 59, 0)
    monkeypatch.setattr(bot_reminders, "utcnow", lambda: frozen)

    reply, _ = send("https://docs.python.org/3/library/datetime.html", user=101)
    remind_cb = next(
        b.callback_data
        for row in reply.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
        if b.text == "⏰ Read later"
    )
    item_id = int(remind_cb.split(":")[2])

    # Menu retains shortcuts + countdown units + separate Select date & time button
    menu_call, _ = send(callback=remind_cb, user=101)
    menu_map = {
        b.text: b.callback_data
        for row in menu_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
    }
    for label in ("In 1 hour", "Tomorrow morning", "Year", "Month", "Day", "Hr", "Min", "📅 Select date & time"):
        assert label in menu_map

    # First tap with no saved timezone onboards timezone
    tz_call, _ = send(callback=menu_map["📅 Select date & time"], user=101)
    assert "timezone" in tz_call.await_args.args[0].lower()
    yr_call, _ = send(callback=f"rm:tz:{item_id}:dt:UTC+07:00", user=101)
    yr_map = {
        b.text: b.callback_data
        for row in yr_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
    }
    assert "2026" in yr_map and "Next years ▶" in yr_map

    # Year navigation forward and back
    next_yr_call, _ = send(callback=yr_map["Next years ▶"], user=101)
    next_yr_map = {
        b.text: b.callback_data
        for row in next_yr_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
    }
    assert "2030" in next_yr_map and "◀ Prev years" in next_yr_map
    back_yr_call, _ = send(callback=next_yr_map["◀ Prev years"], user=101)
    assert "2026" in {
        b.text for row in back_yr_call.await_args.kwargs["reply_markup"].inline_keyboard for b in row
    }

    # Pick 2026 -> only Dec available (past months omitted)
    mon_call, _ = send(callback=f"rm:dtm:{item_id}:2026", user=101)
    mon_labels = [b.text for row in mon_call.await_args.kwargs["reply_markup"].inline_keyboard for b in row]
    assert "Dec" in mon_labels and "Jan" not in mon_labels

    # Valid leap/non-leap day counts in day picker
    feb27_call, _ = send(callback=f"rm:dtd:{item_id}:2027:02", user=101)
    feb27_days = {b.text for row in feb27_call.await_args.kwargs["reply_markup"].inline_keyboard for b in row}
    assert "28" in feb27_days and "29" not in feb27_days
    feb28_call, _ = send(callback=f"rm:dtd:{item_id}:2028:02", user=101)
    feb28_days = {b.text for row in feb28_call.await_args.kwargs["reply_markup"].inline_keyboard for b in row}
    assert "29" in feb28_days

    # Pick Dec 24 2026 -> Hour (AM/PM) -> Minute (exact 07 via 00-09 range)
    day_call, _ = send(callback=f"rm:dtd:{item_id}:2026:12", user=101)
    day_labels = {b.text for row in day_call.await_args.kwargs["reply_markup"].inline_keyboard for b in row}
    assert "23" in day_labels and "24" in day_labels and "22" not in day_labels

    hr_call, _ = send(callback=f"rm:dth:{item_id}:20261224", user=101)
    hr_map = {b.text: b.callback_data for row in hr_call.await_args.kwargs["reply_markup"].inline_keyboard for b in row}
    assert "9 AM" in hr_map and "9 PM" in hr_map

    min_call, _ = send(callback=hr_map["9 AM"], user=101)
    min_map = {b.text: b.callback_data for row in min_call.await_args.kwargs["reply_markup"].inline_keyboard for b in row}
    assert ":00" in min_map and "00–09" in min_map and "50–59" in min_map

    range_call, _ = send(callback=min_map["00–09"], user=101)
    range_map = {b.text: b.callback_data for row in range_call.await_args.kwargs["reply_markup"].inline_keyboard for b in row}
    assert ":07" in range_map

    # Exact local preview before confirmation; nothing scheduled yet
    c07_call, _ = send(callback=range_map[":07"], user=101)
    assert "Thu, Dec 24, 2026 at 09:07 AM (UTC+07:00)" in c07_call.await_args.args[0]
    with env() as db:
        uid = service.get_or_create_user(db, 101).id
        assert db.scalars(select(BookmarkReminder).where(BookmarkReminder.user_id == uid)).all() == []

    # Edit to 9:00 AM and confirm
    c00_call, _ = send(callback=min_map[":00"], user=101)
    assert "Thu, Dec 24, 2026 at 09:00 AM (UTC+07:00)" in c00_call.await_args.args[0]
    confirm_cb = next(
        b.callback_data
        for row in c00_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
        if b.text == "✅ Confirm reminder"
    )
    ok_call, _ = send(callback=confirm_cb, user=101)
    assert "Reminder set for Thu, Dec 24, 2026 at 09:00 AM (UTC+07:00)" in ok_call.await_args.args[0]

    # Verify persistent UTC storage (09:00 UTC+7 == 02:00 UTC) and worker + dashboard notification
    with env() as db:
        uid = service.get_or_create_user(db, 101).id
        row = db.scalar(select(BookmarkReminder).where(BookmarkReminder.user_id == uid))
        assert row is not None and row.remind_at == datetime(2026, 12, 24, 2, 0, 0)
        due = bot_reminders.list_due_notifications(db, uid, now_utc=datetime(2026, 12, 24, 2, 0, 1))
        assert len(due) == 1 and due[0]["bookmark_id"] == item_id


def test_f1_select_datetime_validation_dst_callbacks_and_owner_checks(env, monkeypatch):
    from datetime import datetime
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    frozen = datetime(2026, 1, 15, 12, 0, 0)
    monkeypatch.setattr(bot_reminders, "utcnow", lambda: frozen)

    reply, _ = send("https://example.org/dst-check", user=101)
    item_id = int(
        next(
            b.callback_data
            for row in reply.await_args.kwargs["reply_markup"].inline_keyboard
            for b in row
            if b.text == "⏰ Read later"
        ).split(":")[2]
    )
    with env() as db:
        u = service.get_or_create_user(db, 101)
        u.timezone = "UTC"
        db.commit()

    # Invalid calendar date (Feb 29, 2027) rejected without confirm button
    inv_call, _ = send(callback=f"rm:dtok:{item_id}:202702290900", user=101)
    assert "28 days" in inv_call.await_args.args[0]
    inv_cbs = [b.callback_data for row in inv_call.await_args.kwargs["reply_markup"].inline_keyboard for b in row]
    assert not any((c or "").startswith("rm:confirm:") for c in inv_cbs)

    # Past time rejected without confirm button
    past_call, _ = send(callback=f"rm:dtok:{item_id}:202601151000", user=101)
    assert "in the past" in past_call.await_args.args[0].lower()
    past_cbs = [b.callback_data for row in past_call.await_args.kwargs["reply_markup"].inline_keyboard for b in row]
    assert not any((c or "").startswith("rm:confirm:") for c in past_cbs)

    # DST spring-forward nonexistent & fall-back ambiguous handling (when IANA tzdata is available)
    try:
        ZoneInfo("America/New_York")
        has_ny = True
    except ZoneInfoNotFoundError:
        has_ny = False
    if has_ny:
        with env() as db:
            u = service.get_or_create_user(db, 101)
            u.timezone = "America/New_York"
            db.commit()

        # Nonexistent DST time: 2026-03-08 02:30 in America/New_York
        gap_call, _ = send(callback=f"rm:dtok:{item_id}:202603080230", user=101)
        assert "does not exist" in gap_call.await_args.args[0].lower()
        gap_cbs = [b.callback_data for row in gap_call.await_args.kwargs["reply_markup"].inline_keyboard for b in row]
        assert not any((c or "").startswith("rm:confirm:") for c in gap_cbs)

        # Ambiguous DST time: 2026-11-01 01:30 in America/New_York (occurs twice: EDT & EST)
        amb0_call, _ = send(callback=f"rm:dtok:{item_id}:202611010130:0", user=101)
        amb0_text = amb0_call.await_args.args[0]
        assert "occurs twice" in amb0_text.lower() and "1st occurrence" in amb0_text.lower()
        amb0_confirm = next(
            b.callback_data
            for row in amb0_call.await_args.kwargs["reply_markup"].inline_keyboard
            for b in row
            if (b.callback_data or "").startswith("rm:confirm:")
        )
        amb1_call, _ = send(callback=f"rm:dtok:{item_id}:202611010130:1", user=101)
        amb1_text = amb1_call.await_args.args[0]
        assert "2nd occurrence" in amb1_text.lower()
        amb1_confirm = next(
            b.callback_data
            for row in amb1_call.await_args.kwargs["reply_markup"].inline_keyboard
            for b in row
            if (b.callback_data or "").startswith("rm:confirm:")
        )
        # 2nd occurrence is exactly 3600 seconds after 1st occurrence
        assert int(amb1_confirm.split(":")[3]) - int(amb0_confirm.split(":")[3]) == 3600

    # Callback length <= 64 bytes even with 18-digit bookmark ID
    max_id = 999999999999999999
    with env() as db:
        uid = service.get_or_create_user(db, 101).id
        orig_get = service.get_bookmark
        monkeypatch.setattr(
            service, "get_bookmark", lambda _db, _uid, _bid: {"id": max_id, "title": "Long ID Bookmark"}
        )
        try:
            for fn in (
                lambda: bot_reminders.dt_year_response(db, uid, max_id, 2026, now_utc=frozen),
                lambda: bot_reminders.dt_month_response(db, uid, max_id, 2026, now_utc=frozen),
                lambda: bot_reminders.dt_day_response(db, uid, max_id, 2026, 12, now_utc=frozen),
                lambda: bot_reminders.dt_hour_response(db, uid, max_id, "20261224", now_utc=frozen),
                lambda: bot_reminders.dt_minute_response(db, uid, max_id, "20261224", 9, now_utc=frozen),
                lambda: bot_reminders.dt_minute_range_response(db, uid, max_id, "20261224", 9, 0, now_utc=frozen),
                lambda: bot_reminders.dt_confirm_response(db, uid, max_id, "202612240900", 0, now_utc=frozen),
            ):
                _, rows = fn()
                for row in rows:
                    for b in row:
                        assert len((b.callback_data or "").encode("utf-8")) <= 64
        finally:
            monkeypatch.setattr(service, "get_bookmark", orig_get)

    # Owner check: Bob (202) cannot access Alice's bookmark via date/time picker
    bob_call, _ = send(callback=f"rm:dt:{item_id}", user=202)
    assert "unavailable" in bob_call.await_args.args[0].lower()


# ---- F3 Extension: Expiring opaque share links, public lookup, revoke & bot import ----


def test_f3_share_link_warning_create_revoke_privacy_and_public_lookup(env, monkeypatch):
    import re as _re

    from app import main
    from fastapi.testclient import TestClient

    monkeypatch.setattr(main, "SessionLocal", env)
    monkeypatch.setenv("DASHBOARD_URL", "http://localhost:8000")

    with env() as db:
        alice = service.get_or_create_user(db, 101)
        b1, _ = service.create_bookmark(
            db, alice.id, "https://example.org/share-one", title="First Shared", description="Private note 1"
        )
        b2, _ = service.create_bookmark(
            db, alice.id, "https://example.org/share-two", title="Second Shared", description="Private note 2"
        )
        service.create_bookmark(
            db, alice.id, "https://example.org/private-only", title="Never Shared", description="Secret"
        )

    send(callback="share:open:all:0", user=101)
    send(callback=f"share:toggle:{b1['id']}:0", user=101)
    send(callback=f"share:toggle:{b2['id']}:0", user=101)
    prev_call, _ = send(callback="share:preview", user=101)
    prev_map = {
        b.text: b.callback_data
        for row in prev_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
    }
    assert "✅ Confirm & send" in prev_map
    assert "🔗 Create share link" in prev_map

    # Explicit anyone-with-link warning before creation (notes off by default)
    warn_call, _ = send(callback=prev_map["🔗 Create share link"], user=101)
    warn_text = warn_call.await_args.args[0]
    assert "anyone with this link" in warn_text.lower()
    assert "notes: off" in warn_text.lower()
    create_cb = next(
        b.callback_data
        for row in warn_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
        if (b.callback_data or "").startswith("share:linkcreate:")
    )

    # Editing a selected bookmark before confirming forces revised preview instead of creating
    with env() as db:
        alice = service.get_or_create_user(db, 101)
        service.update_bookmark(db, alice.id, b1["id"], title="First Shared Edited")
    stale_call, _ = send(callback=create_cb, user=101)
    assert "changed or disappeared" in stale_call.await_args.args[0].lower()

    # Confirm from the fresh preview
    fresh_link_cb = next(
        b.callback_data
        for row in stale_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
        if (b.callback_data or "").startswith("share:linkask:")
    )
    warn2, _ = send(callback=fresh_link_cb, user=101)
    create2_cb = next(
        b.callback_data
        for row in warn2.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
        if (b.callback_data or "").startswith("share:linkcreate:")
    )
    created_call, _ = send(callback=create2_cb, user=101)
    created_text = created_call.await_args.args[0]
    m = _re.search(r"http://localhost:8000/share#([A-Za-z0-9_-]{16,80})", created_text)
    assert m is not None
    raw_token = m[1]
    revoke_cb = next(
        b.callback_data
        for row in created_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
        if (b.callback_data or "").startswith("share:revoke:")
    )

    # Later private edits by owner must NOT leak into the frozen share snapshot
    with env() as db:
        alice = service.get_or_create_user(db, 101)
        service.update_bookmark(db, alice.id, b1["id"], title="Later Private Title", description="Later Secret")

    # Public POST lookup returns ONLY frozen selected items, no-store, no owner info, default bot_username
    client = TestClient(main.app)
    resp = client.post("/api/v1/shares/lookup", json={"token": raw_token})
    assert resp.status_code == 200
    assert "no-store" in resp.headers.get("cache-control", "").lower()
    payload = resp.json()
    assert set(payload.keys()) == {"items", "expires_at", "bot_username"}
    assert payload["bot_username"] == "ThavireakBookmarkBot"
    assert [it["title"] for it in payload["items"]] == ["First Shared Edited", "Second Shared"]
    assert all("note" not in it for it in payload["items"])
    assert "alice" not in str(payload).lower()

    # Notes: On matches preview in both lookup and recipient bot view
    send(callback="share:open:all:0", user=101)
    send(callback=f"share:toggle:{b2['id']}:0", user=101)
    send(callback="share:notes:0", user=101)
    notes_prev, _ = send(callback="share:preview", user=101)
    assert "Note: Private note 2" in notes_prev.await_args.args[0]
    notes_ask = next(
        b.callback_data
        for row in notes_prev.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
        if (b.callback_data or "").startswith("share:linkask:")
    )
    notes_warn, _ = send(callback=notes_ask, user=101)
    notes_create = next(
        b.callback_data
        for row in notes_warn.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
        if (b.callback_data or "").startswith("share:linkcreate:")
    )
    notes_created, _ = send(callback=notes_create, user=101)
    notes_token = _re.search(r"http://localhost:8000/share#([A-Za-z0-9_-]{16,80})", notes_created.await_args.args[0])[1]
    notes_lookup = client.post("/api/v1/shares/lookup", json={"token": notes_token}).json()
    assert notes_lookup["items"][0]["note"] == "Private note 2"
    notes_bot, _ = send(f"/start share_{notes_token}", user=202)
    assert "Note: Private note 2" in notes_bot.await_args.args[0]

    # Non-owner (Bob) cannot revoke Alice's share link
    bob_rev, _ = send(callback=revoke_cb, user=202)
    assert "unavailable" in bob_rev.await_args.args[0].lower()
    assert client.post("/api/v1/shares/lookup", json={"token": raw_token}).status_code == 200

    # Owner revokes -> lookup immediately returns 404
    alice_rev, _ = send(callback=revoke_cb, user=101)
    assert "revoked" in alice_rev.await_args.args[0].lower()
    assert client.post("/api/v1/shares/lookup", json={"token": raw_token}).status_code == 404


def test_f3_share_link_bot_paste_deep_link_copy_duplicate_safe_save_and_no_wrapper_autosave(env, monkeypatch):
    import re as _re

    monkeypatch.setenv("DASHBOARD_URL", "http://localhost:8000")

    long_url = "https://example.org/bundle-long/" + ("segment/" * 36) + "end"
    assert len(long_url) > 256

    with env() as db:
        alice = service.get_or_create_user(db, 101)
        bob = service.get_or_create_user(db, 202)
        alice_ids = []
        for i in range(1, 6):
            item, _ = service.create_bookmark(
                db, alice.id, f"https://example.org/bundle-{i}", title=f"Bundle Item {i}"
            )
            alice_ids.append(item["id"])
        long_item, _ = service.create_bookmark(db, alice.id, long_url, title="Long URL Item")
        alice_ids.append(long_item["id"])
        # Bob already has bundle-1 with his own custom title & note (must not be overwritten)
        service.create_bookmark(
            db, bob.id, "https://example.org/bundle-1", title="Bob Custom Title", description="Bob Private Note"
        )

    send(callback="share:open:all:0", user=101)
    for bid in alice_ids:
        send(callback=f"share:toggle:{bid}:0", user=101)
    prev_call, _ = send(callback="share:preview", user=101)
    ask_cb = next(
        b.callback_data
        for row in prev_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
        if (b.callback_data or "").startswith("share:linkask:")
    )
    warn_call, _ = send(callback=ask_cb, user=101)
    create_cb = next(
        b.callback_data
        for row in warn_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
        if (b.callback_data or "").startswith("share:linkcreate:")
    )
    created_call, _ = send(callback=create_cb, user=101)
    m = _re.search(r"(http://localhost:8000/share#([A-Za-z0-9_-]{16,80}))", created_call.await_args.args[0])
    assert m is not None
    share_url, raw_token = m[1], m[2]

    # Bob pastes share URL alone -> opens shared bundle view (Page 1/2), NEVER saves wrapper URL
    paste_call, _ = send(share_url, user=202)
    paste_text = paste_call.await_args.args[0]
    assert "Shared bookmarks (6 link(s) · Page 1/2)" in paste_text
    paste_buttons = [b for row in paste_call.await_args.kwargs["reply_markup"].inline_keyboard for b in row]
    paste_map = {b.text: b for b in paste_buttons}
    # Short URL uses Telegram CopyTextButton; callbacks use unguessable token (not sequential ID)
    assert paste_map["📋 Copy #1"].copy_text is not None
    assert paste_map["📋 Copy #1"].copy_text.text == "https://example.org/bundle-1"
    assert paste_map["➕ Save #1"].callback_data == f"shsave:{raw_token}:0:0"
    assert paste_map["Next"].callback_data == f"shview:{raw_token}:1"
    assert "Back" in paste_map

    # Sequential integer ID callbacks are rejected (must require unguessable token)
    seq_call, _ = send(callback="shview:1:0", user=202)
    assert "help" in seq_call.await_args.args[0].lower()

    # Bare domain paste preserves #fragment for our dashboard origin
    bare_call, _ = send(f"localhost:8000/share#{raw_token}", user=202)
    assert "Shared bookmarks (6 link(s)" in bare_call.await_args.args[0]

    # Save #1 is duplicate-safe and does NOT overwrite Bob's custom title/note
    dup_call, _ = send(callback=paste_map["➕ Save #1"].callback_data, user=202)
    assert "already in your bookmarks" in dup_call.await_args.args[0].lower()

    # Navigate to Page 2/2: long URL (>256 chars) is NOT truncated and uses manual shcopy fallback
    p2_call, _ = send(callback=paste_map["Next"].callback_data, user=202)
    p2_text = p2_call.await_args.args[0]
    assert "Page 2/2" in p2_text
    assert long_url in p2_text
    p2_map = {b.text: b for row in p2_call.await_args.kwargs["reply_markup"].inline_keyboard for b in row}
    assert p2_map["📋 Copy #6"].copy_text is None
    assert p2_map["📋 Copy #6"].callback_data == f"shcopy:{raw_token}:5:1"
    copy_long, _ = send(callback=p2_map["📋 Copy #6"].callback_data, user=202)
    assert long_url in copy_long.await_args.args[0]

    save6_call, _ = send(callback=p2_map["➕ Save #6"].callback_data, user=202)
    assert "Saved #6" in save6_call.await_args.args[0]

    # /start share_<token> deep link opens bundle view; Save all imports remaining 4 without overwriting #1
    dl_call, _ = send(f"/start share_{raw_token}", user=202)
    assert "Shared bookmarks (6 link(s)" in dl_call.await_args.args[0]
    saveall_cb = next(
        b.callback_data
        for row in dl_call.await_args.kwargs["reply_markup"].inline_keyboard
        for b in row
        if (b.callback_data or "").startswith("shsaveall:")
    )
    all_call, _ = send(callback=saveall_cb, user=202)
    assert "4 saved · 2 already in your bookmarks." in all_call.await_args.args[0]

    # Pasting an invalid/expired share wrapper URL on our origin NEVER auto-saves the wrapper
    bad_call, _ = send("http://localhost:8000/share#invalidtoken1234567890", user=202)
    assert "unavailable or has expired" in bad_call.await_args.args[0].lower()

    # Third-party site with /share# saves normally as a regular bookmark!
    other_call, _ = send("https://other-site.example/share#AbCdEfGhIjKlMnOpQrSt", user=202)
    assert "saved" in other_call.await_args.args[0].lower()

    with env() as db:
        bob = service.get_or_create_user(db, 202)
        bob_items, bob_total = service.list_bookmarks(db, bob.id, limit=50)
        assert bob_total == 7
        assert all("localhost:8000/share#" not in it["url"] for it in bob_items)
        assert any(it["url"] == "https://other-site.example/share#AbCdEfGhIjKlMnOpQrSt" for it in bob_items)
        b1_bob = next(it for it in bob_items if it["url"] == "https://example.org/bundle-1")
        assert b1_bob["title"] == "Bob Custom Title"
        assert b1_bob["description"] == "Bob Private Note"


# ---- Dashboard Parity APIs (F1, F2, F3 + Manage Shares + ShareView Import + Pending Topics) ----


def test_dashboard_parity_f1_f2_f3_topics_and_owner_isolation(env, monkeypatch):
    from datetime import datetime

    from app import main, video_review
    from fastapi.testclient import TestClient

    monkeypatch.setattr(main, "SessionLocal", env)
    monkeypatch.setenv("DASHBOARD_URL", "http://localhost:8000")
    frozen = datetime(2026, 12, 23, 3, 59, 0)
    monkeypatch.setattr(bot_reminders, "utcnow", lambda: frozen)

    alice_client = TestClient(main.app)
    bob_client = TestClient(main.app)
    a_me = alice_client.post("/api/v1/auth/login", json={"username": "alice", "password": PASSWORD}).json()
    b_me = bob_client.post("/api/v1/auth/login", json={"username": "bob", "password": PASSWORD}).json()
    a_hdr = {"X-CSRF-Token": a_me["csrf_token"]}
    b_hdr = {"X-CSRF-Token": b_me["csrf_token"]}

    # F2 Batch Save: 23 distinct URLs -> 20 saved + 3 overflow failed (not silently dropped)
    urls_23 = "\n".join(f"https://example.org/batch-{i}" for i in range(1, 24))
    batch_res = alice_client.post(
        "/api/v1/bookmarks/batch",
        json={"text": f"Check these:\n{urls_23}\nhttps://example.org/batch-1"},
        headers=a_hdr,
    )
    assert batch_res.status_code == 200
    batch_data = batch_res.json()
    assert batch_data["counts"]["saved"] == 20
    assert batch_data["counts"]["existing"] == 0
    assert batch_data["counts"]["failed"] == 3
    assert all("limit of 20" in f["reason"].lower() for f in batch_data["failed"])

    # Re-submitting existing URLs reports existing without duplicating
    batch2 = alice_client.post(
        "/api/v1/bookmarks/batch",
        json={"text": "https://example.org/batch-1\nhttps://example.org/batch-2"},
        headers=a_hdr,
    ).json()
    assert batch2["counts"]["saved"] == 0 and batch2["counts"]["existing"] == 2
    b1_id = batch_data["saved"][0]["id"]
    b2_id = batch_data["saved"][1]["id"]

    # F1 Timezone + Preview (1h, tm, countdown, datetime) + Schedule + Reschedule + Cancel
    assert alice_client.patch("/api/v1/account/timezone", json={"timezone": "UTC+7"}, headers=a_hdr).json()["timezone"] == "UTC+07:00"
    p_dt = alice_client.post(
        "/api/v1/reminders/preview",
        json={"mode": "datetime", "year": 2026, "month": 12, "day": 24, "hour": 9, "minute": 0},
        headers=a_hdr,
    )
    assert p_dt.status_code == 200
    assert "Dec 24, 2026 at 09:00 AM (UTC+07:00)" in p_dt.json()["local_time"]
    p_cd = alice_client.post(
        "/api/v1/reminders/preview",
        json={"mode": "countdown", "years": 1, "months": 1},
        headers=a_hdr,
    )
    assert p_cd.status_code == 200

    # Confirm schedules reminder; Bob cannot schedule/delete on Alice's bookmark
    sched = alice_client.post(
        "/api/v1/reminders", json={"bookmark_id": b1_id, "epoch": p_dt.json()["epoch"]}, headers=a_hdr
    )
    assert sched.status_code == 201
    assert bob_client.post(
        "/api/v1/reminders", json={"bookmark_id": b1_id, "epoch": p_dt.json()["epoch"]}, headers=b_hdr
    ).status_code == 404
    upcoming = alice_client.get("/api/v1/reminders").json()["items"]
    assert len(upcoming) == 1 and upcoming[0]["bookmark_id"] == b1_id
    assert alice_client.delete(f"/api/v1/reminders/{b1_id}", headers=a_hdr).status_code == 204
    assert alice_client.get("/api/v1/reminders").json()["items"] == []

    # F3 Dashboard Share Preview (notes off) + Stale 409 check + Create + Manage + Batch recognize + Signed-in Import
    prev = alice_client.post(
        "/api/v1/shares/preview", json={"bookmark_ids": [b1_id, b2_id], "include_notes": False}, headers=a_hdr
    ).json()
    assert len(prev["items"]) == 2
    # Stale preview_hash rejected with 409
    assert alice_client.post(
        "/api/v1/shares",
        json={"bookmark_ids": [b1_id, b2_id], "include_notes": False, "preview_hash": "0" * 64},
        headers=a_hdr,
    ).status_code == 409
    created = alice_client.post(
        "/api/v1/shares",
        json={"bookmark_ids": [b1_id, b2_id], "include_notes": False, "preview_hash": prev["preview_hash"]},
        headers=a_hdr,
    )
    assert created.status_code == 201
    share_path = created.json()["share_path"]
    raw_token = share_path.split("#", 1)[1]
    share_id = created.json()["id"]

    # Manage shared links lists it without leaking raw token
    managed = alice_client.get("/api/v1/shares").json()["items"]
    assert len(managed) == 1 and managed[0]["status"] == "active"
    assert raw_token not in str(managed)

    # Batch Save recognizes share link wrapper instead of saving it
    rec_batch = bob_client.post(
        "/api/v1/bookmarks/batch",
        json={"text": f"http://localhost:8000{share_path}"},
        headers=b_hdr,
    ).json()
    assert rec_batch["counts"]["saved"] == 0 and rec_batch["counts"]["share_links"] == 1

    # Signed-in Bob imports one item then all items directly from ShareView (duplicate-safe)
    imp1 = bob_client.post("/api/v1/shares/import", json={"token": raw_token, "index": 0}, headers=b_hdr).json()
    assert imp1 == {"saved": 1, "existing": 0, "failed": 0}
    imp_all = bob_client.post("/api/v1/shares/import", json={"token": raw_token}, headers=b_hdr).json()
    assert imp_all == {"saved": 1, "existing": 1, "failed": 0}

    # Bob cannot revoke Alice's share link; Alice revokes -> lookup & import return 404
    assert bob_client.post(f"/api/v1/shares/{share_id}/revoke", headers=b_hdr).status_code == 404
    assert alice_client.post(f"/api/v1/shares/{share_id}/revoke", headers=a_hdr).status_code == 204
    assert alice_client.post("/api/v1/shares/lookup", json={"token": raw_token}).status_code == 404

    # Pending /topics video review queue: owner-scoped accept & skip
    with env() as db:
        alice_u = service.get_or_create_user(db, 101)
        _, _, draft_rev = video_review.capture_video(
            db, alice_u.id, "https://www.tiktok.com/@coder/video/1234567890", title="Python Clip"
        )
        pub = video_review.publish_video_review(
            db, alice_u.id, draft_rev["token"], summary="Python lesson", category_name="Programming", basis="Transcript"
        )
    assert len(alice_client.get("/api/v1/topics").json()["items"]) == 1
    assert len(bob_client.get("/api/v1/topics").json()["items"]) == 0
    acc = alice_client.post(f"/api/v1/topics/{pub['token']}/accept", json={}, headers=a_hdr)
    assert acc.status_code == 200 and acc.json()["folder"] == "Programming"
    assert alice_client.get("/api/v1/topics").json()["items"] == []
