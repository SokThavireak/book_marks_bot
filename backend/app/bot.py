"""Private Telegram conversations. Run with python -m app.bot after migrations."""

import asyncio
import logging
import os
import re
import time
from collections import OrderedDict, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from dotenv import load_dotenv
from sqlalchemy import delete, or_, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from telegram import (
    BotCommand,
    BotCommandScopeAllPrivateChats,
    ForceReply,
    InlineKeyboardMarkup,
    MenuButtonCommands,
    MenuButtonWebApp,
    MessageEntity,
    Update,
    WebAppInfo,
)
from telegram import InlineKeyboardButton as Button
from telegram.error import BadRequest, Forbidden, InvalidToken, RetryAfter, TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app import (
    auth_accounts,
    bot_folders,
    bot_i18n,
    bot_library,
    bot_reminders,
    bot_share,
    bot_tags,
    bot_video,
    service,
    smart_folders,
    video_review,
    video_translation,
    youtube_reader,
)
from app.auth import issue_token, mini_app_url, now, sign_out_account
from app.bookmark_sources import youtube_video_id
from app.bookmark_titles import bookmark_title, has_placeholder_title
from app.bot_links import (
    DASHBOARD_BUTTON,
    dashboard_button,
    dashboard_link,
    dashboard_target,
    telegram_dashboard_url,
)
from app.categorization import suggest_tags
from app.db import SessionLocal
from app.models import BotLoginPrompt, LoginCredential, ProcessedTelegramUpdate, User
from app.page_metadata import PageMetadata, fetch_metadata  # noqa: F401

SIGN_IN_BUTTON = "🔐 Sign in to dashboard"
BOOKMARK_FOLDER_PROMPT = "Reply with the name of the new folder for this bookmark."
CHILD_PROMPT = "Reply with the new subfolder name."
BOOKMARK_TAG_PROMPT = "Reply with tag name(s) for this bookmark (comma-separated)."
NEW_TAG_PROMPT = "Reply with the name of the new tag."


class RateLimiter:
    def __init__(self, maximum=30, window=60):
        self.maximum = maximum
        self.window = window
        self.users = OrderedDict()

    def accept(self, user_id):
        now = time.monotonic()
        history = self.users.pop(user_id, deque())
        while history and history[0] <= now - self.window:
            history.popleft()
        self.users[user_id] = history
        if len(self.users) > 10_000:
            self.users.popitem(last=False)
        if len(history) >= self.maximum:
            return False
        history.append(now)
        return True


@dataclass
class Response:
    text: str
    rows: list | None = None
    private_link: bool = False
    menu_status: tuple[int, bool] | None = None
    video_jobs: tuple = ()
    parse_mode: str | None = None
    force_reply: bool = False
    extra_messages: tuple[str, ...] = ()


def button(label, action):
    return Button(label, callback_data=action)


def folder_rows(item_id):
    return [
        [button("Choose folder", f"pick:{item_id}:0"), button("Create folder", f"picknew:{item_id}")],
        [button("Create subfolder", f"subpick:{item_id}:0")],
    ]


def tag_actions(item_id):
    return [
        button("🏷 Add tag", f"tagpick:{item_id}:0"),
        button("⏰ Read later", f"rm:menu:{item_id}"),
        button("🔄 Reanalyze", f"reanalyze:{item_id}"),
    ]


def recommendation_response(db, uid, item, recs, *, index=0, status="✅ Link saved!", yt_lang="", yt_summary=""):
    item_text = f"{item['title'][:150]}\n{item['url']}"
    if yt_lang:
        item_text += f"\nLanguage: {yt_lang}"
    if yt_summary:
        item_text += f"\nSummary: {yt_summary[:350]}"
    if item.get("tags"):
        item_text += "\nTags: " + ", ".join(f"#{t['name']}" for t in item["tags"])
    recs = recs[index:]
    rows = bot_folders.choice_rows(
        [rec["category"] for rec in recs],
        bot_folders.last_folder(db, uid),
        lambda cid: f"set:{item['id']}:{cid}",
        highlight=True,
    )
    lines = [status, "", item_text, ""]
    if recs:
        top = recs[0]
        lines.append(f"Suggested folder: {top['category']['name']}")
        lines.append(top["reason"])
    lines.append("Tap a folder to move this bookmark, or keep the current folder." if item["category_id"]
                 else "Tap a folder to file this bookmark, or leave it unsorted.")
    rows.extend(folder_rows(item["id"]))
    rows.extend(bot_tags.shortcuts(db, uid, item, yt_summary))
    rows.append(tag_actions(item["id"]))
    skip = button("Skip topic filing", f"recskip:{item['id']}:{recs[0]['category']['id']}") if recs else None
    rows.append([skip, dashboard_button()] if skip and not item["category_id"] else [dashboard_button()])
    return Response("\n".join(lines), rows)


def filed_bookmark(db, uid, item, name, lang="en"):
    return Response(
        bot_i18n.t(lang, "saved_under", name=name, title=item["title"][:120]),
        [*folder_rows(item["id"]), *bot_tags.shortcuts(db, uid, item), tag_actions(item["id"]), [dashboard_button()]],
    )


def bookmark_folder_prompt(item_id, error=""):
    prompt = f"{BOOKMARK_FOLDER_PROMPT}\nBookmark #{item_id}"
    return Response(f"{prompt}\n\n{error}" if error else prompt, force_reply=True)


def subfolder_response(db, uid, item_id, key, name=None):
    parent = bot_library.parent_name(db, uid, key)
    if not parent or len(parent) > 76:
        return Response("This parent folder is unavailable.", [
            [button("Back", f"subpick:{item_id}:0")]
        ])
    target = f"Bookmark #{item_id}" if item_id else "Categories"
    prompt = f"{CHILD_PROMPT}\n{target}\nInside {parent}\nReply /back to return without creating a folder."
    if name is None:
        return Response(prompt, force_reply=True)
    path = bot_library.folder_name(f"{parent} / {name}")
    if not path or "/" in name:
        limit = 77 - len(parent)
        return Response(f"{prompt}\n\nEnter one name without / (up to {limit} characters).", force_reply=True)
    if not item_id:
        text, rows = bot_library.create_folder(db, uid, path)
        return Response(text, rows)
    try:
        item = service.update_bookmark(db, uid, item_id, new_category_name=path)
    except service.ServiceError as error:
        if error.status_code != 409:
            raise
        return Response(f"{prompt}\n\nThat name is already in use. Try another name.", force_reply=True)
    return filed_bookmark(db, uid, item, path)


def bookmark_tag_prompt(item_id, error=""):
    prompt = f"{BOOKMARK_TAG_PROMPT}\nBookmark #{item_id}"
    return Response(f"{prompt}\n\n{error}" if error else prompt, force_reply=True)


def tag_picker_response(db, uid, item_id, offset=0, *, item=None):
    item = item if item is not None else service.get_bookmark(db, uid, item_id)
    choices, remaining, recent = bot_tags.ranked_tags(db, uid, item)
    tags = choices + remaining
    attached = {t["id"] for t in item["tags"]}
    rows = []
    for tag in tags[offset : offset + 8]:
        label = "✅ " if tag.id in attached else ""
        if tag == recent:
            label += "🕘 Last used: "
        rows.append([button(f"{label}#{tag.name}", f"tagtoggle:{item_id}:{tag.id}")])
    nav = []
    if offset:
        nav.append(button("Previous", f"tagpick:{item_id}:{max(0, offset - 8)}"))
    if offset + 8 < len(tags):
        nav.append(button("More tags", f"tagpick:{item_id}:{offset + 8}"))
    if nav:
        rows.append(nav)
    rows.append([button("➕ Create tag", f"tagnew:{item_id}"), button("🏷 Filter by tag", "tags")])
    rows.append([dashboard_button()])
    current = ", ".join(f"#{t['name']}" for t in item["tags"]) or "None"
    return Response(
        f"Tags for {item['title'][:120]}\nCurrent tags: {current}\nTap tags to add or remove (you can choose more than one).",
        rows,
    )


def language_buttons():
    return [[button(label, f"lang:{code}") for code, label in bot_i18n.LANGUAGES]]


