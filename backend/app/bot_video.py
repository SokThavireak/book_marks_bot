"""Background video reading and user-confirmed filing in private Telegram chats."""

import asyncio
import re
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import TelegramError

from . import (
    bot_folders,
    bot_library,
    bot_tags,
    service,
    smart_folders,
    video_reader,
    video_review,
    video_translation,
)
from .bookmark_titles import bookmark_title, has_placeholder_title
from .categorization import rank_categories, suggest_tags
from .models import LoginCredential, User
from .page_metadata import PageMetadata, fetch_metadata
from .translate import translate_to_english

CODING = "Information Technology / Coding"
CREATE_PROMPT = "Reply with the new folder name for this video."
TOPICS = {
    "Programming": CODING,
    "Artificial Intelligence": "Information Technology / Artificial Intelligence",
    "Technology": "Information Technology / Technology",
}


@dataclass(frozen=True)
class Job:
    uid: int
    bookmark_id: int
    url: str
    title: str
    caption: str
    review: dict | None


def topic(text):
    ranked = rank_categories("", text)
    runner_up = ranked[1][1] if len(ranked) > 1 else 0
    if ranked and ranked[0][1] >= 3 and ranked[0][1] - runner_up >= 3:
        label = ranked[0][0]
        return TOPICS.get(label, label)
    return "Videos / Other"


def button(text, op, token, value=0):
    return InlineKeyboardButton(text, callback_data=f"vr:{op}:{token}:{value}")


def proposal(db, uid, review, *, summary_limit=2300, evidence=""):
    token = review["token"]
    text = f"Suggested folder: {review['category_name']}\nBased on: {review['basis']}"
    if review["summary"]:
        text += "\n\n" + review["summary"][:summary_limit]
    else:
        text += "\n\nNo video summary available. To review the footage, send the video file with this link in its caption."
    rows = [
        [button("Accept folder", "accept", token), button("Change folder", "pick", token)],
        [button("Skip topic filing", "skip", token)],
    ]
    item = service.get_bookmark(db, uid, review["bookmark_id"])
    ranked = smart_folders.recommend_folders(
        db, uid, service.list_categories(db, uid), item["url"], evidence or review["summary"] or "",
        PageMetadata(item["title"], item["description"] or ""),
        tuple(tag["name"] for tag in item["tags"]), limit=5,
    )
    rows.extend(bot_folders.choice_rows(
        [rec.category for rec in ranked],
        bot_folders.last_folder(db, uid),
        lambda cid: f"vr:accept:{token}:{cid}",
        primary=review["category_name"],
    ))
    rows.extend(bot_tags.shortcuts(db, uid, item, evidence or review["summary"] or ""))
    rows.append([InlineKeyboardButton("🏷 Add tag", callback_data=f"tagpick:{item['id']}:0")])
    return text, rows


def review_queue(db, uid):
    review = video_review.next_video_review(db, uid)
    if review is None:
        return "Send another video to review its topic.", []
    if review["state"] == "draft":
        return "A saved video is waiting for its topic. Resend its link if you need to retry.", []
    text, rows = proposal(db, uid, review, summary_limit=850)
    return f"Next video\n{review['url'][:500]}\n{text}", rows


def review_complete(db, uid, notice):
    next_text, rows = review_queue(db, uid)
    return f"{notice}\n\n{next_text}", rows


def folder_confirmation(name, token, accept_op="accept", value=0):
    return f"File this video under {name}?", [
        [button("Accept folder", accept_op, token, value)],
        [button("Back to all folders", "pick", token), button("Original suggestion", "accept", token)],
        [button("Skip topic filing", "skip", token)],
    ]


def create_prompt(db, uid, token, notice=""):
    if video_review.get_video_review(db, uid, token)["state"] != "pending":
        raise service.ServiceError(409, "This video review is no longer available.")
    return f"{CREATE_PROMPT}\n{token}" + (f"\n\n{notice}" if notice else "")


def create_review_folder(db, uid, token, name):
    if video_review.get_video_review(db, uid, token)["state"] != "pending":
        raise service.ServiceError(409, "This video review is no longer available.")
    name = bot_library.folder_name(name)
    if name is None:
        return bot_library.FOLDER_NAME_ERROR, None
    try:
        folder = service.create_category(db, uid, name)
    except service.ServiceError as error:
        if error.status_code != 409:
            raise
        return "That folder name is already in use.", None
    return folder_confirmation(folder["name"], token, value=folder["id"])


def review_action(db, uid, action):
    match = re.fullmatch(
        r"vr:(accept|pick|choose|coding|filecoding|skip):([\w-]{22}):(\d{1,18})", action
    )
    if not match:
        raise service.ServiceError(400, "Invalid review button.")
    op, token, value = match.groups()
    value = int(value)
    review = video_review.get_video_review(db, uid, token)
    if op == "skip":
        video_review.dismiss_video_review(db, uid, token)
        return review_complete(db, uid, "Bookmark kept. Topic filing skipped.")
    if op in {"accept", "filecoding"}:
        name = video_review.accept_video_review(
            db, uid, token, category_id=value or None, folder_name=CODING if op == "filecoding" else None
        )
        notice = f"Filed under {name}."
        if review["summary"]:
            notice += f"\n\n{review['summary'][:320]}"
        return review_complete(db, uid, notice)
    if op == "coding":
        return folder_confirmation(CODING, token, "filecoding")
    categories = [c for c in service.list_categories(db, uid) if not c.get("site_key")]
    if op == "choose":
        selected = next((c for c in categories if c["id"] == value), None)
        if not selected:
            raise service.ServiceError(404, "Folder unavailable.")
        return folder_confirmation(selected["name"], token, value=value)
    rows = [[button(c["name"], "choose", token, c["id"])] for c in categories[value : value + 8]]
    if value == 0 and not any(c["name"] == CODING for c in categories):
        rows.insert(0, [button(CODING, "coding", token)])
    nav = []
    if value:
        nav.append(button("Previous", "pick", token, max(0, value - 8)))
    if value + 8 < len(categories):
        nav.append(button("Next", "pick", token, value + 8))
    if nav:
        rows.append(nav)
    rows.append([button("Create folder", "new", token)])
    rows.append([button("Original suggestion", "accept", token), button("Skip", "skip", token)])
    return f"Choose a folder. Original suggestion: {review['category_name']}", rows


