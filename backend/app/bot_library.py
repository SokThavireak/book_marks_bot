"""Browse the dashboard's private bookmark library in Telegram."""

from dataclasses import dataclass, field
from hashlib import blake2s
from html import escape

from telegram import InlineKeyboardButton as Button

from . import service
from .bookmark_titles import bookmark_title
from .bot_links import dashboard_button

FOLDER_PAGE_SIZE = 12
BOOKMARK_PAGE_SIZE = 8
FOLDER_PROMPT = "Reply with the name of the new folder."
FOLDER_NAME_ERROR = "Enter a folder path of up to 80 characters, such as IT / Coding."
SUBFOLDER_PROMPT = f"{FOLDER_PROMPT}\n\nParent folder\n"
TOPICS_KEY = "topics"


def _folder_key(path, source=None):
    if not path:
        return TOPICS_KEY
    name = " / ".join(path).casefold()
    identity = f"{source}\0{name}" if source else name
    return blake2s(identity.encode(), digest_size=9).hexdigest()


def _folder_action(key="root", folders=0, bookmarks=0):
    return f"library:folder:{key}:{folders}:{bookmarks}"


@dataclass
class Folder:
    path: tuple[str, ...]
    parent_key: str | None = None
    source: str | None = None
    category_id: int | None = None
    children: dict[str, "Folder"] = field(default_factory=dict)


def _folder_index(db, uid, *, topics_only=False):
    index = {"root": Folder(()), TOPICS_KEY: Folder((), parent_key="root")}
    categories = {category["id"]: category for category in service.list_categories(db, uid)}

    def add_category(root_key, category):
        root = index[root_key]
        parts = root.path + tuple(category["name"].split(" / "))
        parent_key = root_key
        parent = root
        for depth in range(len(root.path) + 1, len(parts) + 1):
            path = parts[:depth]
            key = _folder_key(path, root.source)
            if key not in index:
                index[key] = Folder(path, parent_key=parent_key, source=root.source)
                parent.children[key] = index[key]
            parent = index[key]
            parent_key = key
        parent.category_id = category["id"]

    for category in categories.values():
        add_category(TOPICS_KEY, category)
    if topics_only:
        return index
    for source in service.list_sources(db, uid):
        path = (source["name"],)
        key = _folder_key(path, source["key"])
        folder = Folder(path, parent_key="root", source=source["key"])
        index[key] = folder
        index["root"].children[key] = folder
        for category_id in source["category_ids"]:
            if category := categories.get(category_id):
                add_category(key, category)
    return index


def _pagination(page, total, size, action, *, previous="Previous", following="Next"):
    row = []
    if page:
        row.append(Button(previous, callback_data=action(page - 1)))
    if (page + 1) * size < total:
        row.append(Button(following, callback_data=action(page + 1)))
    return [row] if row else []


def parent_name(db, uid, key):
    folder = _folder_index(db, uid, topics_only=True).get(key)
    return " / ".join(folder.path) if folder else None


