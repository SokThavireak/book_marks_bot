from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from app import auth, service
from app.db import Base, configure_sqlite
from app.main import app, budgets, database
from app.models import Bookmark, LoginToken, UserSession
from app.page_metadata import PageMetadata
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

PASSWORD = "correct horse battery staple"


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "fetch_metadata", lambda url: PageMetadata())
    engine = create_engine(f"sqlite:///{tmp_path / 'api.db'}", connect_args={"check_same_thread": False})
    event.listen(engine, "connect", configure_sqlite)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    with factory() as db:
        service.seed_categories(db)

    def override():
        with factory() as db:
            yield db

    app.dependency_overrides[database] = override
    budgets.clear()
    yield factory
    app.dependency_overrides.pop(database)
    engine.dispose()


def login(store, telegram_id):
    with store() as db:
        user = service.get_or_create_user(db, telegram_id)
        token = auth.issue_token(db, user.id)
    client = TestClient(app)
    credentials = {"username": f"reader{telegram_id}", "password": PASSWORD}
    response = client.post("/api/v1/auth/setup", json={"token": token, **credentials})
    assert response.status_code == 200
    assert (
        client.post(
            "/api/v1/auth/logout", headers={"X-CSRF-Token": response.json()["csrf_token"]}
        ).status_code
        == 204
    )
    response = client.post("/api/v1/auth/login", json=credentials)
    assert response.status_code == 200
    assert "httponly" in response.headers["set-cookie"].lower()
    client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
    return client


def test_session_lifecycle(store):
    client = login(store, 100)
    assert client.get("/api/v1/auth/me").status_code == 200
    header = client.headers.pop("X-CSRF-Token")
    assert client.post("/api/v1/bookmarks", json={"url": "https://example.com"}).status_code == 403
    client.headers["X-CSRF-Token"] = header
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/bookmarks").status_code == 401
    with store() as db:
        assert db.scalar(select(UserSession)) is None


def test_telegram_web_session_uses_a_partitioned_cookie(store):
    login(store, 100)
    client = TestClient(app, base_url="https://dashboard.example")
    credentials = {"username": "reader100", "password": PASSWORD}
    headers = {"X-Bookmark-Embedded": "1", "Sec-Fetch-Site": "same-origin"}
    response = client.post("/api/v1/auth/login", json=credentials, headers=headers)
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert all(
        attribute in cookie for attribute in ("partitioned", "samesite=none", "secure", "httponly")
    )
    assert client.get("/api/v1/auth/me", headers=headers).json()["username"] == "reader100"
    assert client.get("/api/v1/auth/me").status_code == 401
    headers["X-CSRF-Token"] = response.json()["csrf_token"]
    logout = client.post("/api/v1/auth/logout", headers=headers)
    assert logout.status_code == 204
    assert "partitioned" in logout.headers["set-cookie"].lower()
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


@pytest.mark.parametrize("source", ["telegram", "dashboard"])
def test_sign_out_revokes_both_sides_for_only_the_active_account(store, source):
    from app import bot

    owner, other = login(store, 100), login(store, 200)
    second_browser = TestClient(app)
    assert (
        second_browser.post(
            "/api/v1/auth/login", json={"username": "reader100", "password": PASSWORD}
        ).status_code
        == 200
    )
    with store() as db:
        uid = service.get_or_create_user(db, 100).id
        if source == "telegram":
            assert "Signed out" in bot.dispatch(db, uid, "logout", "", "", []).text
    if source == "dashboard":
        assert owner.post("/api/v1/auth/logout").status_code == 204
    assert owner.get("/api/v1/bookmarks").status_code == 401
    assert second_browser.get("/api/v1/bookmarks").status_code == 401
    assert other.get("/api/v1/bookmarks").status_code == 200
    with store() as db:
        assert "signed out" in bot.dispatch(db, uid, "bookmarks", "", "", []).text.lower()


def test_single_use_and_expiration(store):
    with store() as db:
        user = service.get_or_create_user(db, -1)
        token = auth.issue_token(db, user.id)

    def claim(_):
        return TestClient(app).post("/api/v1/auth/exchange", json={"token": token}).status_code

    with ThreadPoolExecutor(max_workers=2) as workers:
        assert sorted(workers.map(claim, range(2))) == [200, 401]
    with store() as db:
        token = auth.issue_token(db, db.scalar(select(LoginToken.user_id)))
        row = db.scalar(select(LoginToken).where(LoginToken.token_hash == auth.digest(token)))
        row.expires_at = auth.now() - timedelta(seconds=1)
        db.commit()
    assert claim(0) == 401
    client = login(store, 456)
    with store() as db:
        session = auth.session_for(db, client.cookies.get("bookmark_session"))
        session.expires_at = auth.now() - timedelta(seconds=1)
        db.commit()
    assert client.get("/api/v1/auth/me").status_code == 401


