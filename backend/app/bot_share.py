"""F3 — Share selected links: multi-page bookmark selection, preview with split, ownership recheck, and expiring share links."""

import hashlib
import json
import re
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from sqlalchemy import delete, select
from telegram import CopyTextButton
from telegram import InlineKeyboardButton as Button

from . import bot_library, bot_links, service
from .models import Bookmark, ShareDraft, ShareLink

PAGE_SIZE = 8
SHARED_PAGE_SIZE = 5
SHARED_PAGE_MAX_CHARS = 3400
COPY_TEXT_LIMIT = 256
MAX_MESSAGE_CHARS = 3800
SHARE_LINK_TTL_DAYS = 14
_SHARE_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{16,80}$")
_BARE_SHARE_URL_RE = re.compile(r"^(?:https?://)?[^\s/#?]+/share#([A-Za-z0-9_-]{16,80})$", re.IGNORECASE)


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def hash_share_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _allowed_share_origins() -> set[tuple[str, str]]:
    try:
        target = bot_links.dashboard_target()
    except ValueError:
        return {("http", "localhost:8000"), ("http", "127.0.0.1:8000")}
    scheme = target.scheme.lower()
    netloc = target.netloc.lower()
    origins = {(scheme, netloc)}
    if target.hostname == "localhost":
        alt = f"127.0.0.1:{target.port}" if target.port else "127.0.0.1"
        origins.add((scheme, alt))
    elif target.hostname == "127.0.0.1":
        alt = f"localhost:{target.port}" if target.port else "localhost"
        origins.add((scheme, alt))
    return origins


def _matches_dashboard_origin(parts) -> bool:
    return (parts.scheme.lower(), parts.netloc.lower()) in _allowed_share_origins()


def extract_share_token(url: str) -> str | None:
    try:
        parts = urlsplit((url or "").strip())
    except ValueError:
        return None
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        return None
    if not _matches_dashboard_origin(parts):
        return None
    if parts.path.rstrip("/") != "/share":
        return None
    token = parts.fragment.strip()
    if _SHARE_TOKEN_RE.fullmatch(token):
        return token
    return None


def is_share_wrapper_url(url: str) -> bool:
    if extract_share_token(url) is not None:
        return True
    try:
        parts = urlsplit((url or "").strip())
    except ValueError:
        return False
    return (
        parts.scheme in {"http", "https"}
        and bool(parts.netloc)
        and _matches_dashboard_origin(parts)
        and parts.path.rstrip("/") == "/share"
        and bool(parts.fragment)
    )


def extract_share_token_from_text(text: str) -> tuple[bool, str | None]:
    """Return (is_standalone_share_url, raw_token_or_None) preserving #fragment for our dashboard origin only."""
    cleaned = (text or "").strip().rstrip(".,;:!?'")
    if not cleaned or any(ch.isspace() for ch in cleaned):
        return False, None
    token = extract_share_token(cleaned)
    if token is not None:
        return True, token
    if is_share_wrapper_url(cleaned):
        return True, None
    match = _BARE_SHARE_URL_RE.fullmatch(cleaned)
    if match and "://" not in cleaned:
        try:
            target = bot_links.dashboard_target()
            candidate = f"{target.scheme}://{cleaned}"
        except ValueError:
            candidate = f"http://{cleaned}"
        tok = extract_share_token(candidate)
        if tok is not None:
            return True, tok
    return False, None


def share_base_origin() -> str:
    try:
        target = bot_links.dashboard_target()
    except ValueError:
        return "http://localhost:8000"
    return f"{target.scheme}://{target.netloc}"


def _load_ids(raw: str | None) -> list[int]:
    try:
        data = json.loads(raw or "[]")
        return [int(x) for x in data if isinstance(x, int) and x > 0]
    except (ValueError, TypeError):
        return []


