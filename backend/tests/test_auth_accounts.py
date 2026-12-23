"""Focused tests for A1 (Email OTP signup/login), A2 (Google GIS), and A3 (Account linking)."""

import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app import auth, auth_accounts, bot, email_sender, google_auth, main, service
from app.db import Base
from app.models import Bookmark, User
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

PASSWORD = "correct horse battery staple"


@pytest.fixture
def env(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'auth_accounts.db'}", connect_args={"check_same_thread": False}
    )

    @event.listens_for(engine, "connect")
    def fk(conn, _):
        conn.execute("pragma foreign_keys=on")

    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    Base.metadata.create_all(engine)
    with sessions() as db:
        service.seed_categories(db)
        u = service.get_or_create_user(db, 501, "tg_alice", "Alice")
        assert auth.set_up_password(db, auth.issue_token(db, u.id), "tg_alice", PASSWORD)
        service.create_bookmark(db, u.id, "https://example.org/alice-existing", title="Alice Existing")

    monkeypatch.setattr(main, "SessionLocal", sessions)
    monkeypatch.setattr(bot, "SessionLocal", sessions)
    # Reset per-process rate limiter between tests
    main.budgets.clear()
    yield sessions
    engine.dispose()


def _bot_send(text="", *, user=501, callback=None):
    message = SimpleNamespace(
        text=text,
        caption=None,
        entities=(),
        caption_entities=(),
        reply_text=AsyncMock(return_value=SimpleNamespace(message_id=99)),
        video=None,
        reply_to_message=None,
        reply_markup=None,
    )
    query = (
        None
        if callback is None
        else SimpleNamespace(data=callback, answer=AsyncMock(), edit_message_text=AsyncMock())
    )
    update = SimpleNamespace(
        update_id=None,
        effective_message=message,
        callback_query=query,
        effective_user=SimpleNamespace(id=user, first_name="User", username=f"u{user}"),
        effective_chat=SimpleNamespace(type="private", id=user),
    )
    context = SimpleNamespace(bot_data={}, bot=SimpleNamespace(id=405))
    asyncio.run(bot.handle(update, context))
    return query.edit_message_text if (query and query.edit_message_text.await_count) else message.reply_text


def test_default_off_provider_flags_preserve_existing_login(env, monkeypatch):
    monkeypatch.delenv("EMAIL_AUTH_ENABLED", raising=False)
    monkeypatch.delenv("GOOGLE_AUTH_ENABLED", raising=False)
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("AUTH_CODE_SECRET", raising=False)
    monkeypatch.delenv("EMAIL_FROM", raising=False)
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.delenv("SMTP_HOST", raising=False)

    client = TestClient(main.app)
    cfg = client.get("/api/v1/auth/config").json()
    assert cfg["email_auth_enabled"] is False
    assert cfg["google_auth_enabled"] is False
    assert cfg["google_client_id"] is None

    # EMAIL_AUTH_ENABLED=true WITHOUT dedicated AUTH_CODE_SECRET and sender config stays disabled!
    monkeypatch.setenv("EMAIL_AUTH_ENABLED", "true")
    assert client.get("/api/v1/auth/config").json()["email_auth_enabled"] is False
    assert client.post("/api/v1/auth/email/start", json={"email": "new@example.com", "password": PASSWORD}).status_code == 503
    assert client.post("/api/v1/auth/google", json={"credential": "x" * 30}).status_code == 503

    # Existing Telegram username+password login continues working normally
    login = client.post("/api/v1/auth/login", json={"username": "tg_alice", "password": PASSWORD})
    assert login.status_code == 200
    assert login.json()["username"] == "tg_alice"


