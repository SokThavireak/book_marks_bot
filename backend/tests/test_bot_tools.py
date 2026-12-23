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
    remind_cb = next(b.callback_data for b in buttons if b.text == "⏰ Remind me")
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
