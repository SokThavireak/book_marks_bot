from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import smart_folders, subfolders, video_translation, youtube_reader
from .bookmark_sources import (
    VIDEO_FOLDERS,
    bookmark_source,
    clip_identity,
    library_source,
    library_source_domains,
    source_link_identity,
    youtube_video_id,
)
from .bookmark_titles import bookmark_title, has_placeholder_title
from .categorization import RULES, classify, rank_categories, suggest_tags
from .models import (
    Bookmark,
    Category,
    DismissedFolderSuggestion,
    FolderDecision,
    Tag,
    User,
    VideoReview,
    utcnow,
)
from .page_metadata import EMPTY_PAGE, PageMetadata, fetch_metadata
from .url_parser import (
    extract_urls,  # noqa: F401 -- shared bot-facing interface
    normalize_url,
)


class ServiceError(ValueError):
    def __init__(self, status_code, message):
        super().__init__(message)
        self.status_code = status_code


def seed_categories(db):
    existing = set(db.scalars(select(Category.name_key).where(Category.user_id.is_(None))))
    for name, icon, color, *_ in RULES:
        if name.casefold() not in existing:
            db.add(Category(name=name, name_key=name.casefold(), icon=icon, color=color))
    db.commit()


def get_or_create_user(db, telegram_id, username=None, first_name=None):
    query = select(User).where(User.telegram_id == telegram_id)
    user = db.scalar(query)
    if user is None:
        user = User(telegram_id=telegram_id, bot_signed_out=telegram_id > 0)
        db.add(user)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            user = db.scalars(query).one()
    user.username = username
    user.first_name = first_name
    db.commit()
    return user


def _category_dict(row):
    return {
        key: getattr(row, key)
        for key in ("id", "name", "icon", "color", "user_id", "site_key", "description", "keywords", "auto_keywords")
    }


def _tag_dict(row):
    return {"id": row.id, "name": row.name}


def _bookmark_dict(row):
    fields = ("id", "url", "title", "description", "domain", "category_id", "is_favorite")
    source = library_source(row.domain)
    return {
        **{key: getattr(row, key) for key in fields},
        "source": {"key": source.key, "name": source.name},
        "tags": [_tag_dict(t) for t in row.tags],
        "created_at": row.created_at.replace(tzinfo=UTC).isoformat(),
    }


def _visible(uid):
    return or_(Category.user_id.is_(None), Category.user_id == uid)


def _require(db, model, uid, row_id):
    item = db.scalar(select(model).where(model.user_id == uid, model.id == row_id))
    if item is None:
        raise ServiceError(404, f"{model.__name__} not found.")
    return item