def test_a1_email_signup_codes_leading_zeros_resend_change_expiry_and_no_overwrite(env, monkeypatch):
    monkeypatch.setenv("EMAIL_AUTH_ENABLED", "true")
    monkeypatch.setenv("AUTH_CODE_SECRET", "unit-test-secret-key-123456")
    monkeypatch.setenv("EMAIL_FROM", "no-reply@example.com")
    monkeypatch.setenv("RESEND_API_KEY", "re_test_dummy_key")

    now_ref = [datetime(2026, 12, 23, 12, 0, 0)]
    monkeypatch.setattr(auth, "now", lambda: now_ref[0])

    sent_codes: list[tuple[str, str]] = []
    should_fail = [True]

    def fake_send(to_email, code, *, purpose="signup"):
        if should_fail[0]:
            raise email_sender.EmailDeliveryError("Temporary provider failure")
        sent_codes.append((to_email, code))

    monkeypatch.setattr(email_sender, "send_verification_code", fake_send)
    codes_iter = iter(["004219", "007890", "009911", "001122"])
    monkeypatch.setattr(auth_accounts, "_generate_code", lambda: next(codes_iter))

    client = TestClient(main.app)

    # 1. Delivery failure keeps signup pending with immediate retry (cooldown 0)
    r1 = client.post("/api/v1/auth/email/start", json={"email": "Alice.New@Example.com", "password": PASSWORD})
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["delivery_failed"] is True
    assert d1["cooldown_seconds"] == 0
    assert d1["masked_email"] == "a***w@example.com"
    token = d1["attempt_token"]

    # Cannot verify while delivery failed
    assert client.post("/api/v1/auth/email/verify", json={"attempt_token": token, "code": "004219"}).status_code == 400

    # 2. Retry succeeds immediately without waiting 60s
    should_fail[0] = False
    r2 = client.post("/api/v1/auth/email/resend", json={"attempt_token": token})
    assert r2.status_code == 200 and r2.json()["delivery_failed"] is False
    assert sent_codes[-1] == ("alice.new@example.com", "007890")

    # 3. 60-second resend cooldown enforced
    assert client.post("/api/v1/auth/email/resend", json={"attempt_token": token}).status_code == 429

    # 4. After 60s, resend invalidates the old code ("007890")
    now_ref[0] += timedelta(seconds=61)
    r3 = client.post("/api/v1/auth/email/resend", json={"attempt_token": token})
    assert r3.status_code == 200
    assert sent_codes[-1] == ("alice.new@example.com", "009911")
    # Old code fails
    assert client.post("/api/v1/auth/email/verify", json={"attempt_token": token, "code": "007890"}).status_code == 400

    # 5. Change email enforces the same 60-second cooldown, then sends new code to new address
    assert client.post("/api/v1/auth/email/change", json={"attempt_token": token, "email": "alice2@example.com"}).status_code == 429
    now_ref[0] += timedelta(seconds=61)
    r4 = client.post("/api/v1/auth/email/change", json={"attempt_token": token, "email": "alice2@example.com"})
    assert r4.status_code == 200
    assert r4.json()["masked_email"] == "a***2@example.com"
    assert sent_codes[-1] == ("alice2@example.com", "001122")

    # 6. Verify with leading-zero code completes signup & opens normal dashboard session
    v_ok = client.post("/api/v1/auth/email/verify", json={"attempt_token": token, "code": "001122"})
    assert v_ok.status_code == 200
    me = v_ok.json()
    assert me["email"] == "alice2@example.com"
    # Code works once (replay rejected)
    assert client.post("/api/v1/auth/email/verify", json={"attempt_token": token, "code": "001122"}).status_code == 400

    # Account has no Telegram identity (telegram_id is None) and can use dashboard & logout/login
    with env() as db:
        u = db.get(User, me["id"])
        assert u is not None and u.telegram_id is None and u.email == "alice2@example.com"
    assert client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": me["csrf_token"]}).status_code == 204
    relogin = client.post("/api/v1/auth/login", json={"username": "alice2@example.com", "password": PASSWORD})
    assert relogin.status_code == 200 and relogin.json()["id"] == me["id"]

    # Signup with existing email returns 409 without overwriting password
    dup = client.post("/api/v1/auth/email/start", json={"email": "alice2@example.com", "password": "a different long password"})
    assert dup.status_code == 409

    # 7. Test 5-attempt per-code limit and 30-minute expiry
    monkeypatch.setattr(auth_accounts, "_generate_code", lambda: "005555")
    s2 = client.post("/api/v1/auth/email/start", json={"email": "limits@example.com", "password": PASSWORD}).json()
    for i in range(4):
        assert client.post("/api/v1/auth/email/verify", json={"attempt_token": s2["attempt_token"], "code": "999999"}).status_code == 400
    assert client.post("/api/v1/auth/email/verify", json={"attempt_token": s2["attempt_token"], "code": "999999"}).status_code == 429
    # Even the real code is now blocked until resend
    assert client.post("/api/v1/auth/email/verify", json={"attempt_token": s2["attempt_token"], "code": "005555"}).status_code == 429

    # Expiry after 30 minutes
    s3 = client.post("/api/v1/auth/email/start", json={"email": "expire@example.com", "password": PASSWORD}).json()
    now_ref[0] += timedelta(minutes=31)
    assert client.post("/api/v1/auth/email/verify", json={"attempt_token": s3["attempt_token"], "code": "005555"}).status_code == 400