def menu(lang="en"):
    return [
        [dashboard_button()],
        [
            button(bot_i18n.t(lang, "menu_bookmarks"), "bookmarks"),
            button(bot_i18n.t(lang, "menu_categories"), "categories"),
            button("🏷 Tags", "tags"),
        ],
        [
            button(bot_i18n.t(lang, "menu_language"), "language"),
            button(bot_i18n.t(lang, "menu_help"), "help"),
            button(bot_i18n.t(lang, "menu_logout"), "logout"),
        ],
    ]


def sign_in_menu(lang="en"):
    return [[button(bot_i18n.t(lang, "sign_in_button"), "login")]]


def capture(db, uid, text, hidden_urls, lang="en"):
    is_standalone_share, standalone_token = bot_share.extract_share_token_from_text(text)
    if is_standalone_share and not hidden_urls:
        view_text, view_rows = bot_share.open_shared_token(db, uid, standalone_token)
        return Response(view_text, view_rows)
    urls = service.extract_urls(text)
    for url in hidden_urls:
        if url not in urls and len(urls) < 20:
            urls.append(url)
    # Pasting a generated share URL alone opens the shared bundle view; never auto-save the wrapper URL.
    if len(urls) == 1 and bot_share.is_share_wrapper_url(urls[0]):
        token = bot_share.extract_share_token(urls[0])
        view_text, view_rows = bot_share.open_shared_token(db, uid, token)
        return Response(view_text, view_rows)
    urls = [u for u in urls if not bot_share.is_share_wrapper_url(u)]
    candidates = {}
    invalid = 0
    invalid_urls = []
    for url in urls[:20]:
        try:
            normalized, _ = service.normalize_url(url)
            candidates.setdefault(normalized, url)
        except ValueError:
            invalid += 1
            invalid_urls.append(url[:120])
    if not candidates:
        return Response(bot_i18n.t(lang, "invalid_url"))

    video_urls = [url for url in candidates if video_review.video_platform(url)]
    if video_urls:
        ordinary = {n: u for n, u in candidates.items() if n not in video_urls}
        jobs, lines, rows, vid_failed = [], [], [], []
        context = text if len(candidates) == 1 else ""
        vid_saved = 0
        vid_existing = 0
        for normalized in video_urls:
            source = video_review.video_platform(normalized)
            title = bookmark_title(normalized, caption=context)
            try:
                item, created, proposal = video_review.capture_video(
                    db, uid, candidates[normalized], title=title
                )
            except (service.ServiceError, SQLAlchemyError):
                db.rollback()
                vid_failed.append(candidates[normalized][:120])
                continue
            if created:
                vid_saved += 1
            else:
                vid_existing += 1
            if (
                not created
                and not has_placeholder_title(normalized, title)
                and service.refresh_placeholder_title(
                    db, uid, item["id"], normalized, item["title"], title
                )
            ):
                item["title"] = title
            status = "Link saved" if created else "Already saved"
            lines.append(f"{status} · {source} · {item['title'][:120]}")
            if proposal or has_placeholder_title(normalized, item["title"]):
                jobs.append(
                    bot_video.Job(uid, item["id"], item["url"], item["title"], context, proposal)
                )
        if ordinary:
            regular = capture_regular(
                db,
                uid,
                "",
                ordinary,
                invalid,
                invalid_urls=invalid_urls,
                prefix_saved=vid_saved,
                prefix_existing=vid_existing,
                prefix_failed=vid_failed,
                prefix_lines=lines,
            )
            out_text = regular.text
            if any(job.review for job in jobs):
                out_text += "\nI’ll send a topic for your approval."
            return Response(out_text[:4000], regular.rows or [], video_jobs=tuple(jobs))
        all_failed = list(dict.fromkeys(vid_failed + invalid_urls))
        if len(video_urls) > 1 or all_failed:
            header = f"{vid_saved} saved · {vid_existing} already in your bookmarks."
            if invalid:
                header += f" Skipped {invalid} invalid."
            if all_failed:
                retry_list = "\n".join(f"- {u}" for u in all_failed[:5])
                header += f"\n\nFailed to save (you can retry):\n{retry_list}"
            lines.insert(0, header)
        if any(job.review for job in jobs):
            lines.append("I’ll send a topic for your approval.")
        return Response("\n".join(lines)[:4000], rows, video_jobs=tuple(jobs))
    return capture_regular(db, uid, text, candidates, invalid, invalid_urls=invalid_urls)


def capture_regular(
    db,
    uid,
    text,
    candidates,
    invalid,
    *,
    invalid_urls=(),
    prefix_saved=0,
    prefix_existing=0,
    prefix_failed=(),
    prefix_lines=(),
):
    existing = service.find_captured_bookmarks(db, uid, candidates)
    # Finish the database read before waiting on remote hosts.
    db.commit()
    pending = [
        url
        for url in candidates
        if url not in existing or has_placeholder_title(url, existing[url]["title"])
    ]
    pages = {}
    if pending:
        with ThreadPoolExecutor(max_workers=5) as workers:
            pages = dict(zip(pending, workers.map(fetch_metadata, pending), strict=True))

    categories = service.list_categories(db, uid)
    context = text if len(candidates) == 1 else ""
    mixed_batch = bool(prefix_saved or prefix_existing or prefix_failed or prefix_lines)
    saved = []
    failed_urls = list(dict.fromkeys(list(prefix_failed) + list(invalid_urls)))
    yt_notes = {}
    for normalized, url in candidates.items():
        item = existing.get(normalized)
        if item is not None:
            if normalized in pages:
                title = bookmark_title(normalized, pages[normalized], context)
                service.refresh_placeholder_title(db, uid, item["id"], normalized, item["title"], title)
            if not item["tags"]:
                auto_tags = suggest_tags(
                    " ".join(filter(None, (item["title"], item.get("description"), context)))
                )
                if auto_tags:
                    item = service.update_bookmark(db, uid, item["id"], tags=auto_tags, automatic_tags=True)
            saved.append((normalized, item, False, [], []))
            continue
        page = pages[normalized]
        is_youtube = bool(youtube_video_id(urlsplit(normalized)))
        if is_youtube:
            yt = youtube_reader.analyze_youtube(normalized, page, context)
            signals, caption = video_translation.video_signals(normalized, yt.signals, yt.caption)
            if yt.language or yt.summary:
                yt_notes[normalized] = (yt.language, yt.summary)
        else:
            signals, caption = video_translation.video_signals(normalized, page, context)
        title = bookmark_title(normalized, page, context)
        auto_tags = suggest_tags(
            " ".join(filter(None, (signals.title or title, signals.description, signals.headings, caption)))
        )
        smart_recs = smart_folders.recommend_folders(
            db, uid, categories, normalized, caption, signals, tuple(auto_tags), limit=5
        )
        category_id, suggestions = service.categorize_capture(categories, normalized, caption, signals)
        if smart_recs:
            suggestions = [r.category for r in smart_recs]
            if smart_recs[0].is_custom and smart_recs[0].score >= 6.0 and (
                len(smart_recs) == 1 or smart_recs[0].score - smart_recs[1].score >= 2.5
            ):
                category_id = smart_recs[0].category["id"]
        description = (yt_notes[normalized][1] if normalized in yt_notes and yt_notes[normalized][1] else None) or (
            page.description or None
        )
        fields = {
            "title": title,
            "description": description,
        }
        if auto_tags:
            fields["tags"] = auto_tags
        # For YouTube videos, ask the user to approve the suggested folder instead of auto-filing.
        assigned_category_id = None if is_youtube else category_id
        try:
            item, created = service.create_bookmark(
                db, uid, url, category_id=assigned_category_id, automatic_category=True,
                automatic_tags=True, **fields
            )
        except service.ServiceError as error:
            if error.status_code == 404:
                # The user's custom category can be deleted while a capture is in progress.
                item, created = service.create_bookmark(db, uid, url, automatic_tags=True, **fields)
                suggestions = [category for category in suggestions if category["id"] != assigned_category_id]
            elif len(candidates) > 1 or mixed_batch:
                db.rollback()
                failed_urls.append(url[:120])
                continue
            else:
                raise
        except SQLAlchemyError:
            db.rollback()
            if len(candidates) > 1 or mixed_batch:
                failed_urls.append(url[:120])
                continue
            raise
        saved.append((normalized, item, created, suggestions if created else [], smart_recs if created else []))

    if pages and saved:
        current = service.find_captured_bookmarks(db, uid, [n for n, *_ in saved])
        saved = [
            (normalized, current.get(normalized, item), created, suggestions, recs)
            for normalized, item, created, suggestions, recs in saved
        ]
        categories = service.list_categories(db, uid)
    category_names = {category["id"]: category["name"] for category in categories}

    if len(candidates) == 1 and len(saved) == 1 and not failed_urls and not mixed_batch:
        normalized_key, item, created, suggestions, smart_recs = saved[0]
        category_name = category_names.get(item["category_id"])
        item_text = f"{item['title'][:150]}\n{item['url']}"
        yt_lang, yt_summary = yt_notes.get(normalized_key, ("", ""))
        if yt_lang:
            item_text += f"\nLanguage: {yt_lang}"
        if yt_summary:
            item_text += f"\nSummary: {yt_summary[:350]}"
        if item.get("tags"):
            item_text += "\nTags: " + ", ".join(f"#{t['name']}" for t in item["tags"])
        actions = [*folder_rows(item["id"]), tag_actions(item["id"]), [dashboard_button()]]
        if category_name:
            actions[2:2] = bot_tags.shortcuts(db, uid, item)
            status = (
                f"✅ Saved under {category_name}."
                if created
                else f"This link is already in your bookmarks under {category_name}."
            )
            return Response(f"{status}\n\n{item_text}", actions)
        is_youtube = bool(youtube_video_id(urlsplit(normalized_key)))
        if is_youtube:
            rec_dicts = [{"category": r.category, "reason": r.reason} for r in smart_recs]
            if not created:
                rec_dicts = service.recommend_for_bookmark(db, uid, item["id"], limit=5)["recommendations"]
                yt_summary = item["description"] or ""
            return recommendation_response(
                db, uid, item,
                rec_dicts,
                status="✅ Link saved!" if created else "This link is already in your bookmarks.",
                yt_lang=yt_lang,
                yt_summary=yt_summary,
            )
        rows = bot_folders.choice_rows(
            suggestions, bot_folders.last_folder(db, uid), lambda cid: f"set:{item['id']}:{cid}"
        ) if created else []
        actions[2:2] = bot_tags.shortcuts(db, uid, item)
        rows.extend(actions)
        status = "✅ Link saved!" if created else "This link is already in your bookmarks."
        prompt = (
            "Choose a folder, or keep the current one."
            if not created
            else "Choose a folder or leave it unsorted."
        )
        return Response(f"{status}\n\n{item_text}\n\n{prompt}", rows)
    count = prefix_saved + sum(created for _, _, created, _, _ in saved)
    already_count = prefix_existing + sum(not created for _, _, created, _, _ in saved)
    rows, labels = [], list(prefix_lines)
    for i, (_, item, _, _, _) in enumerate(saved, 1):
        category_name = category_names.get(item["category_id"])
        label = "Choose folder"
        action = "pick" if category_name else "batch"
        rows.append([button(f"{i}. {item['domain'][:35]} · {label}", f"{action}:{item['id']}:0")])
        labels.append(f"{i}. {item['title'][:64]} · {category_name or label}")
    rows.append([dashboard_button()])
    summary = f"{count} saved · {already_count} already in your bookmarks."
    if invalid:
        summary += f" Skipped {invalid} invalid."
    if failed_urls:
        retry_list = "\n".join(f"- {u}" for u in failed_urls[:5])
        summary += f"\n\nFailed to save (you can retry):\n{retry_list}"
    body = summary + ("\n\n" + "\n".join(labels) if labels else "")
    return Response(body[:4000], rows)