def _get_or_create_draft(db, uid: int, scope: str | None = None, *, reset: bool = False) -> ShareDraft:
    draft = db.get(ShareDraft, uid)
    if draft is None:
        draft = ShareDraft(
            user_id=uid,
            source_scope=scope or "all",
            bookmark_ids="[]",
            include_notes=False,
            preview_hash=None,
        )
        db.add(draft)
        db.flush()
    elif reset:
        draft.source_scope = scope or "all"
        draft.bookmark_ids = "[]"
        draft.include_notes = False
        draft.preview_hash = None
    elif scope is not None:
        draft.source_scope = scope
    return draft


def clear_draft(db, uid: int):
    db.execute(delete(ShareDraft).where(ShareDraft.user_id == uid))
    db.commit()


def _scope_filters(db, uid: int, scope: str) -> tuple[str, dict]:
    if scope == "uncategorized":
        return "Uncategorized", {"uncategorized": True}
    if scope.startswith("folder:"):
        key = scope.removeprefix("folder:")
        folder = bot_library._folder_index(db, uid).get(key)
        if folder is not None:
            source_root = bool(folder.source and len(folder.path) == 1)
            label = " / ".join(folder.path) or "Folder"
            return label, {
                "category_id": folder.category_id,
                "source": folder.source,
                "source_root": source_root,
            }
    return "All bookmarks", {}


def _fetch_selected_items(db, uid: int, ids: list[int]) -> list[dict]:
    if not ids:
        return []
    rows = db.scalars(
        select(Bookmark).where(Bookmark.user_id == uid, Bookmark.id.in_(ids))
    ).all()
    by_id = {row.id: service._bookmark_dict(row) for row in rows}
    return [by_id[bid] for bid in ids if bid in by_id]


def _format_entry(index: int, item: dict, *, include_notes: bool) -> str:
    title = " ".join((item["title"] or item["url"]).split())[:200]
    block = f"{index}. {title}\n{item['url']}"
    if include_notes and item.get("description"):
        note = " ".join(item["description"].split())[:300]
        if note:
            block += f"\nNote: {note}"
    return block


def build_share_messages(items: list[dict], *, include_notes: bool, max_chars: int = MAX_MESSAGE_CHARS) -> list[str]:
    """Build one or more Telegram-safe messages, never splitting a bookmark's title from its URL."""
    messages: list[str] = []
    current_blocks: list[str] = []
    current_len = 0
    for idx, item in enumerate(items, 1):
        entry = _format_entry(idx, item, include_notes=include_notes)
        sep = 2 if current_blocks else 0
        if current_blocks and current_len + sep + len(entry) > max_chars:
            messages.append("\n\n".join(current_blocks))
            current_blocks = [entry]
            current_len = len(entry)
        else:
            current_blocks.append(entry)
            current_len += sep + len(entry)
    if current_blocks:
        messages.append("\n\n".join(current_blocks))
    return messages


def _snapshot_hash(items: list[dict], *, include_notes: bool) -> str:
    payload = [
        (
            item["id"],
            item["title"],
            item["url"],
            item.get("description") if include_notes else None,
        )
        for item in items
    ]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()