def test_a2_google_signin_validation_new_returning_and_conflict_link(env, monkeypatch):
    monkeypatch.setenv("GOOGLE_AUTH_ENABLED", "true")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client.apps.googleusercontent.com")

    claims_by_token = {
        "tok_new_user_1234567890": {
            "iss": "https://accounts.google.com",
            "aud": "test-client.apps.googleusercontent.com",
            "sub": "google-sub-001",
            "email": "guser@example.com",
            "email_verified": True,
            "name": "Google User",
        },
        "tok_returning_renamed_12345": {
            "iss": "accounts.google.com",
            "aud": "test-client.apps.googleusercontent.com",
            "sub": "google-sub-001",
            "email": "guser-renamed@example.com",
            "email_verified": True,
            "name": "Google User",
        },
        "tok_unverified_email_12345": {
            "iss": "https://accounts.google.com",
            "aud": "test-client.apps.googleusercontent.com",
            "sub": "google-sub-unv",
            "email": "unv@example.com",
            "email_verified": False,
        },
        "tok_wrong_issuer_123456789": {
            "iss": "https://evil.example.com",
            "aud": "test-client.apps.googleusercontent.com",
            "sub": "google-sub-evil",
            "email": "evil@example.com",
            "email_verified": True,
        },
        "tok_conflict_email_1234567": {
            "iss": "https://accounts.google.com",
            "aud": "test-client.apps.googleusercontent.com",
            "sub": "google-sub-conflict",
            "email": "existing@example.com",
            "email_verified": True,
        },
    }

    def fake_verify(token, request, audience=None):
        if token not in claims_by_token:
            raise ValueError("Invalid token")
        return claims_by_token[token]

    monkeypatch.setattr(google_auth.id_token, "verify_oauth2_token", fake_verify)
    client = TestClient(main.app)

    # Unverified email and wrong issuer rejected
    assert client.post("/api/v1/auth/google", json={"credential": "tok_unverified_email_12345"}).status_code == 401
    assert client.post("/api/v1/auth/google", json={"credential": "tok_wrong_issuer_123456789"}).status_code == 401

    # First sign-in creates account without Telegram or OTP
    r1 = client.post("/api/v1/auth/google", json={"credential": "tok_new_user_1234567890"})
    assert r1.status_code == 200
    uid1 = r1.json()["id"]
    assert client.get("/api/v1/auth/me").status_code == 200

    # Returning sign-in with same sub (even different email) reopens exact same account
    client2 = TestClient(main.app)
    r2 = client2.post("/api/v1/auth/google", json={"credential": "tok_returning_renamed_12345"})
    assert r2.status_code == 200 and r2.json()["id"] == uid1

    # Conflict: verified Google email already belongs to an existing password account -> require confirmation
    with env() as db:
        u = User(telegram_id=None, email="existing@example.com", email_verified_at=auth.now(), first_name="Ex")
        db.add(u)
        db.flush()
        salt = b"0123456789abcdef"
        from app.models import LoginCredential

        db.add(LoginCredential(user_id=u.id, username=None, salt=salt, password_hash=auth.password_hash(PASSWORD, salt)))
        db.commit()
        existing_uid = u.id

    c_client = TestClient(main.app)
    conflict = c_client.post("/api/v1/auth/google", json={"credential": "tok_conflict_email_1234567"})
    assert conflict.status_code == 409
    body = conflict.json()
    assert body["link_required"] is True and body["link_token"]

    # Wrong password fails; right password links Google to existing account preserving user_id
    assert c_client.post(
        "/api/v1/auth/google/confirm-link",
        json={"link_token": body["link_token"], "password": "wrong password"},
    ).status_code == 401
    ok = c_client.post(
        "/api/v1/auth/google/confirm-link",
        json={"link_token": body["link_token"], "password": PASSWORD},
    )
    assert ok.status_code == 200 and ok.json()["id"] == existing_uid