def dispatch(db, uid, action, argument, text, hidden_urls):
    account_commands = {"login", "create_account"}
    if action == "start" and argument in account_commands:
        action = argument
    account_action = action in account_commands
    user = db.get(User, uid)
    lang = bot_i18n.normalize_language(user.language)
    has_password = db.get(LoginCredential, uid) is not None
    needs_login = user.bot_signed_out or not has_password
    if action == "language":
        return Response(bot_i18n.t(lang, "choose_language"), language_buttons())
    if action.startswith("lang:"):
        chosen = action.split(":", 1)[1]
        if chosen not in bot_i18n.LANGUAGE_CODES:
            raise service.ServiceError(400, "Unsupported language.")
        user.language = chosen
        db.commit()
        rows = sign_in_menu(chosen) if needs_login else menu(chosen)
        return Response(bot_i18n.t(chosen, "language_updated"), rows)
    if action == "logout":
        sign_out_account(db, uid)
        return Response(
            bot_i18n.t(lang, "logged_out"),
            sign_in_menu(lang),
            menu_status=(uid, False),
        )
    if needs_login and not account_action:
        prompt = bot_i18n.t(lang, "welcome_signed_out") if action == "start" else ""
        rows = sign_in_menu(lang) + (language_buttons() if action == "start" else [])
        return Response(
            prompt + bot_i18n.t(lang, "signed_out_notice"),
            rows,
            menu_status=(uid, False) if action == "start" else None,
        )
    if action == "start" and argument.startswith("share_"):
        view_text, view_rows = bot_share.open_shared_token(db, uid, argument.removeprefix("share_"))
        return Response(view_text, view_rows)
    if action in {"start", "library:menu"}:
        rows = menu(lang) + (language_buttons() if action == "start" else [])
        return Response(
            bot_i18n.t(lang, "welcome_signed_in"),
            rows,
            menu_status=(uid, True) if action == "start" else None,
        )
    if action == "help":
        return Response(
            bot_i18n.t(lang, "help"),
            menu(lang),
        )
    if account_action or action == "web":
        try:
            url = dashboard_target()
        except ValueError:
            return Response("Set DASHBOARD_URL to a valid HTTP or HTTPS dashboard address.")
        if not has_password:
            message = "Create your username and password on the dashboard. This setup link expires in five minutes."
        elif action == "create_account":
            message = "You already have an account. Use your username and password to sign in to the dashboard."
        elif needs_login:
            message = "Use your username and password on the dashboard to sign in to the bot too."
        elif action == "login":
            message = "You’re already signed in to the bot."
        else:
            message = "Open your dashboard."
        if url.hostname in {"localhost", "127.0.0.1", "::1"}:
            message += " Open it in Telegram on this computer."
        if account_action:
            setup_token = None if has_password else issue_token(db, uid)
            link = dashboard_link(url, login=True, setup_token=setup_token)
            label = "Create account" if action == "create_account" and not has_password else DASHBOARD_BUTTON
            rows = [[Button(label, url=link)]]
        else:
            rows = [[dashboard_button(url)]]
        if action == "login" and not needs_login:
            rows.extend(menu()[1:])
        return Response(
            message,
            rows,
            private_link=True,
            menu_status=(uid, not needs_login) if account_action else None,
        )
    if match := re.fullmatch(r"vr:new:([A-Za-z0-9_-]{22}):0", action):
        return Response(bot_video.create_prompt(db, uid, match[1]), force_reply=True)
    if match := re.fullmatch(r"vr-folder-reply:([A-Za-z0-9_-]{22})", action):
        token = match[1]
        text, rows = bot_video.create_review_folder(db, uid, token, argument)
        if rows is None:
            return Response(bot_video.create_prompt(db, uid, token, text), force_reply=True)
        return Response(text, rows)
    if action.startswith("vr:"):
        text, rows = bot_video.review_action(db, uid, action)
        return Response(text, rows)
    if action == "topics":
        text, rows = bot_video.review_queue(db, uid)
        return Response(text, rows)
    if action == "stats":
        counts = service.stats(db, uid)
        return Response(
            f"{counts['total']} bookmarks · {counts['favorites']} favorites\n"
            f"{counts['categories']} categories · {counts['uncategorized']} uncategorized"
        )
    if action == "categories":
        text, rows = bot_library.folder_view(db, uid)
        return Response(text, rows, parse_mode="HTML")
    if action == "bookmarks":
        text, rows = bot_library.bookmarks(db, uid)
        return Response(text, rows, parse_mode="HTML")
    if match := re.fullmatch(r"library:(all|uncategorized):([0-9]{1,9})", action):
        view, page = match.groups()
        text, rows = bot_library.bookmarks(db, uid, int(page), uncategorized=view == "uncategorized")
        return Response(text, rows, parse_mode="HTML")
    if match := re.fullmatch(
        r"library:folder:(root|topics|[0-9a-f]{18}):([0-9]{1,9}):([0-9]{1,9})", action
    ):
        key, folders, bookmarks = match.groups()
        text, rows = bot_library.folder_view(db, uid, key, int(folders), int(bookmarks))
        return Response(text, rows, parse_mode="HTML")
    if match := re.fullmatch(r"library:new:(root|topics|[0-9a-f]{18})", action):
        prompt = bot_library.folder_prompt(db, uid, match[1])
        if prompt is None:
            return Response("This folder is unavailable.", [[button("Categories", "categories")]])
        return Response(prompt, force_reply=True)
    if match := re.fullmatch(r"rm:menu:([1-9][0-9]{0,17})", action):
        text, rows = bot_reminders.menu_response(db, uid, int(match[1]))
        return Response(text, rows)
    if match := re.fullmatch(r"rm:cmenu:([1-9][0-9]{0,17}):(y\d{1,2}m\d{1,3}d\d{1,4}h\d{1,4}n\d{1,6})", action):
        text, rows = bot_reminders.custom_menu_response(db, uid, int(match[1]), match[2])
        return Response(text, rows)
    if match := re.fullmatch(r"rm:uchoose:([1-9][0-9]{0,17}):([ymdhn]):(y\d{1,2}m\d{1,3}d\d{1,4}h\d{1,4}n\d{1,6})", action):
        text, rows = bot_reminders.unit_action_menu(db, uid, int(match[1]), match[2], match[3])
        return Response(text, rows)
    if match := re.fullmatch(r"rm:unit:([1-9][0-9]{0,17}):([ymdhn]):(y\d{1,2}m\d{1,3}d\d{1,4}h\d{1,4}n\d{1,6})", action):
        item_id, unit, spec = int(match[1]), match[2], match[3]
        service.get_bookmark(db, uid, item_id)
        return Response(bot_reminders.unit_prompt_response(item_id, unit, spec), force_reply=True)
    if match := re.fullmatch(r"rm:ureply:([1-9][0-9]{0,17}):([ymdhn]):(y\d{1,2}m\d{1,3}d\d{1,4}h\d{1,4}n\d{1,6})", action):
        item_id, unit, spec = int(match[1]), match[2], match[3]
        service.get_bookmark(db, uid, item_id)
        val, err = bot_reminders.parse_unit_value(unit, argument)
        if err is not None:
            return Response(bot_reminders.unit_prompt_response(item_id, unit, spec, err), force_reply=True)
        values = bot_reminders.parse_offset_spec(spec) or bot_reminders.parse_offset_spec(bot_reminders.ZERO_SPEC)
        values[unit] = val
        new_spec = bot_reminders.format_offset_spec(values)
        text, rows = bot_reminders.custom_menu_response(db, uid, item_id, new_spec)
        return Response(text, rows)
    if match := re.fullmatch(r"rm:pick:([1-9][0-9]{0,17}):(1h|tm)", action):
        text, rows = bot_reminders.confirmation_response(db, uid, int(match[1]), match[2])
        return Response(text, rows)
    if match := re.fullmatch(r"rm:dt:([1-9][0-9]{0,17})", action):
        text, rows = bot_reminders.dt_entry_response(db, uid, int(match[1]))
        return Response(text, rows)
    if match := re.fullmatch(r"rm:dty:([1-9][0-9]{0,17}):([0-9]{4})", action):
        text, rows = bot_reminders.dt_year_response(db, uid, int(match[1]), int(match[2]))
        return Response(text, rows)
    if match := re.fullmatch(r"rm:dtm:([1-9][0-9]{0,17}):([0-9]{4})", action):
        text, rows = bot_reminders.dt_month_response(db, uid, int(match[1]), int(match[2]))
        return Response(text, rows)
    if match := re.fullmatch(r"rm:dtd:([1-9][0-9]{0,17}):([0-9]{4}):([0-9]{1,2})", action):
        text, rows = bot_reminders.dt_day_response(db, uid, int(match[1]), int(match[2]), int(match[3]))
        return Response(text, rows)
    if match := re.fullmatch(r"rm:dth:([1-9][0-9]{0,17}):([0-9]{8})", action):
        text, rows = bot_reminders.dt_hour_response(db, uid, int(match[1]), match[2])
        return Response(text, rows)
    if match := re.fullmatch(r"rm:dtn:([1-9][0-9]{0,17}):([0-9]{8}):([0-9]{1,2})", action):
        text, rows = bot_reminders.dt_minute_response(db, uid, int(match[1]), match[2], int(match[3]))
        return Response(text, rows)
    if match := re.fullmatch(r"rm:dtnr:([1-9][0-9]{0,17}):([0-9]{8}):([0-9]{1,2}):([0-5])", action):
        text, rows = bot_reminders.dt_minute_range_response(
            db, uid, int(match[1]), match[2], int(match[3]), int(match[4])
        )
        return Response(text, rows)
    if match := re.fullmatch(r"rm:dtok:([1-9][0-9]{0,17}):([0-9]{12})(?::([01]))?", action):
        text, rows = bot_reminders.dt_confirm_response(
            db, uid, int(match[1]), match[2], int(match[3] or 0)
        )
        return Response(text, rows)
    if match := re.fullmatch(r"rm:tz:([1-9][0-9]{0,17}):(1h|tm|dt|c:y\d{1,2}m\d{1,3}d\d{1,4}h\d{1,4}n\d{1,6}):(.{1,64})", action):
        item_id, choice, raw_tz = int(match[1]), match[2], match[3]
        if raw_tz.isdigit() and 0 <= int(raw_tz) < len(bot_reminders.QUICK_TIMEZONES):
            raw_tz = bot_reminders.QUICK_TIMEZONES[int(raw_tz)][0]
        parsed = bot_reminders.parse_timezone(raw_tz)
        if parsed is None:
            return Response("Unrecognized timezone. Please try again.")
        user.timezone = parsed[0]
        db.commit()
        if choice == "dt":
            text, rows = bot_reminders.dt_year_response(db, uid, item_id)
        elif choice.startswith("c:"):
            text, rows = bot_reminders.custom_menu_response(db, uid, item_id, choice[2:])
        else:
            text, rows = bot_reminders.confirmation_response(db, uid, item_id, choice)
        return Response(text, rows)
    if match := re.fullmatch(r"rm:tzask:([1-9][0-9]{0,17}):(1h|tm|dt|c:y\d{1,2}m\d{1,3}d\d{1,4}h\d{1,4}n\d{1,6})", action):
        item_id, choice = int(match[1]), match[2]
        service.get_bookmark(db, uid, item_id)
        return Response(bot_reminders.timezone_prompt_response(item_id, choice), force_reply=True)
    if match := re.fullmatch(r"rm:tzreply:([1-9][0-9]{0,17}):(1h|tm|dt|c:y\d{1,2}m\d{1,3}d\d{1,4}h\d{1,4}n\d{1,6})", action):
        item_id, choice = int(match[1]), match[2]
        parsed = bot_reminders.parse_timezone(argument)
        if parsed is None:
            return Response(
                bot_reminders.timezone_prompt_response(
                    item_id, choice, "Invalid timezone. Example: Asia/Phnom_Penh or UTC+7."
                ),
                force_reply=True,
            )
        user.timezone = parsed[0]
        db.commit()
        if choice == "dt":
            text, rows = bot_reminders.dt_year_response(db, uid, item_id)
        elif choice.startswith("c:"):
            text, rows = bot_reminders.custom_menu_response(db, uid, item_id, choice[2:])
        else:
            text, rows = bot_reminders.confirmation_response(db, uid, item_id, choice)
        return Response(text, rows)
    if match := re.fullmatch(r"rm:confirm:([1-9][0-9]{0,17}):([0-9]{9,12})", action):
        item_id, epoch = int(match[1]), int(match[2])
        remind_at = datetime.fromtimestamp(epoch, UTC).replace(tzinfo=None)
        if remind_at <= bot_reminders.utcnow():
            return Response(
                "That reminder time has already passed. Please choose a new time.",
                [[button("⏰ Choose reminder time", f"rm:menu:{item_id}"), button("Back", f"card:{item_id}")]],
            )
        bot_reminders.schedule_reminder(db, uid, item_id, remind_at)
        item = service.get_bookmark(db, uid, item_id)
        when = bot_reminders.format_local_time(remind_at, user.timezone or "UTC")
        return Response(
            f"✅ Reminder set for {when}.\n\n{item['title'][:120]}",
            [
                [button("Reschedule / Cancel", f"rm:menu:{item_id}"), button("Back", f"card:{item_id}")],
                [dashboard_button()],
            ],
        )
    if match := re.fullmatch(r"rm:cancel:([1-9][0-9]{0,17})", action):
        item_id = int(match[1])
        bot_reminders.cancel_reminder(db, uid, item_id)
        return Response(
            "Reminder cancelled.",
            [[button("⏰ Set reminder", f"rm:menu:{item_id}"), button("Back", f"card:{item_id}")]],
        )
    if match := re.fullmatch(r"share:open:(all|uncategorized|folder:[0-9a-f]{18}):([0-9]{1,9})", action):
        scope, page = match[1], int(match[2])
        text, rows = bot_share.selection_view(db, uid, scope=scope, page=page, reset=True)
        return Response(text, rows)
    if match := re.fullmatch(r"share:page:([0-9]{1,9})", action):
        text, rows = bot_share.selection_view(db, uid, page=int(match[1]))
        return Response(text, rows)
    if match := re.fullmatch(r"share:toggle:([1-9][0-9]{0,17}):([0-9]{1,9})", action):
        text, rows = bot_share.toggle_selection(db, uid, int(match[1]), int(match[2]))
        return Response(text, rows)
    if match := re.fullmatch(r"share:notes:([0-9]{1,9})", action):
        text, rows = bot_share.toggle_notes(db, uid, page=int(match[1]))
        return Response(text, rows)
    if action == "share:pnotes":
        text, rows = bot_share.toggle_notes(db, uid, in_preview=True)
        return Response(text, rows)
    if action == "share:preview":
        text, rows = bot_share.preview_view(db, uid, page=0)
        return Response(text, rows)
    if match := re.fullmatch(r"share:prevpage:([0-9]{1,4})", action):
        text, rows = bot_share.preview_view(db, uid, page=int(match[1]))
        return Response(text, rows)
    if match := re.fullmatch(r"share:confirm(?::([0-9a-f]{16}))?", action):
        text, rows, messages = bot_share.confirm_share(db, uid, expected_token=match[1])
        return Response(text, rows, extra_messages=tuple(messages))
    if match := re.fullmatch(r"share:linkask:([0-9a-f]{16})", action):
        text, rows = bot_share.share_link_warning(db, uid, expected_token=match[1])
        return Response(text, rows)
    if match := re.fullmatch(r"share:linkcreate:([0-9a-f]{16})", action):
        text, rows = bot_share.create_share_link(db, uid, expected_token=match[1])
        return Response(text, rows)
    if match := re.fullmatch(r"share:revoke:([1-9][0-9]{0,17})", action):
        text, rows = bot_share.revoke_share_link(db, uid, int(match[1]))
        return Response(text, rows)
    if match := re.fullmatch(r"shview:([A-Za-z0-9_-]{16,40}):([0-9]{1,9})", action):
        text, rows = bot_share.shared_bundle_view(db, uid, match[1], page=int(match[2]))
        return Response(text, rows)
    if match := re.fullmatch(r"shcopy:([A-Za-z0-9_-]{16,40}):([0-9]{1,9}):([0-9]{1,9})", action):
        text, rows = bot_share.shared_item_copy(db, uid, match[1], index=int(match[2]), page=int(match[3]))
        return Response(text, rows)
    if match := re.fullmatch(r"shsave:([A-Za-z0-9_-]{16,40}):([0-9]{1,9}):([0-9]{1,9})", action):
        text, rows = bot_share.shared_item_save(db, uid, match[1], index=int(match[2]), page=int(match[3]))
        return Response(text, rows)
    if match := re.fullmatch(r"shsaveall:([A-Za-z0-9_-]{16,40}):([0-9]{1,9})", action):
        text, rows = bot_share.shared_bundle_save_all(db, uid, match[1], page=int(match[2]))
        return Response(text, rows)
    if action == "share:cancel":
        bot_share.clear_draft(db, uid)
        return Response("Share cancelled.", [[button("My Bookmarks", "bookmarks"), dashboard_button()]])
    if match := re.fullmatch(r"recaccept:([1-9][0-9]{0,17}):([1-9][0-9]{0,17})", action):
        item_id, cid = int(match[1]), int(match[2])
        categories = service.list_categories(db, uid)
        category = next((c for c in categories if c["id"] == cid), None)
        if category is None:
            return Response("This folder is unavailable.")
        item = service.update_bookmark(db, uid, item_id, category_id=cid)
        service.record_folder_feedback(
            db, uid, action="accepted", bookmark_id=item_id, suggested_category_id=cid, chosen_category_id=cid
        )
        return filed_bookmark(db, uid, item, category["name"], lang)
    if match := re.fullmatch(r"recnext:([1-9][0-9]{0,17}):([0-9]{1,2}):([1-9][0-9]{0,17})", action):
        item_id, next_index, rejected_cid = int(match[1]), int(match[2]), int(match[3])
        service.record_folder_feedback(
            db, uid, action="rejected", bookmark_id=item_id, suggested_category_id=rejected_cid
        )
        item = service.get_bookmark(db, uid, item_id)
        data = service.recommend_for_bookmark(db, uid, item_id, limit=5)
        return recommendation_response(db, uid, item, data["recommendations"], index=next_index, status="🔄 Next suggestion")
    if match := re.fullmatch(r"recskip:([1-9][0-9]{0,17}):([1-9][0-9]{0,17})", action):
        item_id, skipped_cid = int(match[1]), int(match[2])
        service.record_folder_feedback(
            db, uid, action="skipped", bookmark_id=item_id, suggested_category_id=skipped_cid
        )
        return Response("Bookmark kept uncategorized.", [*folder_rows(item_id), tag_actions(item_id), [dashboard_button()]])
    if match := re.fullmatch(r"reanalyze:([1-9][0-9]{0,17})", action):
        item_id = int(match[1])
        item = service.get_bookmark(db, uid, item_id)
        data = service.reanalyze_bookmark(db, uid, item_id, limit=5)
        if data["filed"]:
            updated, path = data["filed"]
            response = filed_bookmark(db, uid, updated, path)
            response.text = f"🔄 Reanalyzed bookmark\n{response.text}"
            if data["language"]:
                response.text += f"\nLanguage: {data['language']}"
            if data["summary"]:
                response.text += f"\nSummary: {data['summary'][:350]}"
            return response
        return recommendation_response(
            db, uid, item,
            data["recommendations"],
            index=0,
            status="🔄 Reanalyzed bookmark",
            yt_lang=data.get("language", ""),
            yt_summary=data.get("summary", ""),
        )
    if action == "suggestions":
        pending = service.list_folder_suggestions(db, uid)
        if not pending:
            return Response("No new folder suggestions right now.", [[dashboard_button()]])
        top = pending[0]
        rows = [
            [button(f"📁 Create {top['name']}", f"fsaccept:{top['topic_key']}")],
            [button("Choose existing folder", "categories"), button("Dismiss", f"fsdismiss:{top['topic_key']}")],
        ]
        return Response(
            f"💡 Suggested new folder\n\nYou have saved {top['count']} bookmarks about {top['name']}.\n"
            f"Would you like to organize them into a new folder?\n\n📁 {top['name']}",
            rows,
        )
    if match := re.fullmatch(r"fsaccept:([a-z0-9-]+)", action):
        topic_key = match[1]
        pending = service.list_folder_suggestions(db, uid)
        target = next((s for s in pending if s["topic_key"] == topic_key), None)
        if target is None:
            return Response("This folder suggestion is no longer available.", [[dashboard_button()]])
        result = service.accept_folder_suggestion(
            db,
            uid,
            topic_key=topic_key,
            name=target["name"],
            move_bookmark_ids=target["bookmark_ids"],
        )
        return Response(
            f"✅ Created folder 📁 {result['category']['name']} and organized {result['moved']} bookmark(s).",
            [[dashboard_button()]],
        )
    if match := re.fullmatch(r"fsdismiss:([a-z0-9-]+)", action):
        service.dismiss_folder_suggestion(db, uid, match[1])
        return Response("Folder suggestion dismissed.", [[dashboard_button()]])
    if action == "tags":
        tags = service.list_tags(db, uid)
        rows = [[button(f"#{t['name']}", f"tagview:{t['id']}:0")] for t in tags[:20]]
        rows.append([button("➕ Create tag", "newtag"), dashboard_button()])
        heading = "Choose a tag to filter your bookmarks:" if tags else "No tags yet. Tap Create tag to add one."
        return Response(heading, rows)
    if action == "newtag":
        if not argument:
            return Response(NEW_TAG_PROMPT, force_reply=True)
        name = argument.strip()
        if not name or len(name) > 80:
            return Response("Use a tag name between 1 and 80 characters.", force_reply=True)
        try:
            tag = service.create_tag(db, uid, name)
        except service.ServiceError as error:
            if error.status_code != 409:
                raise
            return Response(f"Tag #{name} already exists.", [[button("🏷 Filter by tag", "tags")]])
        return Response(f"✅ Created tag #{tag['name']}.", [[button("🏷 Filter by tag", "tags"), dashboard_button()]])
    if match := re.fullmatch(r"tagview:([1-9][0-9]{0,17}):([0-9]{1,9})", action):
        tid = int(match[1])
        tags = service.list_tags(db, uid)
        tag = next((t for t in tags if t["id"] == tid), None)
        if tag is None:
            return Response("That tag is unavailable.", [[button("🏷 Filter by tag", "tags")]])
        items, total = service.list_bookmarks(db, uid, tag_id=tid, limit=8)
        rows = [[button("🏷 All tags", "tags"), dashboard_button()]]
        if not items:
            return Response(f"No bookmarks tagged #{tag['name']} yet.", rows)
        listing = "\n".join(f"{n}. {b['title'][:100]}\n{b['url'][:200]}" for n, b in enumerate(items, 1))
        return Response(f"Tag #{tag['name']} ({total})\n\n{listing}", rows)
    if match := re.fullmatch(r"tagpick:([1-9][0-9]{0,17}):([0-9]{1,9})", action):
        return tag_picker_response(db, uid, int(match[1]), int(match[2]))
    if match := re.fullmatch(r"tag(on|off):([1-9][0-9]{0,17}):([1-9][0-9]{0,17})", action):
        item = service.select_bookmark_tag(db, uid, int(match[2]), int(match[3]), match[1] == "on")
        names = ", ".join(f"#{tag['name']}" for tag in item["tags"]) or "None"
        line = f"Tags: {names}"
        pattern = r"(?m)^(?:Auto tags|Tags): .*"
        updated = re.sub(pattern, lambda _: line, text, count=1) if re.search(pattern, text) else f"{text}\n{line}"
        return Response(updated, bot_tags.shortcuts(db, uid, item))
    if match := re.fullmatch(r"tagtoggle:([1-9][0-9]{0,17}):([1-9][0-9]{0,17})", action):
        item_id, tid = int(match[1]), int(match[2])
        item = service.get_bookmark(db, uid, item_id)
        selected = all(t["id"] != tid for t in item["tags"])
        updated_item = service.select_bookmark_tag(db, uid, item_id, tid, selected)
        return tag_picker_response(db, uid, item_id, item=updated_item)
    if match := re.fullmatch(r"(tagnew|bookmark-tag-reply):([1-9][0-9]{0,17})", action):
        command, item_id = match.groups()
        item = service.get_bookmark(db, uid, int(item_id))
        if command == "tagnew":
            return bookmark_tag_prompt(item_id)
        new_names = [part.strip().lstrip("#") for part in argument.split(",") if part.strip().lstrip("#")]
        if not new_names or any(len(n) > 80 for n in new_names):
            return bookmark_tag_prompt(item_id, "Enter one or more tag names (max 80 characters each).")
        merged = list(dict.fromkeys([t["name"] for t in item["tags"]] + new_names))[:32]
        updated = service.update_bookmark(db, uid, int(item_id), tags=merged)
        tag_list = ", ".join(f"#{t['name']}" for t in updated["tags"])
        return Response(
            f"✅ Tags saved: {tag_list}\n\n{updated['title'][:120]}",
            [*folder_rows(updated["id"]), tag_actions(updated["id"]), [dashboard_button()]],
        )
    if match := re.fullmatch(r"card:([1-9][0-9]{0,17})", action):
        item = service.get_bookmark(db, uid, int(match[1]))
        name = next((c["name"] for c in service.list_categories(db, uid)
                     if c["id"] == item["category_id"]), "Uncategorized")
        return filed_bookmark(db, uid, item, name, lang)
    if match := re.fullmatch(r"subchoose:([0-9]{1,18}):([0-9a-f]{18})", action):
        # Old Telegram messages used subchoose for a direct parent selection.
        action = f"subpick:{match[1]}:0:{match[2]}"
    if match := re.fullmatch(r"(subpick|pick):([0-9]{1,18}):([0-9]{1,9})(?::(topics|[0-9a-f]{18}))?", action):
        mode, raw_id, page, key = match.groups()
        item_id = int(raw_id)
        item = service.get_bookmark(db, uid, item_id) if item_id or mode == "pick" else None
        title = item["title"] if mode == "pick" else None
        return Response(*bot_library.folder_picker(
            db, uid, item_id, int(page), key or bot_library.TOPICS_KEY, title=title
        ))
    if match := re.fullmatch(r"(subnew|subreply):([0-9]{1,18}):([0-9a-f]{18})", action):
        command, raw_id, key = match.groups()
        item_id = int(raw_id)
        if item_id:
            service.get_bookmark(db, uid, item_id)
        return subfolder_response(db, uid, item_id, key, argument if command == "subreply" else None)
    if action == "newfolder":
        if not argument:
            return Response(bot_library.FOLDER_PROMPT, force_reply=True)
        text, rows = bot_library.create_folder(db, uid, argument)
        return Response(text, rows)
    if match := re.fullmatch(r"(picknew|bookmark-folder-reply):([1-9][0-9]{0,17})", action):
        command, item_id = match.groups()
        service.get_bookmark(db, uid, int(item_id))
        if command == "picknew":
            return bookmark_folder_prompt(item_id)
        name = bot_library.folder_name(argument)
        if name is None:
            return bookmark_folder_prompt(item_id, bot_library.FOLDER_NAME_ERROR)
        try:
            item = service.update_bookmark(db, uid, int(item_id), new_category_name=name)
        except service.ServiceError as error:
            if error.status_code != 409:
                raise
            return bookmark_folder_prompt(item_id, "That folder name is already in use. Try another name.")
        return filed_bookmark(db, uid, item, name)
    if action == "search":
        if not argument:
            return Response("What would you like to find? Try /search design.")
        items, total = service.list_bookmarks(db, uid, q=argument, limit=8)
        if not items:
            return Response("No matching bookmarks.")
        return Response(
            f"Search results ({total})"
            + "\n\n"
            + "\n".join(f"{n}. {b['title'][:100]}\n{b['url'][:200]}" for n, b in enumerate(items, 1)),
            [[dashboard_button()]],
        )
    if re.fullmatch(r"(batch|set):[1-9][0-9]{0,17}:[0-9]{1,18}", action):
        command, item_id, value = action.split(":")
        item = service.get_bookmark(db, uid, int(item_id))
        categories = service.list_categories(db, uid)
        if command == "set":
            cid = int(value) or None
            category = next((c for c in categories if c["id"] == cid), None)
            if cid and category is None:
                return Response("This category is unavailable.")
            item = service.update_bookmark(db, uid, int(item_id), category_id=cid)
            name = category["name"] if category else "Uncategorized"
            return filed_bookmark(db, uid, item, name, lang)
        if command == "batch":
            recs = service.recommend_for_bookmark(db, uid, item["id"], limit=5)["recommendations"]
            rows = bot_folders.choice_rows(
                [rec["category"] for rec in recs], bot_folders.last_folder(db, uid),
                lambda cid: f"set:{item_id}:{cid}",
            )
            if rows:
                rows.extend(folder_rows(item_id))
                return Response(f"Choose a folder for {item['title'][:120]}", rows)
        return Response(*bot_library.folder_picker(db, uid, item["id"], title=item["title"]))
    if action == "capture":
        return capture(db, uid, text, hidden_urls, lang)
    return Response("Use /help to see available commands.")