def folder_picker(db, uid, item_id, page=0, key=TOPICS_KEY, *, title=None):
    """Browse one level. Only explicit confirmation files a bookmark or asks for a name."""
    creating = title is None
    mode = "subpick" if creating else "pick"
    index = _folder_index(db, uid, topics_only=True)
    folder = index.get(key)
    if not folder:
        return "This folder is unavailable.", [[Button("Back", callback_data=f"{mode}:{item_id}:0")]]

    def navigate(target, number=0):
        return f"{mode}:{item_id}:{number}:{target}"

    def children_of(node):
        return sorted(node.children, key=lambda k: index[k].path[-1].casefold())

    size = 8
    children = children_of(folder)
    page = min(page, max(0, (len(children) - 1) // size))
    start = page * size
    rows = [
        [Button(f"📁 {index[child].path[-1]}", callback_data=navigate(child))]
        for child in children[start : start + size]
    ]
    rows.extend(_pagination(page, len(children), size, lambda p: navigate(key, p), following="More folders"))
    path = " / ".join(folder.path)
    text = "Choose a parent folder" if creating else f"Choose a folder for {title[:120]}"
    text += f"\n\n📁 {path or 'All topics'}"
    if path:
        parent = index[folder.parent_key]
        back = navigate(folder.parent_key, children_of(parent).index(key) // size)
        if not creating and folder.category_id:
            rows.append([Button("Confirm save here", callback_data=f"set:{item_id}:{folder.category_id}")])
        if len(path) <= 76:
            rows.append([Button("Confirm new subfolder here", callback_data=f"subnew:{item_id}:{key}")])
        else:
            text += "\nThis path is too long for another subfolder."
        if children:
            text += "\nOpen a folder below to go deeper."
    else:
        back = f"card:{item_id}" if item_id else _folder_action()
        if not creating:
            rows.append([Button("Create folder", callback_data=f"picknew:{item_id}"),
                         Button("Create subfolder", callback_data=f"subpick:{item_id}:0")])
    rows.append([Button("Back", callback_data=back)])
    if not path and not creating:
        rows.append([Button("Uncategorized", callback_data=f"set:{item_id}:0")])
    return text, rows


def parent_key(name):
    return _folder_key(name.split(" / "))


def _bookmark_page(db, uid, page, **filters):
    items, total = service.list_bookmarks(
        db, uid, offset=page * BOOKMARK_PAGE_SIZE, limit=BOOKMARK_PAGE_SIZE, **filters
    )
    if not items and page:
        page = max(0, (total - 1) // BOOKMARK_PAGE_SIZE)
        items, total = service.list_bookmarks(
            db, uid, offset=page * BOOKMARK_PAGE_SIZE, limit=BOOKMARK_PAGE_SIZE, **filters
        )
    entries = []
    for number, item in enumerate(items, page * BOOKMARK_PAGE_SIZE + 1):
        url, title = item["url"], item["title"]
        domain = item["domain"].casefold()
        if title.casefold() in {domain, domain.removeprefix("www.")}:
            title = bookmark_title(url)
        title = "\n".join(title.splitlines()[:3])
        if len(title) > 130:
            title = title[:129].rstrip() + "…"
        entries.append(f'{number}. <a href="{escape(url, quote=True)}">{escape(title)}</a>')
    return "\n\n".join(entries), total, page


def bookmarks(db, uid, page=0, *, uncategorized=False):
    entries, total, page = _bookmark_page(db, uid, page, uncategorized=uncategorized)
    title = "Uncategorized" if uncategorized else "All bookmarks"
    action = "uncategorized" if uncategorized else "all"
    rows = _pagination(page, total, BOOKMARK_PAGE_SIZE, lambda p: f"library:{action}:{p}")
    if total:
        rows.append([Button("📤 Share links", callback_data=f"share:open:{action}:{page}")])
    rows.append(
        [
            Button("Back to categories", callback_data=_folder_action()),
            dashboard_button(),
        ]
    )
    empty = (
        "No uncategorized bookmarks." if uncategorized else "Send a link to save your first bookmark."
    )
    return f"{title} ({total})\n\n" + (entries or empty), rows


def folder_view(db, uid, key="root", folder_page=0, bookmark_page=0):
    folder = _folder_index(db, uid).get(key)
    if folder is None:
        return "This folder is unavailable.", [[Button("Categories", callback_data=_folder_action())]]
    children = sorted(folder.children.items(), key=lambda pair: pair[1].path[-1].casefold())
    folder_page = min(folder_page, max(0, (len(children) - 1) // FOLDER_PAGE_SIZE))
    start = folder_page * FOLDER_PAGE_SIZE
    rows = [
        [Button(f"📁 {child.path[-1]}", callback_data=_folder_action(child_key))]
        for child_key, child in children[start : start + FOLDER_PAGE_SIZE]
    ]
    text = (
        escape(" / ".join(folder.path))
        if folder.path
        else ("Browse by source" if key == "root" else "All topics")
    )
    links, total = "", 0
    source_root = bool(folder.source and len(folder.path) == 1)
    if folder.category_id is not None or source_root:
        links, total, bookmark_page = _bookmark_page(
            db,
            uid,
            bookmark_page,
            category_id=folder.category_id,
            source=folder.source,
            source_root=source_root,
        )
    else:
        bookmark_page = 0
    rows.extend(
        _pagination(
            folder_page,
            len(children),
            FOLDER_PAGE_SIZE,
            lambda p: _folder_action(key, p, bookmark_page),
            previous="Previous folders",
            following="More folders",
        )
    )
    if links:
        text += f"\n\nSaved links ({total})\n\n{links}"
        rows.extend(
            _pagination(
                bookmark_page,
                total,
                BOOKMARK_PAGE_SIZE,
                lambda p: _folder_action(key, folder_page, p),
            )
        )
        rows.append([Button("📤 Share links", callback_data=f"share:open:folder:{key}:{bookmark_page}")])
    elif folder.path and not children:
        text += "\n\nThis folder is empty."
    if key == "root":
        rows.append([Button("Uncategorized", callback_data="library:uncategorized:0")])
        rows.append([Button("All topics", callback_data=_folder_action(TOPICS_KEY))])
    label = "New subfolder" if folder.path and not source_root else "Create folder"
    rows.append([Button(label, callback_data=f"library:new:{key}")])
    if key in ("root", TOPICS_KEY):
        rows.append([Button("Create subfolder", callback_data="subpick:0:0")])
    if folder.parent_key:
        rows.append([Button("Back", callback_data=_folder_action(folder.parent_key))])
    else:
        rows.append([Button("Back to main menu", callback_data="library:menu")])
    rows.append(
        [
            Button("Back to all bookmarks", callback_data="library:all:0"),
            dashboard_button(),
        ]
    )
    return text, rows


def folder_prompt(db, uid, key):
    folder = _folder_index(db, uid).get(key)
    if folder is None:
        return None
    path = folder.path[1:] if folder.source else folder.path
    return SUBFOLDER_PROMPT + " / ".join(path) if path else FOLDER_PROMPT


def folder_name(name):
    parts = tuple(part.strip() for part in name.split("/"))
    name = " / ".join(parts)
    if all(parts) and len(name) <= 80 and name.isprintable():
        return name


def create_folder(db, uid, name):
    name = folder_name(name)
    if name is None:
        return FOLDER_NAME_ERROR, None
    key = _folder_key(tuple(name.split(" / ")))
    try:
        service.create_category(db, uid, name)
        text = f"Created folder {name}."
    except service.ServiceError as error:
        if error.status_code != 409:
            raise
        return "That folder name is already in use.", [
            [Button("Categories", callback_data=_folder_action())]
        ]
    return text, [
        [
            Button("Open folder", callback_data=_folder_action(key)),
            Button("Categories", callback_data=_folder_action()),
        ]
    ]