def test_a3_existing_telegram_linking_and_dashboard_to_telegram_conflict(env, monkeypatch):
    monkeypatch.setenv("EMAIL_AUTH_ENABLED", "true")
    monkeypatch.setenv("AUTH_CODE_SECRET", "unit-test-secret-key-123456")
    monkeypatch.setenv("EMAIL_FROM", "no-reply@example.com")
    monkeypatch.setenv("RESEND_API_KEY", "re_test_dummy_key")
    monkeypatch.setenv("GOOGLE_AUTH_ENABLED", "true")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client.apps.googleusercontent.com")
    monkeypatch.setattr(email_sender, "send_verification_code", lambda to, code, purpose="signup": None)
    monkeypatch.setattr(auth_accounts, "_generate_code", lambda: "001234")
    monkeypatch.setattr(
        google_auth.id_token,
        "verify_oauth2_token",
        lambda token, req, audience=None: {
            "iss": "https://accounts.google.com",
            "aud": "test-client.apps.googleusercontent.com",
            "sub": "google-sub-tg-alice",
            "email": "alice-tg@example.com",
            "email_verified": True,
            "name": "Alice TG",
        },
    )

    # 1. Existing Telegram user signs in -> links email with a DISTINCT password + Google -> preserves user_id & data
    email_distinct_password = "distinct email passphrase 2026"
    client = TestClient(main.app)
    me = client.post("/api/v1/auth/login", json={"username": "tg_alice", "password": PASSWORD}).json()
    hdr = {"X-CSRF-Token": me["csrf_token"]}
    orig_uid = me["id"]

    # Linking endpoints require CSRF
    assert (
        client.post(
            "/api/v1/account/link/email/start",
            json={"email": "alice-tg@example.com", "password": email_distinct_password},
        ).status_code
        == 403
    )

    st = client.post(
        "/api/v1/account/link/email/start",
        json={"email": "alice-tg@example.com", "password": email_distinct_password},
        headers=hdr,
    ).json()
    ver = client.post(
        "/api/v1/account/link/email/verify",
        json={"attempt_token": st["attempt_token"], "code": "001234"},
        headers=hdr,
    )
    assert ver.status_code == 200 and ver.json()["email"] == "alice-tg@example.com"

    # Both DISTINCT credentials work independently for the SAME user_id, and cross-passwords fail!
    c_legacy = TestClient(main.app)
    assert c_legacy.post("/api/v1/auth/login", json={"username": "tg_alice", "password": PASSWORD}).json()["id"] == orig_uid
    assert c_legacy.post("/api/v1/auth/login", json={"username": "tg_alice", "password": email_distinct_password}).status_code == 401
    c_email = TestClient(main.app)
    assert c_email.post("/api/v1/auth/login", json={"username": "alice-tg@example.com", "password": email_distinct_password}).json()["id"] == orig_uid
    assert c_email.post("/api/v1/auth/login", json={"username": "alice-tg@example.com", "password": PASSWORD}).status_code == 401

    gl = client.post("/api/v1/account/link/google", json={"credential": "valid-google-jwt-token-1234"}, headers=hdr)
    assert gl.status_code == 200 and gl.json()["google_connected"] is True

    # Cannot silently replace an already-linked Google subject with a different one
    monkeypatch.setattr(
        google_auth.id_token,
        "verify_oauth2_token",
        lambda token, req, audience=None: {
            "iss": "https://accounts.google.com",
            "aud": "test-client.apps.googleusercontent.com",
            "sub": "google-sub-different-999",
            "email": "different@example.com",
            "email_verified": True,
        },
    )
    assert client.post("/api/v1/account/link/google", json={"credential": "other-google-jwt-token-1234"}, headers=hdr).status_code == 409

    # Google sign-in after Telegram sign-out restores the exact same library!
    assert client.post("/api/v1/auth/logout", headers=hdr).status_code == 204
    monkeypatch.setattr(
        google_auth.id_token,
        "verify_oauth2_token",
        lambda token, req, audience=None: {
            "iss": "https://accounts.google.com",
            "aud": "test-client.apps.googleusercontent.com",
            "sub": "google-sub-tg-alice",
            "email": "alice-tg@example.com",
            "email_verified": True,
        },
    )
    restored = client.post("/api/v1/auth/google", json={"credential": "valid-google-jwt-token-1234"})
    assert restored.status_code == 200 and restored.json()["id"] == orig_uid
    bms = client.get("/api/v1/bookmarks").json()["items"]
    assert len(bms) == 1 and bms[0]["title"] == "Alice Existing"
    assert client.get("/api/v1/auth/me").json()["id"] == orig_uid

    # 2. Dashboard-first email user connects a fresh Telegram account via bot confirmation
    dash_client = TestClient(main.app)
    s = dash_client.post("/api/v1/auth/email/start", json={"email": "dashfirst@example.com", "password": PASSWORD}).json()
    dash_me = dash_client.post("/api/v1/auth/email/verify", json={"attempt_token": s["attempt_token"], "code": "001234"}).json()
    dash_hdr = {"X-CSRF-Token": dash_me["csrf_token"]}
    dash_client.post("/api/v1/bookmarks", json={"url": "https://example.org/dash-bm"}, headers=dash_hdr)

    link_info = dash_client.post("/api/v1/account/link/telegram", headers=dash_hdr).json()
    raw_tok = link_info["token"]

    # Trying to link Telegram ID 501 (already belongs to tg_alice with data) preserves BOTH accounts!
    conflict_reply = _bot_send(callback=f"tglink:ok:{raw_tok}", user=501)
    assert "already belongs to another" in conflict_reply.await_args.args[0].lower()
    with env() as db:
        assert db.scalar(select(User.id).where(User.telegram_id == 501)) == orig_uid
        assert db.get(User, dash_me["id"]).telegram_id is None

    # Confirming with an unused Telegram ID 999 links cleanly preserving dashboard user ID & bookmarks
    prompt_reply = _bot_send(f"/start link_{raw_tok}", user=999)
    assert "confirm" in prompt_reply.await_args.args[0].lower()
    ok_reply = _bot_send(callback=f"tglink:ok:{raw_tok}", user=999)
    assert "telegram connected" in ok_reply.await_args.args[0].lower()
    with env() as db:
        linked = db.get(User, dash_me["id"])
        assert linked.telegram_id == 999
        assert db.scalar(select(Bookmark.id).where(Bookmark.user_id == linked.id)) is not None