def process(sender, action, argument, text, hidden_urls):
    with SessionLocal() as db:
        # Handle dashboard-first Telegram linking before creating any placeholder User row.
        if (action == "start" and argument.startswith("link_")) or action == "link":
            raw_token = argument.removeprefix("link_").strip() if action == "start" else argument.strip()
            if not re.fullmatch(r"[A-Za-z0-9_-]{16,40}", raw_token):
                return Response(
                    "Invalid Telegram link code. Open Settings → Sign-in methods on the dashboard to generate a fresh link."
                )
            return Response(
                "🔗 Connect this Telegram account to your Smart Bookmark dashboard account?\n\n"
                "Tap Confirm below to link them. If this Telegram account already belongs to another "
                "Smart Bookmark account, both accounts will be preserved.",
                [
                    [button("✅ Confirm connect", f"tglink:ok:{raw_token}")],
                    [button("Cancel", "tglink:no")],
                ],
            )
        if action == "tglink:no":
            return Response("Telegram linking cancelled.")
        if match := re.fullmatch(r"tglink:ok:([A-Za-z0-9_-]{16,40})", action):
            ok, msg = auth_accounts.confirm_telegram_link(
                db,
                raw_token=match[1],
                telegram_id=sender.id,
                username=sender.username,
                first_name=sender.first_name,
            )
            return Response(msg, menu() if ok else None)
        user = service.get_or_create_user(db, sender.id, sender.username, sender.first_name)
        return dispatch(db, user.id, action, argument, text, hidden_urls)


