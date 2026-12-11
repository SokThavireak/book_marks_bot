from concurrent.futures import ThreadPoolExecutor

import pytest
from app import service, video_review
from app.db import Base
from app.url_parser import extract_urls, normalize_url
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker


@pytest.fixture
def database(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'bookmarks.db'}")

    @event.listens_for(engine, "connect")
    def enable_fk(conn, _):
        conn.execute("pragma foreign_keys=on")

    sessions = sessionmaker(engine, expire_on_commit=False)
    Base.metadata.create_all(engine)
    with sessions() as db:
        service.seed_categories(db)
        a = service.get_or_create_user(db, 1001, "a").id
        b = service.get_or_create_user(db, 1002, "b").id
    yield sessions, a, b
    engine.dispose()


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("openai.com", "Artificial Intelligence"),
        ("github.com", "Programming"),
        ("www.figma.com", "Design"),
        ("www.youtube.com", "Entertainment"),
        ("www.coursera.org", "Education"),
        ("www.notion.so", "Productivity"),
        ("www.reuters.com", "News"),
        ("stackoverflow.com", "Programming"),
        ("www.amazon.com", "Shopping"),
        ("hbr.org", "Business"),
    ],
)
def test_suggestions(database, host, expected):
    sessions, a, _ = database
    with sessions() as db:
        url = "https://" + host
        suggestions = service.suggest_categories(db, a, url)
        assert suggestions[0]["name"] == expected
        bookmark, created = service.create_bookmark(db, a, url)
        assert created and bookmark["category_id"] is None


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com",
        "http:///example.com",
        "https://alice:password@example.com",
        "http://example.com:abc",
        "http://example.com:65536",
        "https://example.com/a b",
        "https://example.com\\path",
        "http://fake..host",
        "http://[::1]extra",
        "https://bad%2fhost",
    ],
)
def test_invalid_urls(url):
    with pytest.raises(ValueError):
        normalize_url(url)


def test_extraction():
    assert extract_urls("plain text") == []
    assert extract_urls(
        "Here (https://a.test/A_(B)), https://user:pw@evil.test and https://b.test."
    ) == ["https://a.test/A_(B)", "https://b.test"]
    assert len(extract_urls(" ".join(f"https://example.com/{n}" for n in range(22)))) == 20


def test_persistence_ownership_search_and_edits(database):
    sessions, a, b = database
    with sessions() as db:
        c = service.create_category(db, a, "Reading")
        item, created = service.create_bookmark(
            db, a, "HTTPS://EXAMPLE.COM:443", tags=["One", "one", "Two"]
        )
        assert created and len(item["tags"]) == 2
        same, created = service.create_bookmark(db, a, "https://example.com/")
        assert same["id"] == item["id"] and not created
        other, _ = service.create_bookmark(db, b, "https://example.com/")
        assert other["id"] != item["id"]
        service.update_bookmark(
            db,
            a,
            item["id"],
            title="Yearbook",
            description="Annual reference",
            category_id=c["id"],
            is_favorite=True,
        )
    with sessions() as db:
        for term in ["yearBOOK", "READING", "ONE", "Https://", "REFERENCE", "example.com"]:
            assert service.list_bookmarks(db, a, q=term)[1] == 1
        assert service.list_bookmarks(db, a, q="%")[1] == 0
        assert service.list_bookmarks(db, b, q="Yearbook")[1] == 0
        assert service.list_bookmarks(db, a, category_id=c["id"], favorite=True)[1] == 1
        assert service.stats(db, a) == {"total": 1, "categories": 13, "favorites": 1, "uncategorized": 0}
        for operation in [
            lambda: service.update_bookmark(db, b, item["id"], title="oops"),
            lambda: service.delete_bookmark(db, b, item["id"]),
            lambda: service.update_bookmark(db, b, other["id"], category_id=c["id"]),
            lambda: service.delete_category(db, b, c["id"]),
            lambda: service.delete_tag(db, b, item["tags"][0]["id"]),
        ]:
            with pytest.raises(service.ServiceError) as error:
                operation()
            assert error.value.status_code == 404
        service.delete_category(db, a, c["id"])
        assert service.get_bookmark(db, a, item["id"])["category_id"] is None
        service.update_bookmark(db, a, item["id"], tags=[], is_favorite=False)
        assert service.stats(db, a)["favorites"] == 0
        service.delete_bookmark(db, a, item["id"])
        assert service.list_bookmarks(db, a)[1] == 0