def test_a2_a3_google_first_user_has_no_email_password_and_can_add_after_telegram_link(env, monkeypatch):
    monkeypatch.setenv("EMAIL_AUTH_ENABLED", "true")
    monkeypatch.setenv("AUTH_CODE_SECRET", "unit-test-secret-key-123456")
    monkeypatch.setenv("EMAIL_FROM", "no-reply@example.com")
    monkeypatch.setenv("RESEND_API_KEY", "re_test_dummy_key")
    monkeypatch.setenv("GOOGLE_AUTH_ENABLED", "true")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client.apps.googleusercontent.com")
    monkeypatch.setattr(email_sender, "send_verification_code", lambda to, code, purpose="signup": None)
    monkeypatch.setattr(auth_accounts, "_generate_code", lambda: "008877")
    monkeypatch.setattr(
        google_auth.id_token,
        "verify_oauth2_token",
        lambda token, req, audience=None: {
            "iss": "https://accounts.google.com",
            "aud": "test-client.apps.googleusercontent.com",
            "sub": "google-first-sub-777",
            "email": "gfirst@example.com",
            "email_verified": True,
            "name": "Google First",
        },
    )

    client = TestClient(main.app)
    me = client.post("/api/v1/auth/google", json={"credential": "google-first-jwt-token-12345"}).json()
    hdr = {"X-CSRF-Token": me["csrf_token"]}
    uid = me["id"]

    # Google-only signup must report has_email_password=False
    methods1 = client.get("/api/v1/account/methods").json()
    assert methods1["google_connected"] is True
    assert methods1["has_email_password"] is False

    # Connect Telegram -> still has_email_password=False
    tg_info = client.post("/api/v1/account/link/telegram", headers=hdr).json()
    ok_reply = _bot_send(callback=f"tglink:ok:{tg_info['token']}", user=7771)
    assert "telegram connected" in ok_reply.await_args.args[0].lower()
    methods2 = client.get("/api/v1/account/methods").json()
    assert methods2["telegram_connected"] is True
    assert methods2["has_email_password"] is False

    # Add email & password via normal 6-digit verification -> preserves user_id, Google & Telegram
    st = client.post(
        "/api/v1/account/link/email/start",
        json={"email": "gfirst@example.com", "password": PASSWORD},
        headers=hdr,
    ).json()
    ver = client.post(
        "/api/v1/account/link/email/verify",
        json={"attempt_token": st["attempt_token"], "code": "008877"},
        headers=hdr,
    )
    assert ver.status_code == 200
    methods3 = ver.json()
    assert methods3["has_email_password"] is True
    assert methods3["google_connected"] is True
    assert methods3["telegram_connected"] is True

    # Future email+password login opens the exact same account
    c2 = TestClient(main.app)
    relogin = c2.post("/api/v1/auth/login", json={"username": "gfirst@example.com", "password": PASSWORD})
    assert relogin.status_code == 200 and relogin.json()["id"] == uid

    # Disabling EMAIL_AUTH_ENABLED blocks email+password login while preserving username+password login
    monkeypatch.setenv("EMAIL_AUTH_ENABLED", "false")
    assert c2.post("/api/v1/auth/login", json={"username": "gfirst@example.com", "password": PASSWORD}).status_code == 401
    assert c2.post("/api/v1/auth/login", json={"username": "tg_alice", "password": PASSWORD}).status_code == 200