def claim_telegram_update(update_id: int, user_id: int | None) -> bool:
    """Return True if this update_id has not been processed before and is now claimed."""
    with SessionLocal() as db:
        db.add(ProcessedTelegramUpdate(update_id=update_id, user_id=user_id))
        try:
            db.commit()
            return True
        except IntegrityError:
            db.rollback()
            return False


def release_telegram_update(update_id: int):
    with SessionLocal() as db:
        db.execute(delete(ProcessedTelegramUpdate).where(ProcessedTelegramUpdate.update_id == update_id))
        db.commit()


async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat, sender = update.effective_chat, update.effective_user
    query, message = update.callback_query, update.effective_message
    if not chat or not sender or chat.type != "private" or sender.id != chat.id or not message:
        if query:
            await query.answer()
        return
    limiter = context.bot_data.setdefault("limiter", RateLimiter())
    if not limiter.accept(sender.id):
        if query:
            await query.answer("Please wait a minute before trying again.")
        else:
            await message.reply_text("Please wait a minute before trying again.")
        return
    text = message.text or message.caption or ""
    hidden_urls = []
    argument = ""
    replied = getattr(message, "reply_to_message", None)
    author = getattr(replied, "from_user", None)
    prompt = (replied.text or "") if author and author.id == context.bot.id else ""
    if query:
        await query.answer()
        action = query.data or ""
    elif text.startswith("/") and not (text.strip() == "/back" and prompt.startswith(CHILD_PROMPT + "\n")):
        command, _, argument = text.partition(" ")
        action = command[1:].split("@")[0].lower()
        argument = argument.strip()
    else:
        action = "capture"
        if prompt:
            if prompt == bot_library.FOLDER_PROMPT:
                action, argument = "newfolder", text.strip()
            elif prompt.startswith(CHILD_PROMPT + "\n"):
                lines = prompt.split("\n", 3)
                if len(lines) >= 3 and lines[2].startswith("Inside "):
                    item_id = "0" if lines[1] == "Categories" else lines[1].removeprefix("Bookmark #")
                    key = bot_library.parent_key(lines[2].removeprefix("Inside "))
                    if text.strip() == "/back":
                        action = f"subpick:{item_id}:0:{key}"
                    else:
                        action, argument = f"subreply:{item_id}:{key}", text.strip()
            elif prompt.startswith(bot_library.SUBFOLDER_PROMPT):
                parent = prompt.removeprefix(bot_library.SUBFOLDER_PROMPT)
                action, argument = "newfolder", f"{parent} / {text.strip()}"
            elif prompt.startswith(BOOKMARK_FOLDER_PROMPT + "\nBookmark #"):
                item_id = prompt.split("\n", 2)[1].removeprefix("Bookmark #")
                action, argument = f"bookmark-folder-reply:{item_id}", text.strip()
            elif prompt.startswith(BOOKMARK_TAG_PROMPT + "\nBookmark #"):
                item_id = prompt.split("\n", 2)[1].removeprefix("Bookmark #")
                action, argument = f"bookmark-tag-reply:{item_id}", text.strip()
            elif prompt.startswith(NEW_TAG_PROMPT):
                action, argument = "newtag", text.strip()
            elif prompt.startswith(bot_reminders.TIMEZONE_PROMPT + "\n"):
                parsed_tz_reply = bot_reminders.parse_timezone_prompt_reply(prompt)
                if parsed_tz_reply is not None:
                    item_id, choice = parsed_tz_reply
                    action, argument = f"rm:tzreply:{item_id}:{choice}", text.strip()
            elif prompt.startswith(bot_reminders.UNIT_PROMPT_PREFIX):
                parsed_unit_reply = bot_reminders.parse_unit_prompt_reply(prompt)
                if parsed_unit_reply is not None:
                    item_id, unit, offset_spec = parsed_unit_reply
                    action, argument = f"rm:ureply:{item_id}:{unit}:{offset_spec}", text.strip()
            elif prompt.startswith(bot_video.CREATE_PROMPT + "\n"):
                token = prompt.split("\n", 2)[1]
                action, argument = f"vr-folder-reply:{token}", text.strip()
        entities = message.entities or message.caption_entities or ()
        hidden_urls = [e.url for e in entities if e.type == MessageEntity.TEXT_LINK and e.url]
        # URL entities can omit the scheme when Telegram recognizes a bare domain.
        for entity in entities:
            if entity.type == MessageEntity.URL:
                value = (
                    message.parse_entity(entity)
                    if message.text
                    else message.parse_caption_entity(entity)
                )
                if "://" not in value:
                    hidden_urls.append("https://" + value)
    claimed_update_id = None
    update_id = getattr(update, "update_id", None)
    if query is None and action == "capture" and isinstance(update_id, int) and update_id > 0:
        if not await asyncio.to_thread(claim_telegram_update, update_id, sender.id):
            return
        claimed_update_id = update_id
    try:
        result = await asyncio.to_thread(process, sender, action, argument, text, hidden_urls)
    except service.ServiceError:
        result = Response("That bookmark or category is unavailable. Use /bookmarks to refresh.")
    except Exception:
        if claimed_update_id is not None:
            await asyncio.to_thread(release_telegram_update, claimed_update_id)
        raise
    if query and action.startswith(("tagon:", "tagoff:")):
        previous = getattr(message, "reply_markup", None)
        if previous and result.rows is not None:
            rows = []
            replaced = False
            for row in previous.inline_keyboard:
                if (row[0].callback_data or "").startswith(("tagon:", "tagoff:")):
                    if not replaced:
                        rows.extend(result.rows)
                        replaced = True
                else:
                    rows.append(row)
            result.rows = rows
    markup = InlineKeyboardMarkup(result.rows) if result.rows else None
    if result.force_reply:
        if result.text.startswith(bot_reminders.UNIT_PROMPT_PREFIX):
            placeholder = "Enter a number"
        elif result.text.startswith(bot_reminders.TIMEZONE_PROMPT):
            placeholder = "Asia/Phnom_Penh or UTC+7"
        else:
            placeholder = "Folder name"
        markup = ForceReply(input_field_placeholder=placeholder)
    options = {"reply_markup": markup, "disable_web_page_preview": True}
    if result.parse_mode:
        options["parse_mode"] = result.parse_mode
    if query and not result.force_reply and action.startswith(
        ("set:", "pick:", "subpick:", "subchoose:", "card:", "vr:", "library:", "lang:", "tagon:", "tagoff:", "tagpick:", "tagtoggle:", "tagview:", "recaccept:", "recnext:", "recskip:", "reanalyze:", "fsaccept:", "fsdismiss:", "rm:", "share:", "shview:", "shcopy:", "shsave:", "shsaveall:", "tglink:")
    ):
        try:
            await query.edit_message_text(result.text, **options)
            for extra in result.extra_messages:
                await message.reply_text(extra, disable_web_page_preview=True)
            return
        except BadRequest as error:
            if "message is not modified" in str(error).lower():
                for extra in result.extra_messages:
                    await message.reply_text(extra, disable_web_page_preview=True)
                return
    reply = await message.reply_text(result.text, protect_content=result.private_link, **options)
    for extra in result.extra_messages:
        await message.reply_text(extra, disable_web_page_preview=True)
    if result.video_jobs:
        await bot_video.schedule(result.video_jobs, message, context, SessionLocal)
    if result.menu_status is not None:
        uid, signed_in = result.menu_status
        await asyncio.to_thread(remember_login_prompt, uid, reply.message_id, signed_in)