def test_move_folder_preserves_nested_bookmarks_and_rejects_cycles(store):
    client = login(store, 1)
    path = "/api/v1/categories"
    parent = client.post(path, json={"name": "Information Technology"}).json()
    ai = client.post(path, json={"name": "AI"}).json()
    child = client.post(path, json={"name": "Tools", "parent_name": "AI"}).json()
    assert child["name"] == "AI / Tools"
    saved = client.post(
        "/api/v1/bookmarks",
        json={"url": "https://example.org/tools", "title": "Tools", "category_id": child["id"]},
    ).json()
    target = f"{path}/{ai['id']}"
    assert client.patch(target, json={"parent_name": child["name"]}).status_code == 422
    moved = client.patch(target, json={"parent_name": parent["name"]}).json()
    assert moved["name"] == "Information Technology / AI"
    names = {c["id"]: c["name"] for c in client.get(path).json()}
    assert names[child["id"]] == "Information Technology / AI / Tools"
    items = client.get("/api/v1/bookmarks", params={"category_id": child["id"]}).json()["items"]
    assert items[0]["id"] == saved["id"]
    assert client.patch(target, json={"parent_name": ""}).json()["name"] == "AI"


def test_private_library_workflow(store):
    owner, other = login(store, 1), login(store, 2)
    owner_id = owner.get("/api/v1/auth/me").json()["id"]
    api = "/api/v1"
    category = owner.post(api + "/categories", json={"name": "My reading"}).json()
    saved = owner.post(
        api + "/bookmarks",
        json={"url": "https://github.com", "tags": ["Python"], "category_id": category["id"]},
    )
    assert saved.status_code == 201
    path = api + f"/bookmarks/{saved.json()['id']}"
    assert owner.post(api + "/bookmarks", json={"url": "https://github.com"}).status_code == 409
    assert owner.get(api + "/search", params={"q": "PYTHON"}).json()["total"] == 1
    assert other.get(api + "/bookmarks").json()["total"] == 0
    assert other.get(api + "/bookmarks", headers={"X-Bookmark-User": str(owner_id)}).status_code == 401
    assert other.get(path).status_code == 404
    assert other.patch(path, json={"is_favorite": True}).status_code == 404
    assert other.delete(path).status_code == 404
    assert other.post(
        api + "/bookmarks", json={"url": "https://example.com", "category_id": category["id"]}
    ).status_code in (400, 404, 422)
    same_url = other.post(api + "/bookmarks", json={"url": "https://github.com"})
    assert same_url.status_code == 201 and same_url.json()["id"] != saved.json()["id"]
    assert owner.get(api + f"/bookmarks/{same_url.json()['id']}").status_code == 404
    assert owner.patch(path, json={"is_favorite": True}).json()["is_favorite"]
    assert owner.get(api + "/bookmarks?favorite=true").json()["total"] == 1
    assert owner.get(api + "/stats").json()["favorites"] == 1
    assert (
        owner.patch(api + f"/categories/{category['id']}", json={"name": "Read later"}).status_code
        == 200
    )
    assert owner.delete(api + f"/categories/{category['id']}").status_code == 204
    assert owner.get(api + "/bookmarks?category_id=0").json()["total"] == 1
    tag = owner.post(api + "/tags", json={"name": "new"}).json()
    assert other.delete(api + f"/tags/{tag['id']}").status_code == 404
    assert owner.delete(api + f"/tags/{tag['id']}").status_code == 204
    assert owner.delete(path).status_code == 204
    assert owner.get(path).status_code == 404


def test_validate_and_suggest(store):
    client = login(store, 1)
    assert client.get("/api/v1/bookmarks/99999999999999999999").status_code == 422
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/v1/suggestions?url=https://github.com").json()[0]["name"] == "Programming"
    assert (
        client.post("/api/v1/bookmarks", json={"url": "https://example.com", "user_id": 3}).status_code
        == 422
    )
    assert client.post("/api/v1/bookmarks", json={"url": "javascript:foo"}).status_code in (400, 422)