def test_concurrent_capture(database):
    sessions, a, _ = database

    def capture(_):
        with sessions() as db:
            return service.create_bookmark(db, a, "https://github.com", tags=["work"])[1]

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(capture, range(8))) == 1


VIDEO = "https://www.facebook.com/share/v/example/"
CODING = "Facebook / Information Technology / Coding"


def publish_review(db, uid, url=VIDEO, category_name=CODING):
    item, _, draft = video_review.capture_video(db, uid, url)
    proposal = video_review.publish_video_review(
        db,
        uid,
        draft["token"],
        summary="A Python tutorial.",
        category_name=category_name,
        basis="Transcript",
    )
    return item, proposal


def test_video_review_persists_across_sessions_and_preserves_edits(database):
    sessions, uid, other = database
    with sessions() as db:
        item, review = publish_review(db, uid)
        for i in range(7):
            service.create_bookmark(db, uid, f"https://www.facebook.com/post/{i}")
        assert service.get_bookmark(db, uid, item["id"])["category_id"] is None
        service.update_bookmark(db, uid, item["id"], url=VIDEO, description="My notes", title="My title")
    with sessions() as db:
        _, created, duplicate = video_review.capture_video(db, uid, VIDEO)
        assert not created and duplicate == review
        with pytest.raises(service.ServiceError):
            video_review.accept_video_review(db, other, review["token"])
        assert video_review.accept_video_review(db, uid, review["token"]) == CODING
    with sessions() as db:
        with pytest.raises(service.ServiceError):
            video_review.accept_video_review(db, uid, review["token"])
        saved = service.get_bookmark(db, uid, item["id"])
        assert saved["title"] == "My title"
        assert saved["description"] == "My notes\n\nTranscript: A Python tutorial."
        assert service.list_bookmarks(db, uid, q=CODING)[1] == 1
        assert video_review.capture_video(db, uid, VIDEO)[2] is None


@pytest.mark.parametrize("fields", [{"category_id": None}, {"url": "https://other.test/new"}])
def test_video_review_invalidated_by_dashboard_choice(database, fields):
    sessions, uid, _ = database
    with sessions() as db:
        item, review = publish_review(db, uid)
        service.update_bookmark(db, uid, item["id"], **fields)
        with pytest.raises(service.ServiceError):
            video_review.accept_video_review(db, uid, review["token"])
        assert service.get_bookmark(db, uid, item["id"])["category_id"] is None


def test_video_review_replacement_and_manual_choice(database):
    sessions, uid, other = database
    with sessions() as db:
        item, review = publish_review(db, uid)
        replacement = video_review.publish_video_review(
            db,
            uid,
            review["token"],
            summary="Painting demonstration",
            category_name="Facebook / Art",
            basis="Uploaded video",
        )
        with pytest.raises(service.ServiceError):
            video_review.dismiss_video_review(db, uid, review["token"])
        private = service.create_category(db, other, "Other user's folder")
        with pytest.raises(service.ServiceError):
            video_review.accept_video_review(db, uid, replacement["token"], category_id=private["id"])
        chosen = service.create_category(db, uid, "Things to paint")
        assert (
            video_review.accept_video_review(db, uid, replacement["token"], category_id=chosen["id"])
            == chosen["name"]
        )
        assert service.get_bookmark(db, uid, item["id"])["category_id"] == chosen["id"]


def test_concurrent_review_acceptance_adds_notes_once(database):
    sessions, uid, _ = database
    with sessions() as db:
        item, review = publish_review(db, uid)

    def accept():
        with sessions() as db:
            try:
                return video_review.accept_video_review(db, uid, review["token"])
            except service.ServiceError as exc:
                return exc.status_code

    with ThreadPoolExecutor(2) as pool:
        outcomes = [pool.submit(accept) for _ in range(2)]
        assert {f.result() for f in outcomes} == {CODING, 409}
    with sessions() as db:
        assert service.get_bookmark(db, uid, item["id"])["description"].count("Python tutorial") == 1