def prompt_deadline(signed_in):
    return now() + (timedelta(days=14) if signed_in else timedelta(minutes=5))


def remember_login_prompt(user_id, message_id, signed_in):
    with SessionLocal() as db:
        db.merge(
            BotLoginPrompt(
                user_id=user_id,
                message_id=message_id,
                expires_at=prompt_deadline(signed_in),
                signed_in=signed_in,
            )
        )
        db.commit()


def get_login_prompts():
    with SessionLocal() as db:
        signed_in = User.bot_signed_out.is_(False) & LoginCredential.user_id.is_not(None)
        return db.execute(
            select(
                BotLoginPrompt.user_id,
                BotLoginPrompt.message_id,
                BotLoginPrompt.expires_at,
                User.telegram_id,
                signed_in.label("signed_in"),
            )
            .join(User, User.id == BotLoginPrompt.user_id)
            .outerjoin(LoginCredential, LoginCredential.user_id == User.id)
            .where(
                or_(
                    BotLoginPrompt.expires_at <= now(),
                    BotLoginPrompt.signed_in != signed_in,
                )
            )
            .order_by(BotLoginPrompt.expires_at)
            .limit(20)
        ).all()


def forget_login_prompt(user_id, message_id):
    with SessionLocal() as db:
        db.execute(
            delete(BotLoginPrompt).where(
                BotLoginPrompt.user_id == user_id, BotLoginPrompt.message_id == message_id
            )
        )
        db.commit()