def test_dashboard_saves_create_website_category_on_sixth_link(store):
    client = login(store, 100)
    path = "/api/v1/bookmarks"
    for i in range(5):
        saved = client.post(path, json={"url": f"https://example.org/article/{i}"})
        assert saved.status_code == 201 and saved.json()["category_id"] is None
    saved = client.post(path, json={"url": "https://www.example.org/article/5"})
    assert saved.json()["category_id"] is None
    folder_id = next(
        c["id"] for c in client.get("/api/v1/categories").json() if c["site_key"] == "example.org"
    )
    assert client.get(path, params={"category_id": folder_id}).json()["total"] == 6
    assert client.delete(f"/api/v1/categories/{folder_id}").status_code == 204
    next_save = client.post(path, json={"url": "https://example.org/article/6"})
    assert next_save.status_code == 201 and next_save.json()["category_id"] is None


def test_exact_tag_combines_with_topic_and_platform(store):
    owner, other = login(store, 10), login(store, 20)
    topic = owner.post("/api/v1/categories", json={"name": "Languages"}).json()
    path = "/api/v1/bookmarks"
    for host, tags in [
        ("youtube.com", ["lesson", "python"]),
        ("github.com", ["lesson"]),
        ("youtu.be", ["lesson plan"]),
    ]:
        item = owner.post(
            path, json={"url": f"https://{host}/a", "tags": tags, "category_id": topic["id"]}
        )
        assert item.status_code == 201
    tag = next(t["id"] for t in owner.get("/api/v1/tags").json() if t["name"] == "lesson")
    other.post(path, json={"url": "https://youtube.com/private", "tags": ["lesson"]}).raise_for_status()
    assert owner.get(path, params={"tag_id": tag}).json()["total"] == 2
    combined = owner.get(
        path, params={"tag_id": tag, "source": "youtube.com", "category_id": topic["id"]}
    ).json()
    assert [item["url"] for item in combined["items"]] == ["https://youtube.com/a"]
    assert other.get(path, params={"tag_id": tag}).json()["total"] == 0


def test_dashboard_auto_respects_topic_and_manual_selection(store):
    owner = login(store, 91)
    path = "/api/v1/bookmarks"
    data = {"url": "https://youtu.be/abcdef", "title": "Python programming tutorial"}
    saved = owner.post(path, json=data).json()
    categories = owner.get("/api/v1/categories").json()
    assert saved["category_id"] == next(c["id"] for c in categories if c["name"] == "Programming")
    data.update(url="https://youtu.be/another", category_id=None)
    assert owner.post(path, json=data).json()["category_id"] is None


def test_dashboard_save_uses_page_title_when_no_title_was_entered(store, monkeypatch):
    monkeypatch.setattr(service, "fetch_metadata", lambda url: PageMetadata("A guide to animation"))
    client = login(store, 100)
    path = "/api/v1/bookmarks"
    saved = client.post(path, json={"url": "https://youtu.be/oU9MgKC4vCg", "title": ""})
    assert saved.json()["title"] == "A guide to animation"
    customized = client.post(path, json={"url": "https://example.org/page", "title": "My reading list"})
    assert customized.json()["title"] == "My reading list"


def test_video_preview_requires_bookmark_ownership(store, monkeypatch):
    from app import video_reader

    owner, other = login(store, 1), login(store, 2)
    url = "https://www.facebook.com/reel/123"
    saved = owner.post("/api/v1/bookmarks", json={"url": url, "title": "Reel"})
    target = f"/api/v1/bookmarks/{saved.json()['id']}/preview"
    calls = []

    def resolve(link):
        calls.append(link)
        return "https://media.fbcdn.net/a.mp4"

    monkeypatch.setattr(video_reader, "resolve_preview", resolve, raising=False)
    assert other.get(target).status_code == 404
    assert not calls
    assert owner.get(target).json() == {"url": "https://media.fbcdn.net/a.mp4"}
    assert calls == [url]


def test_source_folders_group_aliases_and_filter_topics_by_owner(store):
    owner, other = login(store, 1), login(store, 2)
    url = "/api/v1/bookmarks"
    topic = owner.post("/api/v1/categories", json={"name": "Information Technology / Coding"}).json()
    facebook = {
        "url": "https://www.facebook.com/reel/123",
        "title": "Facebook article",
        "category_id": topic["id"],
    }
    owner.post(url, json=facebook)
    owner.post(url, json={"url": "https://fb.watch/demo/", "title": "Unfiled Reel", "category_id": None})
    owner.post(url, json={**facebook, "url": "https://youtu.be/oU9MgKC4vCg", "title": "YouTube lesson"})
    other.post(
        url,
        json={"url": "https://www.tiktok.com/@creator", "title": "Private link", "category_id": None},
    )

    sources = owner.get("/api/v1/sources").json()
    assert sources == [
        {
            "key": "facebook.com",
            "name": "Facebook",
            "category_ids": [topic["id"]],
            "has_direct_links": True,
        },
        {
            "key": "youtube.com",
            "name": "YouTube",
            "category_ids": [topic["id"]],
            "has_direct_links": False,
        },
    ]

    def titles(client, **params):
        return [item["title"] for item in client.get(url, params=params).json()["items"]]

    assert set(titles(owner, source="facebook.com")) == {"Facebook article", "Unfiled Reel"}
    assert titles(owner, source="facebook.com", source_root="true") == ["Unfiled Reel"]
    assert titles(owner, source="facebook.com", category_id=topic["id"]) == ["Facebook article"]
    assert not titles(other, source="facebook.com")