def _name(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 80:
        raise ServiceError(422, "Names must contain 1 to 80 characters.")
    return value.strip()


def _category_id(db, uid, category_id):
    if (
        category_id is not None
        and db.scalar(select(Category.id).where(Category.id == category_id, _visible(uid))) is None
    ):
        raise ServiceError(404, "Category not found.")
    return category_id


def _url(url):
    try:
        return normalize_url(url)
    except ValueError as exc:
        raise ServiceError(422, str(exc)) from exc


def list_categories(db, uid):
    rows = db.scalars(select(Category).where(_visible(uid)).order_by(Category.id))
    return [_category_dict(row) for row in rows]


def list_sources(db, uid):
    rows = db.execute(
        select(Bookmark.domain, Bookmark.category_id, Category.site_key)
        .outerjoin(Category, Category.id == Bookmark.category_id)
        .where(Bookmark.user_id == uid)
        .distinct()
    )
    groups = {}
    for domain, category_id, site_key in rows:
        source = library_source(domain)
        group = groups.setdefault(
            source.key,
            {"key": source.key, "name": source.name, "category_ids": set(), "has_direct_links": False},
        )
        if category_id is None or site_key == source.key:
            group["has_direct_links"] = True
        else:
            group["category_ids"].add(category_id)
    return [
        {**group, "category_ids": sorted(group["category_ids"])}
        for group in sorted(groups.values(), key=lambda group: group["name"].casefold())
    ]


def suggest_categories(db, uid, url, context="", title="", description=""):
    normalized = _url(url)[0]
    categories = list_categories(db, uid)
    page = PageMetadata(title=title, description=description) if (title or description) else EMPTY_PAGE
    recs = smart_folders.recommend_folders(db, uid, categories, normalized, context, page, limit=3)
    if recs:
        return [
            {
                **rec.category,
                "reason": rec.reason,
                "score": rec.score,
                "is_custom": rec.is_custom,
                "matched_terms": list(rec.matched_terms),
            }
            for rec in recs
        ]
    ranked = classify(normalized, context)
    defaults = {c["name"]: c for c in categories if c["user_id"] is None}
    return [defaults[name] for name in ranked if name in defaults]


def recommend_for_bookmark(db, uid, bookmark_id, *, limit=3):
    item = get_bookmark(db, uid, bookmark_id)
    categories = list_categories(db, uid)
    page = PageMetadata(title=item["title"], description=item["description"] or "")
    tag_names = tuple(t["name"] for t in item["tags"])
    recs = smart_folders.recommend_folders(
        db, uid, categories, item["url"], "", page, tag_names, limit=limit
    )
    suggested_tags = suggest_tags(f"{item['title']} {item['description'] or ''}")
    return {
        "bookmark_id": item["id"],
        "recommendations": [
            {
                "category": rec.category,
                "score": rec.score,
                "reason": rec.reason,
                "is_custom": rec.is_custom,
                "matched_terms": list(rec.matched_terms),
            }
            for rec in recs
        ],
        "suggested_tags": suggested_tags,
    }


def _file_subtopic(db, uid, item, categories, text, tags):
    parent = next((c for c in categories if c["id"] == item["category_id"]), None)
    if not parent or parent["site_key"] or "/" in parent["name"]:
        return None
    prefix = parent["name"] + " / "
    children = [c["name"][len(prefix):] for c in categories if c["name"].startswith(prefix)]
    topic = subfolders.child_topic(parent["name"], children, text, tags)
    if not topic or len(prefix + topic) > 80:
        return None
    path = prefix + topic
    # Serialize creation for this user and recheck the bookmark after slow network calls.
    db.scalar(select(User.id).where(User.id == uid).with_for_update())
    current = db.execute(
        select(Bookmark.category_id, Bookmark.url, Category.name)
        .join(Category, Category.id == Bookmark.category_id)
        .where(Bookmark.id == item["id"], Bookmark.user_id == uid).with_for_update()
    ).first()
    if current != (parent["id"], item["url"], parent["name"]):
        return None
    existing = select(Category).where(_visible(uid), Category.name_key == path.casefold())
    folder = db.scalar(existing)
    if not folder:
        try:
            return update_bookmark(db, uid, item["id"], new_category_name=path, automatic_folder=True), path
        except ServiceError as error:
            if error.status_code != 409:
                raise
            return None
    updated = update_bookmark(db, uid, item["id"], category_id=folder.id, automatic_folder=True)
    return updated, folder.name


def reanalyze_bookmark(db, uid, bookmark_id, *, limit=3):
    item = get_bookmark(db, uid, bookmark_id)
    page = fetch_metadata(item["url"])
    if not page.title:
        page = PageMetadata(title=item["title"], description=item["description"] or "")
    language = ""
    summary = ""
    if youtube_video_id(urlsplit(item["url"])):
        yt = youtube_reader.analyze_youtube(item["url"], page, "")
        signals, caption = video_translation.video_signals(item["url"], yt.signals, yt.caption)
        language, summary = yt.language, yt.summary
    else:
        signals, caption = video_translation.video_signals(item["url"], page, "")
    categories = list_categories(db, uid)
    tag_names = tuple(t["name"] for t in item["tags"])
    recs = smart_folders.recommend_folders(
        db, uid, categories, item["url"], caption, signals, tag_names, limit=limit
    )
    text = " ".join(filter(None, (signals.title or item["title"], signals.description,
                                  signals.headings, caption, summary)))
    suggested_tags = suggest_tags(text)
    filed = _file_subtopic(db, uid, item, categories, text, tag_names)
    return {
        "filed": filed,
        "bookmark_id": item["id"],
        "language": language,
        "summary": summary,
        "recommendations": [
            {
                "category": rec.category,
                "score": rec.score,
                "reason": rec.reason,
                "is_custom": rec.is_custom,
                "matched_terms": list(rec.matched_terms),
            }
            for rec in recs
        ],
        "suggested_tags": suggested_tags,
    }


def record_folder_feedback(
    db,
    uid,
    *,
    action,
    bookmark_id=None,
    suggested_category_id=None,
    chosen_category_id=None,
    terms="",
):
    if bookmark_id is not None and not terms:
        row = db.scalar(select(Bookmark).where(Bookmark.user_id == uid, Bookmark.id == bookmark_id))
        if row is not None:
            terms = smart_folders.extract_decision_terms(
                row.title, row.description or "", row.url, tuple(t.name for t in row.tags)
            )
    if suggested_category_id is not None:
        _category_id(db, uid, suggested_category_id)
    if chosen_category_id is not None:
        _category_id(db, uid, chosen_category_id)
    smart_folders.record_decision(
        db,
        uid,
        action=action,
        bookmark_id=bookmark_id,
        suggested_category_id=suggested_category_id,
        chosen_category_id=chosen_category_id,
        terms=terms,
    )
    db.commit()


def reset_recommendation_history(db, uid):
    db.execute(delete(FolderDecision).where(FolderDecision.user_id == uid))
    db.execute(delete(DismissedFolderSuggestion).where(DismissedFolderSuggestion.user_id == uid))
    db.commit()


def list_folder_suggestions(db, uid):
    return [
        {
            "topic_key": s.topic_key,
            "name": s.name,
            "count": s.count,
            "bookmark_ids": list(s.bookmark_ids),
            "sample_titles": list(s.sample_titles),
        }
        for s in smart_folders.detect_new_folder_suggestions(db, uid)
    ]


def accept_folder_suggestion(db, uid, *, topic_key, name, description=None, move_bookmark_ids=()):
    folder = create_category(db, uid, name=name, description=description)
    moved = 0
    if move_bookmark_ids:
        rows = db.scalars(
            select(Bookmark).where(
                Bookmark.user_id == uid,
                Bookmark.id.in_(move_bookmark_ids),
            )
        ).all()
        for row in rows:
            if not row.category_chosen or row.category_id is None:
                row.category_id = folder["id"]
                row.category_chosen = True
                moved += 1
        db.commit()
    return {"category": folder, "moved": moved}


def dismiss_folder_suggestion(db, uid, topic_key):
    existing = db.scalar(
        select(DismissedFolderSuggestion).where(
            DismissedFolderSuggestion.user_id == uid,
            DismissedFolderSuggestion.topic_key == topic_key,
        )
    )
    if existing is None:
        db.add(DismissedFolderSuggestion(user_id=uid, topic_key=topic_key))
        db.commit()


def categorize_capture(categories, url, context, page):
    by_name = {category["name"]: category for category in categories}
    custom = [c["name"] for c in categories if c["user_id"] is not None and not c["site_key"]]
    ranked = [
        (by_name[name], score)
        for name, score in rank_categories(url, context, page, custom)
        if name in by_name
    ]
    suggested = [category for category, _ in ranked[:3]]
    if ranked:
        category, best = ranked[0]
        runner_up = ranked[1][1] if len(ranked) > 1 else 0
        if best >= 6 and best - runner_up >= 3:
            return category["id"], suggested
    return None, suggested


def find_captured_bookmarks(db, uid, normalized_urls):
    rows = db.scalars(
        select(Bookmark).where(Bookmark.user_id == uid, Bookmark.normalized_url.in_(normalized_urls))
    )
    return {row.normalized_url: _bookmark_dict(row) for row in rows}


def _commit(db, message):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ServiceError(409, message) from None


def _set_category_name(db, uid, row, name):
    name = _name(name)
    taken = select(Category.id).where(_visible(uid), Category.name_key == name.casefold())
    if row.id is not None:
        taken = taken.where(Category.id != row.id)
    if db.scalar(taken) is not None or name.casefold() == "uncategorized":
        raise ServiceError(409, "Category name already exists.")
    row.name, row.name_key = name, name.casefold()


def _refresh_auto_keywords(row):
    extracted = smart_folders.extract_folder_keywords(
        row.name, row.description or "", row.keywords or ""
    )
    row.auto_keywords = ", ".join(extracted) if extracted else None


def _folder_path(name, parent=None):
    parts = [part.strip() for part in name.split("/")]
    if parent and parent.strip():
        parts = [part.strip() for part in parent.split("/")] + parts
    path = " / ".join(parts)
    if not all(parts) or len(path) > 80:
        raise ServiceError(422, "Use nonempty folder names and a full path of at most 80 characters.")
    return path


def _add_category(db, uid, name, icon, color, *, description=None, keywords=None, parent_name=None):
    full_name = _folder_path(name, parent_name)
    row = Category(
        user_id=uid,
        icon=icon,
        color=color,
        description=(description or "").strip() or None,
        keywords=(keywords or "").strip() or None,
    )
    _set_category_name(db, uid, row, full_name)
    _refresh_auto_keywords(row)
    db.add(row)
    return row


def create_category(
    db, uid, name, icon="folder", color="#2563EB", *, description=None, keywords=None, parent_name=None
):
    row = _add_category(
        db, uid, name, icon, color, description=description, keywords=keywords, parent_name=parent_name
    )
    _commit(db, "Category name already exists.")
    return _category_dict(row)


def update_category(db, uid, row_id, **fields):
    row = _require(db, Category, uid, row_id)
    if "name" in fields or "parent_name" in fields:
        name = fields.get("name", row.name.split(" / ")[-1])
        full_name = _folder_path(name, fields.get("parent_name"))
        if full_name.casefold().startswith(row.name_key + " / "):
            raise ServiceError(422, "A folder cannot be moved inside itself.")
        # Keep folder IDs stable so bookmarks and saved choices follow the whole branch.
        children = db.scalars(
            select(Category).where(
                Category.user_id == uid,
                Category.site_key.is_(None),
                Category.name_key.startswith(row.name_key + " / ", autoescape=True),
            )
        ).all()
        depth = len(row.name.split(" / "))
        changes = [(row, full_name)]
        for child in children:
            suffix = child.name.split(" / ")[depth:]
            changes.append((child, _folder_path(" / ".join(suffix), full_name)))
        try:
            with db.no_autoflush:
                for folder, path in changes:
                    _set_category_name(db, uid, folder, path)
                    _refresh_auto_keywords(folder)
        except ServiceError:
            db.rollback()
            raise
    for key in ("color", "icon"):
        if key in fields:
            setattr(row, key, fields[key])
    if "description" in fields:
        row.description = (fields["description"] or "").strip() or None
    if "keywords" in fields:
        row.keywords = (fields["keywords"] or "").strip() or None
    if "description" in fields or "keywords" in fields:
        _refresh_auto_keywords(row)
    _commit(db, "Category name already exists.")
    return _category_dict(row)


def delete_category(db, uid, row_id):
    row = _require(db, Category, uid, row_id)
    affected = select(Bookmark.id).where(Bookmark.user_id == uid, Bookmark.category_id == row_id)
    db.execute(
        update(VideoReview)
        .where(
            VideoReview.bookmark_id.in_(affected.order_by(Bookmark.id).with_for_update()),
            VideoReview.state.in_(("draft", "pending")),
        )
        .values(state="changed")
    )
    if row.site_key:
        # Removing an automatic folder leaves those links unsorted by the user's choice.
        db.execute(
            update(Bookmark)
            .where(Bookmark.user_id == uid, Bookmark.category_id == row_id)
            .values(category_chosen=True)
        )
    db.delete(row)
    db.commit()
    db.expire_all()


def list_tags(db, uid):
    return [
        _tag_dict(t) for t in db.scalars(select(Tag).where(Tag.user_id == uid).order_by(Tag.name_key))
    ]


def _ensure_tag(db, uid, name):
    name = _name(name)
    query = select(Tag).where(Tag.user_id == uid, Tag.name_key == name.casefold())
    tag = db.scalar(query)
    if tag is None:
        try:
            with db.begin_nested():
                tag = Tag(user_id=uid, name=name, name_key=name.casefold())
                db.add(tag)
                db.flush()
        except IntegrityError:
            tag = db.scalars(query).one()
    return tag


def create_tag(db, uid, name):
    tag = _ensure_tag(db, uid, name)
    db.commit()
    return _tag_dict(tag)


def delete_tag(db, uid, row_id):
    db.delete(_require(db, Tag, uid, row_id))
    db.commit()


def select_bookmark_tag(db, uid, item_id, tag_id, selected):
    row = db.scalar(
        select(Bookmark).where(Bookmark.user_id == uid, Bookmark.id == item_id).with_for_update()
    )
    if row is None:
        raise ServiceError(404, "Bookmark not found.")
    tag = _require(db, Tag, uid, tag_id)
    if selected and tag not in row.tags:
        if len(row.tags) >= 32:
            raise ServiceError(422, "A bookmark can have up to 32 tags.")
        row.tags.append(tag)
        tag.last_used_at = utcnow()
    elif not selected and tag in row.tags:
        row.tags.remove(tag)
    db.commit()
    return _bookmark_dict(row)
    db.expire_all()


def _set_bookmark(db, uid, row, fields, *, automatic_category=False, automatic_tags=False):
    if "category_id" in fields:
        row.category_id = _category_id(db, uid, fields["category_id"])
        row.category_chosen = not automatic_category
    if "title" in fields:
        row.title = (fields["title"] or "").strip() or bookmark_title(row.normalized_url)
    for key in ("description", "is_favorite"):
        if key in fields:
            setattr(row, key, fields[key])
    if "tags" in fields:
        previous = {tag.id for tag in row.tags}
        names = {_name(name).casefold(): _name(name) for name in (fields["tags"] or [])}
        row.tags = [_ensure_tag(db, uid, name) for name in names.values()]
        if not automatic_tags:
            for tag in row.tags:
                if tag.id not in previous:
                    tag.last_used_at = utcnow()


def _source_folder(db, uid, source, eligible):
    owned = select(Category).where(Category.user_id == uid)
    folder = db.scalar(owned.where(Category.site_key == source.key))
    if folder:
        return folder

    if source.key in VIDEO_FOLDERS:
        clips = (
            select(Bookmark.clip_identity)
            .where(
                Bookmark.user_id == uid,
                Bookmark.domain.in_(source.domains),
                Bookmark.clip_identity.is_not(None),
            )
            .distinct()
            .limit(5)
        )
        if len(db.scalars(clips).all()) < 5:
            return None
    else:
        identities = set()
        for url in db.scalars(select(Bookmark.normalized_url).where(*eligible)):
            identities.add(source_link_identity(url, source))
            if len(identities) == 6:
                break
        else:
            return None

    named = db.scalar(owned.where(Category.name_key == source.name.casefold()))
    if named:
        # A user-created topic may share a platform's name. Keep it a topic.
        return None
    try:
        with db.begin_nested():
            folder = Category(
                user_id=uid,
                name=source.name,
                name_key=source.name.casefold(),
                icon="folder",
                color="#2563EB",
            )
            folder.site_key = source.key
            db.add(folder)
    except IntegrityError:
        # A dashboard category may have claimed the name during this capture.
        return None
    return folder


def _file_bookmarks_by_source(db, uid, source):
    eligible = (
        Bookmark.user_id == uid,
        Bookmark.domain.in_(source.domains),
        Bookmark.category_chosen.is_(False),
    )
    _source_folder(db, uid, source, eligible)


def create_bookmark(
    db: Session,
    uid,
    url,
    *,
    automatic_category=False,
    automatic_tags=False,
    read_page_title=False,
    review_token=None,
    **fields,
):
    normalized, domain = _url(url)
    query = select(Bookmark).where(Bookmark.user_id == uid, Bookmark.normalized_url == normalized)
    page = EMPTY_PAGE
    supplied_title = fields.get("title") or ""
    if read_page_title and not (fields.get("title") or "").strip():
        existing = db.scalar(query)
        if existing:
            return _bookmark_dict(existing), False
        db.commit()
        page = fetch_metadata(normalized)
        fields["title"] = bookmark_title(normalized, page)
        if page.description and not (fields.get("description") or "").strip():
            fields["description"] = page.description
    if read_page_title and "category_id" not in fields:
        signals = PageMetadata(
            supplied_title or page.title, fields.get("description") or "", page.headings
        )
        signals, _ = video_translation.video_signals(normalized, signals, "")
        fields["category_id"], _ = categorize_capture(list_categories(db, uid), normalized, "", signals)
        automatic_category = True
    source = bookmark_source(domain) if automatic_category or "category_id" not in fields else None
    clip = clip_identity(normalized)
    if clip:
        source = bookmark_source(domain)
    elif source and source.key in VIDEO_FOLDERS:
        source = None
    if source:
        # Serialize auto-filing across concurrent writes for the same owner on PostgreSQL.
        db.scalar(select(User.id).where(User.id == uid).with_for_update())
    existing = db.scalar(query)
    if existing:
        return _bookmark_dict(existing), False
    row = Bookmark(
        user_id=uid,
        url=url,
        normalized_url=normalized,
        domain=domain,
        clip_identity=clip,
        title=bookmark_title(normalized),
    )
    try:
        # Claim the unique identity before creating tags or other optional fields.
        db.add(row)
        db.flush()
        _set_bookmark(
            db, uid, row, fields, automatic_category=automatic_category, automatic_tags=automatic_tags
        )
        if row.category_chosen and row.category_id:
            smart_folders.record_decision(
                db, uid, action="manual", bookmark_id=row.id, chosen_category_id=row.category_id
            )
        if review_token:
            # Keep this capture unsorted until the owner explicitly chooses a folder.
            row.category_chosen = True
            db.add(VideoReview(bookmark_id=row.id, token=review_token, state="draft"))
        if source:
            _file_bookmarks_by_source(db, uid, source)
        db.commit()
    except ServiceError:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        existing = db.scalar(query)
        if existing:
            return _bookmark_dict(existing), False
        raise ServiceError(409, "Bookmark could not be saved.") from None
    return _bookmark_dict(row), True


def refresh_placeholder_title(db, uid, item_id, normalized, previous, title):
    if title == previous or not has_placeholder_title(normalized, previous):
        return False
    result = db.execute(
        update(Bookmark)
        .where(
            Bookmark.user_id == uid,
            Bookmark.id == item_id,
            Bookmark.normalized_url == normalized,
            Bookmark.title == previous,
        )
        .values(title=title)
    )
    db.commit()
    return bool(result.rowcount)


def get_bookmark(db, uid, row_id):
    return _bookmark_dict(_require(db, Bookmark, uid, row_id))


def update_bookmark(db, uid, row_id, *, new_category_name=None, automatic_tags=False,
                    automatic_folder=False, **fields):
    try:
        target = _url(fields["url"]) if "url" in fields else None
        clip = clip_identity(target[0]) if target else None
        if clip:
            db.scalar(select(User.id).where(User.id == uid).with_for_update())
        row = db.scalar(
            select(Bookmark)
            .where(Bookmark.user_id == uid, Bookmark.id == row_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if row is None:
            raise ServiceError(404, "Bookmark not found.")
        if len(fields.get("description") or "") > max(4096, len(row.description or "")):
            raise ServiceError(422, "Notes exceed the available length.")
        if new_category_name is not None:
            category = _add_category(db, uid, new_category_name, "folder", "#2563EB")
            try:
                db.flush()
            except IntegrityError:
                raise ServiceError(409, "Category name already exists.") from None
            fields["category_id"] = category.id
        if "category_id" in fields or "url" in fields:
            owned = select(Bookmark.id).where(Bookmark.user_id == uid, Bookmark.id == row_id)
            if "category_id" not in fields:
                owned = owned.where(Bookmark.url != fields["url"])
            db.execute(
                update(VideoReview)
                .where(VideoReview.bookmark_id.in_(owned), VideoReview.state.in_(("draft", "pending")))
                .values(state="changed")
            )
            db.refresh(row)
        changed_clip = clip and row.normalized_url != target[0]
        if target:
            row.normalized_url, row.domain = target
            row.clip_identity = clip
            row.url = fields["url"]
        previous_category_id = row.category_id
        _set_bookmark(db, uid, row, fields, automatic_tags=automatic_tags)
        if (
            "category_id" in fields
            and fields["category_id"] is not None
            and fields["category_id"] != previous_category_id
            and not automatic_folder
        ):
            terms = smart_folders.extract_decision_terms(
                row.title, row.description or "", row.url, tuple(t.name for t in row.tags)
            )
            smart_folders.record_decision(
                db,
                uid,
                action="moved" if previous_category_id is not None else "manual",
                bookmark_id=row.id,
                suggested_category_id=previous_category_id,
                chosen_category_id=fields["category_id"],
                terms=terms,
            )
        if changed_clip:
            _file_bookmarks_by_source(db, uid, bookmark_source(row.domain))
        db.commit()
    except ServiceError:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        raise ServiceError(409, "This link is already in your bookmarks.") from None
    return _bookmark_dict(row)


def delete_bookmark(db, uid, row_id):
    db.delete(_require(db, Bookmark, uid, row_id))
    db.commit()


def list_bookmarks(
    db,
    uid,
    q="",
    category_id=None,
    uncategorized=False,
    favorite=None,
    sort="newest",
    offset=0,
    limit=50,
    recent=False,
    source=None,
    source_root=False,
    tag_id=None,
):
    query = select(Bookmark).where(Bookmark.user_id == uid)
    if tag_id is not None:
        query = query.where(Bookmark.tags.any((Tag.id == tag_id) & (Tag.user_id == uid)))
    if source:
        query = query.where(Bookmark.domain.in_(library_source_domains(source)))
    if recent:
        cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=7)
        query = query.where(Bookmark.created_at >= cutoff)
    if uncategorized:
        query = query.where(_without_topic(uid))
    elif category_id is not None:
        folder = db.scalar(select(Category).where(Category.id == category_id, Category.user_id == uid))
        if folder and folder.site_key:
            site = bookmark_source(folder.site_key)
            membership = Bookmark.domain.in_(site.domains)
            if folder.site_key in VIDEO_FOLDERS:
                membership &= Bookmark.clip_identity.is_not(None)
            query = query.where(
                or_(
                    Bookmark.category_id == category_id,
                    membership,
                )
            )
        else:
            query = query.where(Bookmark.category_id == category_id)
    elif source and source_root:
        source_categories = select(Category.id).where(Category.site_key == source, _visible(uid))
        query = query.where(
            or_(Bookmark.category_id.is_(None), Bookmark.category_id.in_(source_categories))
        )
    if favorite is not None:
        query = query.where(Bookmark.is_favorite == favorite)
    if q and q.strip():
        key = q.strip()
        columns = [Bookmark.title, Bookmark.url, Bookmark.domain, Bookmark.description]
        matches = [col.icontains(key, autoescape=True) for col in columns]
        category_matches = select(Category.id).where(
            _visible(uid), Category.name.icontains(key, autoescape=True)
        )
        query = query.where(
            or_(
                *matches,
                Bookmark.category_id.in_(category_matches),
                Bookmark.tags.any(Tag.name.icontains(key, autoescape=True)),
            )
        )
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    order = {
        "newest": Bookmark.created_at.desc(),
        "oldest": Bookmark.created_at,
        "title": func.lower(Bookmark.title),
    }.get(sort)
    if order is None:
        raise ServiceError(422, "Unsupported sort order.")
    rows = db.scalars(query.order_by(order, Bookmark.id.desc()).offset(offset).limit(limit))
    return [_bookmark_dict(row) for row in rows], total


def _without_topic(uid):
    platforms = select(Category.id).where(Category.user_id == uid, Category.site_key.is_not(None))
    return or_(Bookmark.category_id.is_(None), Bookmark.category_id.in_(platforms))


def stats(db, uid):
    count = func.count
    total, favorites, uncategorized = db.execute(
        select(
            count(),
            count().filter(Bookmark.is_favorite.is_(True)),
            count().filter(_without_topic(uid)),
        )
        .select_from(Bookmark)
        .where(Bookmark.user_id == uid)
    ).one()
    categories = db.scalar(
        select(count()).select_from(Category).where(_visible(uid), Category.site_key.is_(None))
    )
    return {
        "total": total,
        "favorites": favorites,
        "uncategorized": uncategorized,
        "categories": categories,
    }