def test_claim_due_reminders_skips_null_telegram_users_and_keeps_dashboard_notifications(env):
    from app import bot_reminders
    from app.models import BookmarkReminder

    now = bot_reminders.utcnow()
    with env() as db:
        # Dashboard-only user (telegram_id=None) with a due reminder
        dash_user = User(telegram_id=None, email="dashonly@example.com", email_verified_at=now, first_name="Dash")
        db.add(dash_user)
        db.flush()
        b_dash, _ = service.create_bookmark(db, dash_user.id, "https://example.org/dash-due", title="Dash Due")
        db.add(
            BookmarkReminder(
                user_id=dash_user.id, bookmark_id=b_dash["id"], remind_at=now - timedelta(minutes=2), status="scheduled"
            )
        )
        # Telegram user (telegram_id=501) with a due reminder
        tg_user = db.scalar(select(User).where(User.telegram_id == 501))
        b_tg, _ = service.create_bookmark(db, tg_user.id, "https://example.org/tg-due", title="TG Due")
        db.add(
            BookmarkReminder(
                user_id=tg_user.id, bookmark_id=b_tg["id"], remind_at=now - timedelta(minutes=1), status="scheduled"
            )
        )
        db.commit()

        # Worker claim with limit=1 skips telegram_id=None and claims the Telegram user's reminder!
        claimed = bot_reminders.claim_due_reminders(db, now_utc=now, limit=1)
        assert len(claimed) == 1
        assert claimed[0]["telegram_id"] == 501
        assert claimed[0]["title"] == "TG Due"

        # Dashboard due notifications still work for the dashboard-only user
        due_dash = bot_reminders.list_due_notifications(db, dash_user.id, now_utc=now)
        assert len(due_dash) == 1 and due_dash[0]["title"] == "Dash Due"