def test_dashboard_serves_a_private_video_preview_clip(store, monkeypatch):
    from app import video_reader

    owner, other = login(store, 1), login(store, 2)
    url = "https://www.facebook.com/reel/1809163560392876"
    saved = owner.post("/api/v1/bookmarks", json={"url": url, "title": "Reel"})
    path = f"/api/v1/bookmarks/{saved.json()['id']}/preview/clip"
    calls = []

    def preview(link):
        calls.append(link)
        return b"preview bytes"

    monkeypatch.setattr(video_reader, "preview_clip", preview, raising=False)
    assert other.get(path).status_code == 404
    assert not calls
    response = owner.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"] == "video/mp4"
    assert response.headers["cache-control"] == "no-store"
    assert response.content == b"preview bytes"
    assert calls == [url]


def test_website_preview_uses_saved_url_and_requires_bookmark_ownership(store, monkeypatch):
    from app import page_metadata

    owner, other = login(store, 1), login(store, 2)
    url = "https://example.org/article"
    saved = owner.post("/api/v1/bookmarks", json={"url": url, "title": "Saved article"})
    target = f"/api/v1/bookmarks/{saved.json()['id']}/page-preview"
    calls = []

    def metadata(link):
        calls.append(link)
        return PageMetadata("Public page", "A page summary.", image_url="https://example.org/cover.png")

    monkeypatch.setattr(page_metadata, "fetch_metadata", metadata)
    monkeypatch.setattr(
        page_metadata, "fetch_preview_image", lambda link: "data:image/png;base64,YQ==", raising=False
    )
    assert other.get(target).status_code == 404
    assert not calls
    response = owner.get(target)
    assert response.json() == {
        "title": "Public page",
        "description": "A page summary.",
        "image": "data:image/png;base64,YQ==",
    }
    assert calls == [url]


def test_recent_view(store):
    client = login(store, 1234)
    path = "/api/v1/bookmarks"
    old = client.post(path, json={"url": "https://example.org/old"}).json()
    new = client.post(path, json={"url": "https://example.org/new"}).json()
    with store() as db:
        db.get(Bookmark, old["id"]).created_at = auth.now() - timedelta(days=8)
        db.commit()
    assert client.get(path).json()["total"] == 2
    results = client.get(path, params={"recent": True, "sort": "title"}).json()
    assert results["total"] == 1
    assert results["items"][0]["id"] == new["id"]


def test_bot_capture_and_web_exchange_share_the_library(store, monkeypatch):
    from urllib.parse import parse_qs, urlsplit

    from app import bot

    monkeypatch.setattr(bot, "fetch_metadata", lambda url: bot.PageMetadata())
    with store() as db:
        uid = service.get_or_create_user(db, 777, first_name="Reader").id
        assert "signed out" in bot.dispatch(db, uid, "bookmarks", "", "", []).text
        business = next(
            category for category in service.list_categories(db, uid) if category["name"] == "Business"
        )
        link = bot.dispatch(db, uid, "login", "", "", []).rows[0][0].url
        token = parse_qs(urlsplit(link).fragment)["token"][0]
    with TestClient(app) as client:
        exchange = client.post(
            "/api/v1/auth/setup", json={"token": token, "username": "reader777", "password": PASSWORD}
        )
        assert exchange.json()["first_name"] == "Reader"
        with store() as db:
            capture = bot.dispatch(db, uid, "capture", "", "Book club: https://hbr.org", [])
            assert "Saved under Business" in capture.text
        results = client.get("/api/v1/search", params={"q": "hbr"}).json()
        assert results["total"] == 1
        assert results["items"][0]["category_id"] == business["id"]
        client.headers["X-CSRF-Token"] = exchange.json()["csrf_token"]
        bookmark_id = results["items"][0]["id"]
        client.patch(f"/api/v1/bookmarks/{bookmark_id}", json={"title": "Book club reading"})
    with store() as db:
        recent = bot.dispatch(db, uid, "bookmarks", "", "", [])
        assert "Book club reading" in recent.text


