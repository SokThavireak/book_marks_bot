"""F3 — Share selected links: multi-page bookmark selection, preview with split, and ownership recheck."""

import hashlib
import json

from sqlalchemy import delete, select
from telegram import InlineKeyboardButton as Button

from . import bot_library, service
from .models import Bookmark, ShareDraft

PAGE_SIZE = 8
MAX_MESSAGE_CHARS = 3800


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
    rows.append(
        [
            Button(notes_label, callback_data="share:pnotes"),
            Button("Back to selection", callback_data="share:page:0"),
        ]
    )
    rows.append([Button("Cancel", callback_data="share:cancel")])
    return text, rows


def confirm_share(
    db, uid: int, expected_token: str | None = None, *, max_chars: int = MAX_MESSAGE_CHARS
) -> tuple[str, list, list[str]]:
    """Recheck preview binding, ownership & availability before sending."""
    draft = db.get(ShareDraft, uid)
    if draft is None or not draft.preview_hash:
        return "This preview has expired or was cancelled. Open bookmarks to start sharing.", [], []
    if expected_token is not None and not draft.preview_hash.startswith(expected_token):
        text, rows = preview_view(
            db,
            uid,
            page=0,
            notice="⚠️ That confirmation button belongs to an older preview. Review the current preview and confirm again.",
            max_chars=max_chars,
        )
        return text, rows, []
    selected = _load_ids(draft.bookmark_ids)
    items = _fetch_selected_items(db, uid, selected)
    if not items:
        clear_draft(db, uid)
        return "All selected bookmarks are no longer available.", [], []

    current_hash = _snapshot_hash(items, include_notes=draft.include_notes)
    if draft.preview_hash != current_hash or len(items) != len(selected):
        text, rows = preview_view(
            db,
            uid,
            page=0,
            notice="⚠️ Some selected bookmarks changed or disappeared. Review the revised preview and confirm again.",
            max_chars=max_chars,
        )
        return text, rows, []

    messages = build_share_messages(items, include_notes=draft.include_notes, max_chars=max_chars)
    clear_draft(db, uid)
    return (
        f"✅ Ready to forward ({len(items)} link(s) in {len(messages)} message(s)).",
        [],
        messages,
    )