def selection_view(db, uid: int, *, scope: str | None = None, page: int = 0, reset: bool = False):
    draft = _get_or_create_draft(db, uid, scope=scope, reset=reset)
    selected = _load_ids(draft.bookmark_ids)
    # Prune deleted/unowned bookmarks from the draft count.
    if selected:
        valid_ids = {item["id"] for item in _fetch_selected_items(db, uid, selected)}
        selected = [bid for bid in selected if bid in valid_ids]
        draft.bookmark_ids = json.dumps(selected)
    db.commit()

    label, filters = _scope_filters(db, uid, draft.source_scope)
    items, total = service.list_bookmarks(
        db, uid, offset=page * PAGE_SIZE, limit=PAGE_SIZE, **filters
    )
    if not items and page:
        page = max(0, (total - 1) // PAGE_SIZE)
        items, total = service.list_bookmarks(
            db, uid, offset=page * PAGE_SIZE, limit=PAGE_SIZE, **filters
        )

    selected_set = set(selected)
    rows = []
    for idx, item in enumerate(items, page * PAGE_SIZE + 1):
        mark = "✅" if item["id"] in selected_set else "⬜"
        short_title = " ".join(item["title"].split())[:42]
        rows.append([Button(f"{mark} {idx}. {short_title}", callback_data=f"share:toggle:{item['id']}:{page}")])

    nav = []
    if page > 0:
        nav.append(Button("Previous", callback_data=f"share:page:{page - 1}"))
    if (page + 1) * PAGE_SIZE < total:
        nav.append(Button("Next", callback_data=f"share:page:{page + 1}"))
    if nav:
        rows.append(nav)

    notes_label = "Notes: On" if draft.include_notes else "Notes: Off"
    controls = [Button(notes_label, callback_data=f"share:notes:{page}")]
    if selected:
        controls.insert(0, Button(f"Preview ({len(selected)})", callback_data="share:preview"))
    rows.append(controls)
    rows.append([Button("Cancel", callback_data="share:cancel")])

    header = f"📤 Share links · {label}\nSelected: {len(selected)} · {notes_label}"
    if not items:
        header += "\n\nNo bookmarks available in this view."
    else:
        header += "\nTap bookmarks below to select or deselect across pages."
    return header, rows


def toggle_selection(db, uid: int, bookmark_id: int, page: int):
    # Enforce ownership before selecting.
    service.get_bookmark(db, uid, bookmark_id)
    draft = _get_or_create_draft(db, uid)
    selected = _load_ids(draft.bookmark_ids)
    if bookmark_id in selected:
        selected.remove(bookmark_id)
    else:
        selected.append(bookmark_id)
    draft.bookmark_ids = json.dumps(selected)
    draft.preview_hash = None
    db.commit()
    return selection_view(db, uid, page=page)


def toggle_notes(db, uid: int, *, page: int | None = None, in_preview: bool = False, max_chars: int = MAX_MESSAGE_CHARS):
    draft = _get_or_create_draft(db, uid)
    draft.include_notes = not draft.include_notes
    draft.preview_hash = None
    db.commit()
    if in_preview:
        return preview_view(db, uid, max_chars=max_chars)
    return selection_view(db, uid, page=page or 0)


def preview_view(db, uid: int, *, page: int = 0, notice: str = "", max_chars: int = MAX_MESSAGE_CHARS):
    draft = _get_or_create_draft(db, uid)
    selected = _load_ids(draft.bookmark_ids)
    items = _fetch_selected_items(db, uid, selected)
    valid_ids = [item["id"] for item in items]
    removed = len(selected) - len(valid_ids)
    if removed:
        draft.bookmark_ids = json.dumps(valid_ids)
    if not items:
        draft.preview_hash = None
        db.commit()
        return (
            "No selected bookmarks are available to share.",
            [[Button("Back to selection", callback_data="share:page:0"), Button("Cancel", callback_data="share:cancel")]],
        )

    messages = build_share_messages(items, include_notes=draft.include_notes, max_chars=max_chars)
    total_pages = len(messages)
    page = max(0, min(page, total_pages - 1))
    digest = _snapshot_hash(items, include_notes=draft.include_notes)
    draft.preview_hash = digest
    db.commit()
    token = digest[:16]

    notes_label = "Notes: On" if draft.include_notes else "Notes: Off"
    lines = []
    if notice:
        lines.append(notice)
    elif removed:
        lines.append(f"⚠️ {removed} unavailable bookmark(s) were removed from your selection.")
    if total_pages == 1:
        lines.append(f"📤 Share preview ({len(items)} link(s) · 1 message · {notes_label})")
    else:
        lines.append(
            f"📤 Share preview · Message {page + 1} of {total_pages} "
            f"({len(items)} link(s) · {total_pages} messages will be sent · {notes_label})"
        )
    lines.append(messages[page])
    text = "\n\n".join(lines)

    rows = []
    if total_pages > 1:
        nav = []
        if page > 0:
            nav.append(Button("⬅️ Prev message", callback_data=f"share:prevpage:{page - 1}"))
        if page + 1 < total_pages:
            nav.append(Button("Next message ➡️", callback_data=f"share:prevpage:{page + 1}"))
        if nav:
            rows.append(nav)
    rows.append([Button("✅ Confirm & send", callback_data=f"share:confirm:{token}")])
    rows.append([Button("🔗 Create share link", callback_data=f"share:linkask:{token}")])
    rows.append(
        [
            Button(notes_label, callback_data="share:pnotes"),
            Button("Back to selection", callback_data="share:page:0"),
        ]
    )
    rows.append([Button("Cancel", callback_data="share:cancel")])
    return text, rows


def _revalidate_preview(
    db, uid: int, expected_token: str | None = None, *, max_chars: int = MAX_MESSAGE_CHARS
):
    """Return (draft, items, None) if valid, or (None, None, (text, rows)) on stale/changed preview."""
    draft = db.get(ShareDraft, uid)
    if draft is None or not draft.preview_hash:
        return None, None, ("This preview has expired or was cancelled. Open bookmarks to start sharing.", [])
    if expected_token is not None and not draft.preview_hash.startswith(expected_token):
        return (
            None,
            None,
            preview_view(
                db,
                uid,
                page=0,
                notice="⚠️ That confirmation button belongs to an older preview. Review the current preview and confirm again.",
                max_chars=max_chars,
            ),
        )
    selected = _load_ids(draft.bookmark_ids)
    items = _fetch_selected_items(db, uid, selected)
    if not items:
        clear_draft(db, uid)
        return None, None, ("All selected bookmarks are no longer available.", [])

    current_hash = _snapshot_hash(items, include_notes=draft.include_notes)
    if draft.preview_hash != current_hash or len(items) != len(selected):
        return (
            None,
            None,
            preview_view(
                db,
                uid,
                page=0,
                notice="⚠️ Some selected bookmarks changed or disappeared. Review the revised preview and confirm again.",
                max_chars=max_chars,
            ),
        )
    return draft, items, None


def confirm_share(
    db, uid: int, expected_token: str | None = None, *, max_chars: int = MAX_MESSAGE_CHARS
) -> tuple[str, list, list[str]]:
    """Recheck preview binding, ownership & availability before sending."""
    draft, items, fallback = _revalidate_preview(db, uid, expected_token=expected_token, max_chars=max_chars)
    if fallback is not None:
        return fallback[0], fallback[1], []

    messages = build_share_messages(items, include_notes=draft.include_notes, max_chars=max_chars)
    clear_draft(db, uid)
    return (
        f"✅ Ready to forward ({len(items)} link(s) in {len(messages)} message(s)).",
        [],
        messages,
    )


def share_link_warning(
    db, uid: int, expected_token: str | None = None, *, max_chars: int = MAX_MESSAGE_CHARS
):
    """Show explicit anyone-with-link warning before creating a share link."""
    draft, items, fallback = _revalidate_preview(db, uid, expected_token=expected_token, max_chars=max_chars)
    if fallback is not None:
        return fallback
    token = draft.preview_hash[:16]
    notes_label = "Notes: On" if draft.include_notes else "Notes: Off"
    text = (
        f"⚠️ Create share link?\n\n"
        f"Anyone with this link can view these {len(items)} selected bookmark(s) "
        f"until it expires ({SHARE_LINK_TTL_DAYS} days) or you revoke it.\n"
        f"{notes_label}. Your account details and any later private edits will not be shown."
    )
    rows = [
        [Button("🔗 Confirm create share link", callback_data=f"share:linkcreate:{token}")],
        [
            Button("Back to preview", callback_data="share:preview"),
            Button("Cancel", callback_data="share:cancel"),
        ],
    ]
    return text, rows


def create_share_link(
    db,
    uid: int,
    expected_token: str | None = None,
    *,
    origin: str | None = None,
    max_chars: int = MAX_MESSAGE_CHARS,
    now_utc: datetime | None = None,
):
    """Revalidate preview, freeze selected snapshot, create opaque expiring ShareLink, return URL privately."""
    draft, items, fallback = _revalidate_preview(db, uid, expected_token=expected_token, max_chars=max_chars)
    if fallback is not None:
        return fallback

    snapshot = []
    for item in items:
        entry = {
            "title": " ".join((item["title"] or item["url"]).split())[:200],
            "url": item["url"],
        }
        if draft.include_notes and item.get("description"):
            note = " ".join(item["description"].split())[:300]
            if note:
                entry["note"] = note
        snapshot.append(entry)

    raw_token = secrets.token_urlsafe(18)
    current = (now_utc or utcnow()).replace(tzinfo=None)
    expires_at = current + timedelta(days=SHARE_LINK_TTL_DAYS)
    link = ShareLink(
        user_id=uid,
        token_hash=hash_share_token(raw_token),
        items_json=json.dumps(snapshot, ensure_ascii=False),
        include_notes=bool(draft.include_notes),
        expires_at=expires_at,
        revoked_at=None,
    )
    db.add(link)
    db.flush()
    share_id = link.id
    clear_draft(db, uid)

    base = (origin or share_base_origin()).rstrip("/")
    share_url = f"{base}/share#{raw_token}"
    expiry_label = expires_at.strftime("%b %d, %Y")
    text = (
        f"🔗 Share link created ({len(snapshot)} link(s))\n\n"
        f"{share_url}\n\n"
        f"Anyone with this link can view these selected bookmarks until {expiry_label} UTC, "
        f"or until you revoke it below."
    )
    rows = []
    if len(share_url) <= COPY_TEXT_LIMIT:
        rows.append([Button("📋 Copy share link", copy_text=CopyTextButton(text=share_url))])
    rows.append([Button("🗑 Revoke share link", callback_data=f"share:revoke:{share_id}")])
    rows.append([Button("My Bookmarks", callback_data="bookmarks")])
    return text, rows


def revoke_share_link(db, uid: int, share_id: int, *, now_utc: datetime | None = None):
    link = db.scalar(select(ShareLink).where(ShareLink.id == share_id, ShareLink.user_id == uid))
    if link is None:
        return "That share link is unavailable.", [[Button("My Bookmarks", callback_data="bookmarks")]]
    if link.revoked_at is None:
        link.revoked_at = (now_utc or utcnow()).replace(tzinfo=None)
        db.commit()
    return (
        "✅ Share link revoked. Anyone opening it will no longer see these bookmarks.",
        [[Button("My Bookmarks", callback_data="bookmarks")]],
    )


def lookup_share_by_token(db, raw_token: str, *, now_utc: datetime | None = None) -> dict | None:
    """Public lookup by opaque token; returns frozen items & expiry only (no owner info)."""
    token = (raw_token or "").strip()
    if not _SHARE_TOKEN_RE.fullmatch(token):
        return None
    link = db.scalar(select(ShareLink).where(ShareLink.token_hash == hash_share_token(token)))
    if link is None or link.revoked_at is not None:
        return None
    current = (now_utc or utcnow()).replace(tzinfo=None)
    if link.expires_at <= current:
        return None
    try:
        items = json.loads(link.items_json or "[]")
    except ValueError:
        return None
    safe_items = [
        {
            "title": str(entry.get("title") or entry.get("url") or "")[:200],
            "url": str(entry.get("url") or ""),
            **({"note": str(entry["note"])[:300]} if entry.get("note") else {}),
        }
        for entry in items
        if isinstance(entry, dict) and entry.get("url")
    ]
    return {
        "items": safe_items,
        "expires_at": link.expires_at.replace(tzinfo=UTC).isoformat(),
    }


def _paginate_shared_items(
    items: list[dict], *, max_items: int = SHARED_PAGE_SIZE, max_chars: int = SHARED_PAGE_MAX_CHARS
) -> list[list[tuple[int, dict, str]]]:
    """Split shared items into pages without ever truncating a URL."""
    pages: list[list[tuple[int, dict, str]]] = []
    current_page: list[tuple[int, dict, str]] = []
    current_len = 0
    for idx, entry in enumerate(items):
        num = idx + 1
        title = str(entry.get("title") or entry["url"])[:200]
        block = f"{num}. {title}\n{entry['url']}"
        if entry.get("note"):
            block += f"\nNote: {entry['note']}"
        sep = 2 if current_page else 0
        if current_page and (len(current_page) >= max_items or current_len + sep + len(block) > max_chars):
            pages.append(current_page)
            current_page = [(idx, entry, block)]
            current_len = len(block)
        else:
            current_page.append((idx, entry, block))
            current_len += sep + len(block)
    if current_page:
        pages.append(current_page)
    return pages


def open_shared_token(db, uid: int, raw_token: str | None, *, now_utc: datetime | None = None):
    return shared_bundle_view(db, uid, raw_token or "", page=0, now_utc=now_utc)


def shared_bundle_view(
    db, uid: int, raw_token: str, *, page: int = 0, notice: str = "", now_utc: datetime | None = None
):
    token = (raw_token or "").strip()
    found = lookup_share_by_token(db, token, now_utc=now_utc)
    if found is None or not found["items"]:
        return (
            "This shared link is unavailable or has expired.",
            [[Button("My Bookmarks", callback_data="bookmarks")]],
        )
    items = found["items"]
    total = len(items)
    pages = _paginate_shared_items(items)
    total_pages = len(pages)
    page = max(0, min(page, total_pages - 1))
    page_entries = pages[page]

    lines = []
    if notice:
        lines.append(notice)
    lines.append(f"🔗 Shared bookmarks ({total} link(s) · Page {page + 1}/{total_pages})")
    rows = []
    for idx, entry, block in page_entries:
        num = idx + 1
        lines.append(block)
        copy_btn = (
            Button(f"📋 Copy #{num}", copy_text=CopyTextButton(text=entry["url"]))
            if len(entry["url"]) <= COPY_TEXT_LIMIT
            else Button(f"📋 Copy #{num}", callback_data=f"shcopy:{token}:{idx}:{page}")
        )
        rows.append(
            [
                copy_btn,
                Button(f"➕ Save #{num}", callback_data=f"shsave:{token}:{idx}:{page}"),
            ]
        )

    rows.append([Button(f"📥 Save all ({total})", callback_data=f"shsaveall:{token}:{page}")])
    nav = []
    if page > 0:
        nav.append(Button("Previous", callback_data=f"shview:{token}:{page - 1}"))
    if page + 1 < total_pages:
        nav.append(Button("Next", callback_data=f"shview:{token}:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([Button("Back", callback_data="bookmarks")])
    return "\n\n".join(lines), rows


def shared_item_copy(
    db, uid: int, raw_token: str, *, index: int, page: int = 0, now_utc: datetime | None = None
):
    token = (raw_token or "").strip()
    found = lookup_share_by_token(db, token, now_utc=now_utc)
    items = found["items"] if found else []
    if not (0 <= index < len(items)):
        return (
            "This shared link is unavailable or has expired.",
            [[Button("My Bookmarks", callback_data="bookmarks")]],
        )
    entry = items[index]
    text = f"📋 Copy link #{index + 1}\n\n{entry['title'][:150]}\n{entry['url']}"
    rows = [
        [Button(f"➕ Save #{index + 1}", callback_data=f"shsave:{token}:{index}:{page}")],
        [Button("Back to shared links", callback_data=f"shview:{token}:{page}")],
    ]
    return text, rows


def shared_item_save(
    db, uid: int, raw_token: str, *, index: int, page: int = 0, now_utc: datetime | None = None
):
    token = (raw_token or "").strip()
    found = lookup_share_by_token(db, token, now_utc=now_utc)
    items = found["items"] if found else []
    if not (0 <= index < len(items)):
        return (
            "This shared link is unavailable or has expired.",
            [[Button("My Bookmarks", callback_data="bookmarks")]],
        )
    entry = items[index]
    try:
        _, created = service.create_bookmark(
            db,
            uid,
            entry["url"],
            title=entry.get("title") or None,
            description=entry.get("note") or None,
        )
    except service.ServiceError:
        notice = f"⚠️ Could not save #{index + 1}."
    else:
        notice = (
            f"✅ Saved #{index + 1} to your bookmarks."
            if created
            else f"ℹ️ #{index + 1} is already in your bookmarks (kept unchanged)."
        )
    return shared_bundle_view(db, uid, token, page=page, notice=notice, now_utc=now_utc)


def shared_bundle_save_all(
    db, uid: int, raw_token: str, *, page: int = 0, now_utc: datetime | None = None
):
    token = (raw_token or "").strip()
    found = lookup_share_by_token(db, token, now_utc=now_utc)
    items = found["items"] if found else []
    if not items:
        return (
            "This shared link is unavailable or has expired.",
            [[Button("My Bookmarks", callback_data="bookmarks")]],
        )
    saved_count = 0
    existing_count = 0
    failed_count = 0
    for entry in items:
        try:
            _, created = service.create_bookmark(
                db,
                uid,
                entry["url"],
                title=entry.get("title") or None,
                description=entry.get("note") or None,
            )
        except service.ServiceError:
            db.rollback()
            failed_count += 1
        else:
            if created:
                saved_count += 1
            else:
                existing_count += 1
    notice = f"✅ {saved_count} saved · {existing_count} already in your bookmarks."
    if failed_count:
        notice += f" ({failed_count} skipped.)"
    return shared_bundle_view(db, uid, token, page=page, notice=notice, now_utc=now_utc)


def preview_dashboard_share(db, uid: int, bookmark_ids: list[int], *, include_notes: bool = False) -> dict:
    """Stateless dashboard preview: never touches Telegram ShareDraft."""
    unique_ids = list(dict.fromkeys(bid for bid in bookmark_ids if isinstance(bid, int) and bid > 0))
    items = _fetch_selected_items(db, uid, unique_ids)
    digest = _snapshot_hash(items, include_notes=include_notes) if items else ""
    preview_items = []
    for item in items:
        entry = {
            "id": item["id"],
            "title": " ".join((item["title"] or item["url"]).split())[:200],
            "url": item["url"],
        }
        if include_notes and item.get("description"):
            note = " ".join(item["description"].split())[:300]
            if note:
                entry["note"] = note
        preview_items.append(entry)
    return {
        "items": preview_items,
        "removed_count": len(unique_ids) - len(items),
        "include_notes": include_notes,
        "preview_hash": digest,
    }


def create_dashboard_share(
    db,
    uid: int,
    bookmark_ids: list[int],
    *,
    include_notes: bool = False,
    preview_hash: str,
    now_utc: datetime | None = None,
) -> dict | None:
    """Revalidate preview_hash & ownership, create ShareLink (no ShareDraft touch). Returns None on stale."""
    unique_ids = list(dict.fromkeys(bid for bid in bookmark_ids if isinstance(bid, int) and bid > 0))
    items = _fetch_selected_items(db, uid, unique_ids)
    if not items or len(items) != len(unique_ids):
        return None
    current_hash = _snapshot_hash(items, include_notes=include_notes)
    if current_hash != preview_hash:
        return None

    snapshot = []
    for item in items:
        entry = {
            "title": " ".join((item["title"] or item["url"]).split())[:200],
            "url": item["url"],
        }
        if include_notes and item.get("description"):
            note = " ".join(item["description"].split())[:300]
            if note:
                entry["note"] = note
        snapshot.append(entry)

    raw_token = secrets.token_urlsafe(18)
    current = (now_utc or utcnow()).replace(tzinfo=None)
    expires_at = current + timedelta(days=SHARE_LINK_TTL_DAYS)
    link = ShareLink(
        user_id=uid,
        token_hash=hash_share_token(raw_token),
        items_json=json.dumps(snapshot, ensure_ascii=False),
        include_notes=bool(include_notes),
        expires_at=expires_at,
        revoked_at=None,
    )
    db.add(link)
    db.commit()
    return {
        "id": link.id,
        "share_path": f"/share#{raw_token}",
        "expires_at": expires_at.replace(tzinfo=UTC).isoformat(),
        "item_count": len(snapshot),
        "include_notes": bool(include_notes),
    }


def list_user_share_links(db, uid: int, *, now_utc: datetime | None = None, limit: int = 50) -> list[dict]:
    """List all active share links plus recent expired/revoked links (never leaking raw tokens)."""
    current = (now_utc or utcnow()).replace(tzinfo=None)
    active_rows = db.scalars(
        select(ShareLink)
        .where(
            ShareLink.user_id == uid,
            ShareLink.revoked_at.is_(None),
            ShareLink.expires_at > current,
        )
        .order_by(ShareLink.created_at.desc(), ShareLink.id.desc())
    ).all()
    active_ids = {r.id for r in active_rows}
    inactive_rows = db.scalars(
        select(ShareLink)
        .where(
            ShareLink.user_id == uid,
            (ShareLink.revoked_at.is_not(None)) | (ShareLink.expires_at <= current),
        )
        .order_by(ShareLink.created_at.desc(), ShareLink.id.desc())
        .limit(limit)
    ).all()
    rows = list(active_rows) + [r for r in inactive_rows if r.id not in active_ids]
    result = []
    for row in rows:
        try:
            items = json.loads(row.items_json or "[]")
        except ValueError:
            items = []
        if row.revoked_at is not None:
            status = "revoked"
        elif row.expires_at <= current:
            status = "expired"
        else:
            status = "active"
        result.append(
            {
                "id": row.id,
                "item_count": len(items),
                "items": items,
                "include_notes": bool(row.include_notes),
                "created_at": row.created_at.replace(tzinfo=UTC).isoformat(),
                "expires_at": row.expires_at.replace(tzinfo=UTC).isoformat(),
                "revoked_at": row.revoked_at.replace(tzinfo=UTC).isoformat() if row.revoked_at else None,
                "status": status,
            }
        )
    return result


def revoke_user_share_link(db, uid: int, share_id: int, *, now_utc: datetime | None = None) -> bool:
    link = db.scalar(select(ShareLink).where(ShareLink.id == share_id, ShareLink.user_id == uid))
    if link is None:
        return False
    if link.revoked_at is None:
        link.revoked_at = (now_utc or utcnow()).replace(tzinfo=None)
        db.commit()
    return True


def import_shared_bookmarks(
    db, uid: int, raw_token: str, *, index: int | None = None, now_utc: datetime | None = None
) -> dict | None:
    """Duplicate-safe save of one or all items from an active share link into uid's bookmarks."""
    found = lookup_share_by_token(db, raw_token, now_utc=now_utc)
    if found is None or not found["items"]:
        return None
    items = found["items"]
    if index is not None:
        if not (0 <= index < len(items)):
            return None
        targets = [items[index]]
    else:
        targets = items
    saved = 0
    existing = 0
    failed = 0
    for entry in targets:
        try:
            _, created = service.create_bookmark(
                db,
                uid,
                entry["url"],
                title=entry.get("title") or None,
                description=entry.get("note") or None,
            )
        except service.ServiceError:
            db.rollback()
            failed += 1
        else:
            if created:
                saved += 1
            else:
                existing += 1
    return {"saved": saved, "existing": existing, "failed": failed}