@pytest.mark.parametrize(
    ("platform", "pattern", "profile"),
    [
        ("TikTok", "https://tiktok.com/@artist/video/{}", "https://tiktok.com/@artist"),
        ("Instagram", "https://instagram.com/reel/{}", "https://instagram.com/artist"),
    ],
)
def test_source_folder_contains_clips_across_topic_categories(database, platform, pattern, profile):
    sessions, uid, other = database
    with sessions() as db:
        service.create_bookmark(db, uid, profile)
        approved, review = publish_review(db, uid, pattern.format(1), f"{platform} / Art")
        video_review.accept_video_review(db, uid, review["token"])
        for index in range(2, 5):
            video_review.capture_video(db, uid, pattern.format(index))
        video_review.capture_video(db, uid, pattern.format(4) + "?utm_source=share")
        assert not any(c["name"] == platform for c in service.list_categories(db, uid))
        pending, _, _ = video_review.capture_video(db, uid, pattern.format(5))
        folders = service.list_categories(db, uid)
        source = next(c for c in folders if c["name"] == platform)
        topic = next(c for c in folders if c["name"].endswith("/ Art"))
        links, count = service.list_bookmarks(db, uid, category_id=source["id"])
        assert count == 6 and profile not in [b["url"] for b in links]
        assert service.get_bookmark(db, uid, approved["id"])["category_id"] == topic["id"]
        assert service.get_bookmark(db, uid, pending["id"])["category_id"] is None
        assert not any(c["name"] == platform for c in service.list_categories(db, other))


def test_repaste_legacy_automatic_video_preserves_filing_until_review(database):
    sessions, uid, _ = database
    with sessions() as db:
        original = service.create_category(db, uid, "Old folder")
        item, _ = service.create_bookmark(
            db,
            uid,
            VIDEO,
            automatic_category=True,
            category_id=original["id"],
            description="Keep these notes.",
        )
        saved, created, review = video_review.capture_video(db, uid, VIDEO)
        assert not created and saved == item and review["state"] == "draft"
        assert service.get_bookmark(db, uid, item["id"])["category_id"] == original["id"]
        review = video_review.publish_video_review(
            db, uid, review["token"], summary=None, category_name=CODING, basis="Title only"
        )
        video_review.dismiss_video_review(db, uid, review["token"])
        assert video_review.capture_video(db, uid, VIDEO)[2] is None
        assert service.get_bookmark(db, uid, item["id"])["category_id"] == original["id"]
        manual_url = VIDEO + "?v=manual"
        service.create_bookmark(db, uid, manual_url, category_id=original["id"])
        assert video_review.capture_video(db, uid, manual_url)[2] is None


def test_long_notes_roundtrip_after_summary(database):
    from app.schemas import BookmarkPatch

    sessions, uid, _ = database
    with sessions() as db:
        item, review = publish_review(db, uid)
        service.update_bookmark(db, uid, item["id"], description="a" * 4096)
        video_review.accept_video_review(db, uid, review["token"])
        saved = service.get_bookmark(db, uid, item["id"])
        assert len(saved["description"]) > 4096
        # Shape used by Editor.tsx when the user changes only the title.
        payload = BookmarkPatch(url=VIDEO, title="My clip", description=saved["description"], tags=[])
        edited = service.update_bookmark(db, uid, item["id"], **payload.model_dump(exclude_unset=True))
        assert edited["description"] == saved["description"]
        assert edited["category_id"] == saved["category_id"]
        with pytest.raises(service.ServiceError):
            service.update_bookmark(db, uid, item["id"], description=edited["description"] + "a")


def test_smart_collection_keeps_prior_automatic_topics(database):
    sessions, uid, _ = database
    with sessions() as db:
        folder = service.create_category(db, uid, "Prior automatic assignment")
        first, _ = service.create_bookmark(
            db,
            uid,
            "https://instagram.com/reel/a",
            category_id=folder["id"],
            automatic_category=True,
        )
        for code in ("b", "c", "d", "e"):
            video_review.capture_video(db, uid, f"https://instagram.com/reel/{code}")
        source = next(c for c in service.list_categories(db, uid) if c["name"] == "Instagram")
        assert service.list_bookmarks(db, uid, category_id=source["id"])[1] == 5
        assert service.get_bookmark(db, uid, first["id"])["category_id"] == folder["id"]


def test_deleting_legacy_folder_invalidates_pending_review(database):
    sessions, uid, _ = database
    with sessions() as db:
        category = service.create_category(db, uid, "Old category")
        service.create_bookmark(db, uid, VIDEO, category_id=category["id"], automatic_category=True)
        item, review = publish_review(db, uid)
        service.delete_category(db, uid, category["id"])
        with pytest.raises(service.ServiceError):
            video_review.accept_video_review(db, uid, review["token"])
        assert service.get_bookmark(db, uid, item["id"])["category_id"] is None