def mark_menu_updated(user_id, message_id, signed_in):
    with SessionLocal() as db:
        db.execute(
            update(BotLoginPrompt)
            .where(BotLoginPrompt.user_id == user_id, BotLoginPrompt.message_id == message_id)
            .values(signed_in=signed_in, expires_at=prompt_deadline(signed_in))
        )
        db.commit()


async def refresh_login_prompts(bot):
    for uid, message_id, expires_at, telegram_id, signed_in in await asyncio.to_thread(
        get_login_prompts
    ):
        if expires_at <= now():
            await asyncio.to_thread(forget_login_prompt, uid, message_id)
            continue
        text = (
            "✅ Signed in. Send a link to save it, or open My Bookmarks."
            if signed_in
            else "Signed out of Smart Bookmark. Sign in to view or save bookmarks."
        )
        try:
            await bot.edit_message_text(
                chat_id=telegram_id,
                message_id=message_id,
                text=text,
                reply_markup=InlineKeyboardMarkup(menu() if signed_in else sign_in_menu()),
            )
        except (BadRequest, Forbidden):
            await asyncio.to_thread(forget_login_prompt, uid, message_id)
        except RetryAfter as error:
            delay = error.retry_after
            return delay.total_seconds() if isinstance(delay, timedelta) else delay
        except TelegramError:
            continue
        else:
            await asyncio.to_thread(mark_menu_updated, uid, message_id, signed_in)
    return 2