def test_password_setup_requires_owner_link_and_legacy_session_cannot_bypass(store):
    with store() as db:
        user = service.get_or_create_user(db, 777)
        legacy_session = auth.create_session(db, user.id)
        token = auth.issue_token(db, user.id)
    with TestClient(app) as client:
        credentials = {"username": "Reader", "password": PASSWORD}
        client.cookies.set("bookmark_session", legacy_session)
        assert client.get("/api/v1/bookmarks").status_code == 401
        assert client.post("/api/v1/auth/exchange", json={"token": token}).status_code == 401
        assert client.post("/api/v1/auth/setup", json={"token": token, **credentials}).status_code == 200
        assert client.post("/api/v1/auth/setup", json={"token": token, **credentials}).status_code == 401
        assert (
            client.post("/api/v1/auth/login", json={**credentials, "password": "wrong"}).status_code
            == 401
        )
        assert (
            client.post("/api/v1/auth/login", json={**credentials, "username": "reader"}).status_code
            == 200
        )
        client.cookies.clear()
        client.cookies.set("bookmark_session", legacy_session)
        assert client.get("/api/v1/bookmarks").status_code == 401


def test_telegram_webapp_auto_login(store, monkeypatch):
    import hashlib
    import hmac
    import json
    import time
    from urllib.parse import urlencode

    bot_token = "123456:test-bot-token"
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", bot_token)

    def sign_init_data(telegram_id: int) -> str:
        pairs = {
            "auth_date": str(int(time.time())),
            "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
            "user": json.dumps({"id": telegram_id, "first_name": "Reader"}),
        }
        check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
        secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
        pairs["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        return urlencode(pairs)

    with store() as db:
        user = service.get_or_create_user(db, 888)
        uid = user.id
        token = auth.issue_token(db, uid)
        assert auth.set_up_password(db, token, "reader888", PASSWORD)

    with TestClient(app) as client:
        # Invalid signature is rejected
        assert client.post("/api/v1/auth/telegram", json={"init_data": "auth_date=1&hash=bad"}).status_code == 401
        # Valid Telegram WebApp initData signs in and sets a working session cookie
        signed = sign_init_data(888)
        response = client.post("/api/v1/auth/telegram", json={"init_data": signed})
        assert response.status_code == 200
        assert response.json()["username"] == "reader888"
        assert client.get("/api/v1/bookmarks").status_code == 200

        # Signing out of the bot blocks Mini App auto-login
        with store() as db:
            auth.sign_out_account(db, uid)
        client.cookies.clear()
        assert client.post("/api/v1/auth/telegram", json={"init_data": signed}).status_code == 401


def test_step3_folder_tags_and_platform_retrieval(store):
    with store() as db:
        user = service.get_or_create_user(db, 909)
        token = auth.issue_token(db, user.id)
        assert auth.set_up_password(db, token, "reader909", PASSWORD)

    with TestClient(app) as client:
        login = client.post("/api/v1/auth/login", json={"username": "reader909", "password": PASSWORD})
        assert login.status_code == 200
        headers = {"X-CSRF-Token": login.json()["csrf_token"]}

        folder = client.post(
            "/api/v1/categories",
            json={"name": "Information Technology / Coding"},
            headers=headers,
        )
        assert folder.status_code == 201
        folder_id = folder.json()["id"]

        created = client.post(
            "/api/v1/bookmarks",
            json={
                "url": "https://www.youtube.com/watch?v=kqtD5dpn9C8",
                "title": "Python for Beginners - Learn Coding with Python in 1 Hour",
                "category_id": folder_id,
                "tags": ["Python", "Beginner"],
            },
            headers=headers,
        )
        assert created.status_code == 201
        item = created.json()
        tag_ids = {tag["name"]: tag["id"] for tag in item["tags"]}
        assert set(tag_ids) == {"Python", "Beginner"}

        # Find by topic folder
        by_topic = client.get(f"/api/v1/bookmarks?category_id={folder_id}").json()["items"]
        assert [b["id"] for b in by_topic] == [item["id"]]

        # Find by each tag
        for tag_name in ("Python", "Beginner"):
            by_tag = client.get(f"/api/v1/bookmarks?tag_id={tag_ids[tag_name]}").json()["items"]
            assert [b["id"] for b in by_tag] == [item["id"]]

        # Find by platform source
        sources = client.get("/api/v1/sources").json()
        youtube_source = next(s for s in sources if s["key"] == "youtube.com")
        assert folder_id in youtube_source["category_ids"]
        by_platform = client.get("/api/v1/bookmarks?source=youtube.com").json()["items"]
        assert [b["id"] for b in by_platform] == [item["id"]]
