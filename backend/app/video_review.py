"""Durable, owner-scoped review of supported social video captures."""

import secrets
from urllib.parse import urlsplit

from sqlalchemy import case, select, update
from sqlalchemy.exc import IntegrityError

from . import service
from .bookmark_sources import SOURCES_BY_HOST, clip_identity, is_facebook_video
from .models import Bookmark, Category, VideoReview
from .smart_folders import record_decision
from .url_parser import normalize_url


def _public(row):
    return {
        key: getattr(row, key)
        for key in ("bookmark_id", "token", "state", "category_name", "summary", "basis")
    }


def video_platform(url):
    try:
        normalized, host = normalize_url(url)
    except ValueError:
        return None
    if is_facebook_video(urlsplit(normalized)):
        return "Facebook"
    if clip_identity(normalized):
        return SOURCES_BY_HOST[host].name
    return None


def _owned(uid):
    return VideoReview.bookmark_id.in_(select(Bookmark.id).where(Bookmark.user_id == uid))


def capture_video(db, uid, url, *, title=None, description=None):
    if not video_platform(url):
        raise service.ServiceError(422, "Expected a Facebook, TikTok or Instagram video link.")
    token = secrets.token_urlsafe(16)
    item, created = service.create_bookmark(
        db,
        uid,
        url,
        title=title,
        description=description,
        category_id=None,
        review_token=token,
    )
    if not created:
        # A re-paste opts an older automatic capture into review. Claim it only
        # while the URL and automatic filing are still current.
        claim = db.execute(
            update(Bookmark)
            .where(
                Bookmark.id == item["id"],
                Bookmark.user_id == uid,
                Bookmark.normalized_url == normalize_url(url)[0],
                Bookmark.category_chosen.is_(False),
                ~select(VideoReview.bookmark_id).where(VideoReview.bookmark_id == Bookmark.id).exists(),
            )
            .values(category_chosen=True)
        )
        if claim.rowcount:
            db.add(VideoReview(bookmark_id=item["id"], token=token, state="draft"))
        db.commit()
    review = db.scalar(
        select(VideoReview)
        .where(
            _owned(uid),
            VideoReview.bookmark_id == item["id"],
            VideoReview.state.in_(("draft", "pending")),
        )
        .execution_options(populate_existing=True)
    )
    return item, created, _public(review) if review else None


def get_video_review(db, uid, token):
    row = db.scalar(
        select(VideoReview)
        .where(_owned(uid), VideoReview.token == token, VideoReview.state.in_(("draft", "pending")))
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise service.ServiceError(404, "This video review is no longer available.")
    return _public(row)


def next_video_review(db, uid):
    next_item = db.execute(
        select(VideoReview, Bookmark.url)
        .join(Bookmark, Bookmark.id == VideoReview.bookmark_id)
        .where(Bookmark.user_id == uid, VideoReview.state.in_(("pending", "draft")))
        .order_by((VideoReview.state == "pending").desc(), Bookmark.id)
        .limit(1)
    ).first()
    if next_item is None:
        return None
    review, url = next_item
    return {**_public(review), "url": url}


def _advance(db, uid, previous_token, states, **values):
    # Use the same lock order as dashboard edits on PostgreSQL. The conditional
    # update below also claims the button atomically on SQLite.
    db.scalar(
        select(Bookmark.id)
        .join(VideoReview, VideoReview.bookmark_id == Bookmark.id)
        .where(Bookmark.user_id == uid, VideoReview.token == previous_token)
        .with_for_update(of=Bookmark)
    )
    result = db.execute(
        update(VideoReview)
        .where(_owned(uid), VideoReview.token == previous_token, VideoReview.state.in_(states))
        .values(**values)
        .returning(VideoReview)
    )
    row = result.scalar_one_or_none()
    if row is None:
        db.rollback()
        raise service.ServiceError(409, "This video review is no longer available.")
    return row


def publish_video_review(db, uid, token, *, summary, category_name, basis):
    row = _advance(
        db,
        uid,
        token,
        ("draft", "pending"),
        state="pending",
        summary=summary,
        category_name=service._name(category_name),
        basis=basis,
        token=secrets.token_urlsafe(16),
    )
    db.commit()
    return _public(row)


def _folder(db, uid, name):
    query = select(Category).where(service._visible(uid), Category.name_key == name.casefold())
    existing = db.scalar(query)
    if existing:
        return existing
    try:
        with db.begin_nested():
            folder = Category(
                user_id=uid, name=name, name_key=name.casefold(), icon="folder", color="#2563EB"
            )
            db.add(folder)
            db.flush()
        return folder
    except IntegrityError:
        return db.scalars(query).one()


def accept_video_review(db, uid, token, *, category_id=None, folder_name=None):
    row = _advance(db, uid, token, ("pending",), state="accepted")
    try:
        folder = (
            _folder(db, uid, folder_name or row.category_name)
            if category_id is None
            else db.get(Category, service._category_id(db, uid, category_id))
        )
        fields = {"category_chosen": True, "category_id": folder.id}
        record_decision(
            db, uid, action="accepted", bookmark_id=row.bookmark_id, chosen_category_id=folder.id
        )
        if row.summary:
            note = f"{row.basis}: {row.summary}" if row.basis else row.summary
            fields["description"] = case(
                (Bookmark.description.is_(None) | (Bookmark.description == ""), note),
                else_=Bookmark.description + "\n\n" + note,
            )
        db.execute(
            update(Bookmark)
            .where(Bookmark.id == row.bookmark_id, Bookmark.user_id == uid)
            .values(**fields)
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return folder.name


def dismiss_video_review(db, uid, token):
    _advance(db, uid, token, ("draft", "pending"), state="dismissed")
    db.commit()


def list_pending_reviews(db, uid, *, limit=25):
    rows = db.execute(
        select(VideoReview, Bookmark.title, Bookmark.url)
        .join(Bookmark, Bookmark.id == VideoReview.bookmark_id)
        .where(Bookmark.user_id == uid, VideoReview.state == "pending")
        .order_by(Bookmark.id.desc())
        .limit(limit)
    ).all()
    return [
        {**_public(review), "title": title, "url": url}
        for review, title, url in rows
    ]