async def watch_login_prompts(bot):
    while True:
        try:
            delay = await refresh_login_prompts(bot)
            await bot_reminders.dispatch_due_reminders(bot, SessionLocal)
        except SQLAlchemyError as error:
            logging.getLogger(__name__).warning(
                "Telegram sign-in refresh failed (%s)", type(error).__name__
            )
            delay = 5
        await asyncio.sleep(delay)


async def stop_login_watcher(application):
    task = application.bot_data.pop("login_watcher", None)
    if task:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


async def handle_error(update, context):
    # Telegram exceptions and update representations can contain private URLs.
    logging.getLogger(__name__).error("Telegram update failed (%s)", type(context.error).__name__)


async def configure_chat_menu(bot):
    await bot.set_my_commands(
        [
            BotCommand("start", "Open the bookmark menu"),
            BotCommand("bookmarks", "Browse all bookmarks"),
            BotCommand("categories", "Browse category folders"),
            BotCommand("tags", "Filter bookmarks by tag"),
            BotCommand("newfolder", "Create a folder"),
            BotCommand("topics", "Review saved video topics"),
            BotCommand("search", "Search bookmarks"),
            BotCommand("stats", "Show bookmark counts"),
            BotCommand("language", "Choose language"),
            BotCommand("create_account", "Create a Smart Bookmark account"),
            BotCommand("login", "Sign in to dashboard"),
            BotCommand("logout", "Sign out of the bot"),
            BotCommand("web", "Open dashboard"),
            BotCommand("help", "Show help"),
        ],
        scope=BotCommandScopeAllPrivateChats(),
    )
    url = mini_app_url()
    menu = (
        MenuButtonWebApp(text="Open", web_app=WebAppInfo(telegram_dashboard_url(urlsplit(url))))
        if url
        else MenuButtonCommands()
    )
    await bot.set_chat_menu_button(menu_button=menu)


async def announce_connection(application):
    try:
        await configure_chat_menu(application.bot)
    except TelegramError as error:
        logging.getLogger(__name__).warning("Telegram menu setup failed (%s)", type(error).__name__)
    application.bot_data["login_watcher"] = asyncio.create_task(watch_login_prompts(application.bot))
    print(
        f"Connected to @{application.bot.username}. Open its Telegram chat and send /start.", flush=True
    )


def main():
    load_dotenv()
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN before starting the Telegram worker.")
    # PTB startup and retry errors can carry credentials in both the message
    # and its chained exception. Sanitize before any logging handler sees them.
    original_factory = logging.getLogRecordFactory()

    def safe_record(*args, **kwargs):
        record = original_factory(*args, **kwargs)
        if record.name.partition(".")[0] in {"telegram", "httpx", "httpcore", "asyncio"}:
            record.msg = "Telegram worker library event"
            record.args = ()
            record.exc_info = record.exc_text = record.stack_info = None
        return record

    logging.setLogRecordFactory(safe_record)
    try:
        app = (
            Application.builder()
            .token(token)
            .post_init(announce_connection)
            .post_stop(stop_login_watcher)
            .post_shutdown(stop_login_watcher)
            .build()
        )
        app.add_handler(CallbackQueryHandler(handle))
        app.add_handler(
            MessageHandler(filters.ChatType.PRIVATE & (filters.TEXT | filters.CAPTION), handle)
        )
        app.add_error_handler(handle_error)
        print("Connecting to Telegram...", flush=True)
        app.run_polling(allowed_updates=["message", "callback_query"])
    except KeyboardInterrupt:
        print("Bot stopped.")
    except InvalidToken:
        raise SystemExit(
            "Telegram rejected TELEGRAM_BOT_TOKEN. Check the worker configuration."
        ) from None
    except Exception as error:  # noqa: BLE001 - third-party exceptions may contain the token
        raise SystemExit(f"Telegram polling stopped ({type(error).__name__}).") from None
    finally:
        logging.setLogRecordFactory(original_factory)


if __name__ == "__main__":
    main()