def active_review(db, job):
    user = db.get(User, job.uid)
    if not user or user.bot_signed_out or db.get(LoginCredential, job.uid) is None:
        raise service.ServiceError(403, "Sign in to review videos.")
    return video_review.get_video_review(db, job.uid, job.review["token"])


async def analyze(job, attachment):
    if attachment is None:
        return await asyncio.to_thread(video_reader.read_video, job.url)
    if not attachment.file_size or attachment.file_size > 20 * 1024 * 1024:
        raise video_reader.VideoUnavailable("The attached video exceeds the bot download limit.")
    with TemporaryDirectory(prefix="bookmark-video-") as directory:
        path = Path(directory) / "upload.mp4"
        file = await attachment.get_file()
        await file.download_to_drive(custom_path=path)
        return await asyncio.to_thread(video_reader.read_video_file, path)


async def send_review(job, message, attachment, session_factory):
    page = None
    normalized, _ = service.normalize_url(job.url)
    if has_placeholder_title(normalized, job.title):
        page = await asyncio.to_thread(fetch_metadata, normalized)
        title = bookmark_title(normalized, page, job.caption)
        if not has_placeholder_title(normalized, title):
            with session_factory() as db:
                service.refresh_placeholder_title(
                    db, job.uid, job.bookmark_id, normalized, job.title, title
                )
    if not job.review:
        return
    with session_factory() as db:
        review = active_review(db, job)
    reason = ""
    if review["state"] == "draft" or attachment:
        if page is None:
            page = await asyncio.to_thread(fetch_metadata, job.url)
        page_evidence = " ".join(
            (page.title, page.description, page.headings, re.sub(r"https?://\S+", "", job.caption))
        )
        try:
            summary = await analyze(job, attachment)
            basis = "Video content"
            evidence = f"{summary} {page_evidence}".strip()
        except (video_reader.VideoUnavailable, TelegramError) as exc:
            reason = (
                str(exc)
                if isinstance(exc, video_reader.VideoUnavailable)
                else "Telegram could not download the attachment."
            )
            evidence = page_evidence
            summary = None
            basis = "Page text or message caption" if evidence.strip() else "No readable topic evidence"
        if evidence.strip() and video_translation.enabled():
            translated = await asyncio.to_thread(
                video_translation.english, summary=summary, metadata=page_evidence
            )
            if translated:
                summary = translated.get("summary", summary)
                evidence = " ".join(translated.values())
                basis += " (English analysis)"
            else:
                basis += " (translation unavailable, using original text)"
        translated = await asyncio.to_thread(translate_to_english, evidence)
        analysis_text = f"{evidence} {translated}".strip() if translated else evidence
        with session_factory() as db:
            active_review(db, job)
            review = video_review.publish_video_review(
                db, job.uid, review["token"], summary=summary, category_name=topic(analysis_text), basis=basis
            )
            auto_tags = suggest_tags(analysis_text)
            if auto_tags:
                current = service.get_bookmark(db, job.uid, job.bookmark_id)
                existing_names = [t["name"] for t in current["tags"]]
                existing_keys = {name.casefold() for name in existing_names}
                merged = existing_names + [t for t in auto_tags if t.casefold() not in existing_keys]
                service.update_bookmark(db, job.uid, job.bookmark_id, tags=merged[:32], automatic_tags=True)
    else:
        auto_tags = []
        analysis_text = ""

    # Ranking can involve translation. Keep that work off the Telegram event loop.
    def build_proposal():
        with session_factory() as db:
            return proposal(db, job.uid, review, evidence=analysis_text)

    text, rows = await asyncio.to_thread(build_proposal)
    if auto_tags:
        text += "\nAuto tags: " + ", ".join(f"#{tag}" for tag in auto_tags)
    if reason:
        text += "\n" + reason[:250]
    await message.reply_text(
        f"{job.url[:900]}\n{text}",
        reply_markup=InlineKeyboardMarkup(rows),
        disable_web_page_preview=True,
    )


async def schedule(jobs, message, context, session_factory):
    running = context.bot_data.setdefault("video_jobs", set())
    gate = context.bot_data.setdefault("video_worker", asyncio.Semaphore(1))
    attachment = getattr(message, "video", None)
    document = getattr(message, "document", None)
    if not attachment and document and (document.mime_type or "").startswith("video/"):
        attachment = document
    if len(jobs) != 1:
        attachment = None

    async def run(job):
        try:
            async with gate:
                await send_review(job, message, attachment, session_factory)
        except service.ServiceError:
            pass  # The user may have edited, deleted or already reviewed the bookmark.
        finally:
            running.discard(job.bookmark_id)

    skipped = False
    for job in jobs:
        if job.bookmark_id in running:
            continue
        if len(running) >= 20:
            skipped = True
            continue
        running.add(job.bookmark_id)
        context.application.create_task(run(job))
    if skipped:
        await message.reply_text(
            "Your links are saved. The video queue is full. Resend the links later to review their topics."
        )
