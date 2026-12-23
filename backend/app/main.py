import os
from collections import OrderedDict
from datetime import UTC, datetime, timedelta
from hmac import compare_digest
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi import Path as PathParam
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from . import (
    auth,
    auth_accounts,
    bot_reminders,
    bot_share,
    google_auth,
    page_metadata,
    schemas,
    service,
    video_reader,
    video_review,
    webhook,
)
from .db import SessionLocal
from .models import LoginCredential, User

app = FastAPI(title="Smart Bookmark")
api = APIRouter(prefix="/api/v1")
COOKIE = "bookmark_session"
EMBEDDED_COOKIE = "__Host-bookmark_embedded_session"
TELEGRAM_PAGE = "/telegram"
ItemId = Annotated[int, PathParam(gt=0, le=schemas.MAX_ID)]


def database():
    with SessionLocal() as db:
        yield db


DB = Annotated[Session, Depends(database)]


@app.exception_handler(service.ServiceError)
async def service_error(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=exc.status_code)


@app.exception_handler(auth_accounts.GoogleLinkRequiredError)
async def google_link_required_error(request, exc):
    return JSONResponse(
        {
            "detail": str(exc),
            "link_required": True,
            "link_token": exc.link_token,
            "masked_email": exc.masked_email,
            "has_password": exc.has_password,
            "has_telegram": exc.has_telegram,
        },
        status_code=exc.status_code,
    )


@app.exception_handler(auth_accounts.AuthFlowError)
async def auth_flow_error(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Do not echo request inputs, which may include login tokens or private URLs.
    field = ".".join(str(key) for key in exc.errors()[0]["loc"])
    return JSONResponse({"detail": f"Invalid value for {field}."}, status_code=422)


# Per-process request budget for the single-worker MVP. Bound memory for inactive clients.
budgets = OrderedDict()
budget_lock = Lock()


def limited(key, limit):
    with budget_lock:
        current = monotonic()
        started, count = budgets.get(key, (current, 0))
        if current - started >= 60:
            started, count = current, 0
        budgets[key] = started, count + 1
        budgets.move_to_end(key)
        if len(budgets) > 8192:
            budgets.popitem(last=False)
        return count >= limit


@app.middleware("http")
async def protect_requests(request: Request, call_next):
    if request.url.path.startswith("/api/"):
        peer = request.client.host if request.client else "local"
        login = request.url.path.startswith(
            (
                "/api/v1/auth/exchange",
                "/api/v1/auth/login",
                "/api/v1/auth/setup",
                "/api/v1/auth/email/",
                "/api/v1/auth/google",
            )
        )
        if limited((peer, login), 30 if login else 360):
            return JSONResponse(
                {"detail": "Please try again in a minute."},
                status_code=429,
                headers={"Retry-After": "60", "Cache-Control": "no-store"},
            )
    response = await call_next(request)
    if (request.method == 'POST' and request.url.path.startswith('/api/v1/auth/')
            and response.status_code < 300 and os.getenv('VERCEL_ENV') == 'production'):
        from starlette.background import BackgroundTask
        response.background = BackgroundTask(webhook.refresh_menu)
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.path == TELEGRAM_PAGE:
        response.headers["Content-Security-Policy"] = "frame-ancestors https://web.telegram.org"
    else:
        response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def session_cookie_name(request: Request):
    return EMBEDDED_COOKIE if request.headers.get("X-Bookmark-Embedded") == "1" else COOKIE


def identity(request: Request, db: DB):
    raw = request.cookies.get(session_cookie_name(request), "")
    session = auth.session_for(db, raw) if 0 < len(raw) < 128 else None
    if session is None:
        raise HTTPException(401, "Sign in to your dashboard.")
    expected_user = request.headers.get("X-Bookmark-User")
    if expected_user is not None and expected_user != str(session.user_id):
        raise HTTPException(401, "The active account changed. Sign in again.")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        provided = request.headers.get("X-CSRF-Token", "")
        if not provided.isascii() or not compare_digest(auth.csrf(raw), provided):
            raise HTTPException(403, "Refresh the dashboard and try again.")
    return session


Current = Annotated[object, Depends(identity)]


def profile(db, user_id, raw):
    user = db.get(User, user_id)
    credential = db.get(LoginCredential, user_id)
    return {
        "id": user.id,
        "first_name": user.first_name,
        "username": (credential.username if credential else None) or user.username or user.email,
        "email": user.email,
        "timezone": user.timezone,
        "csrf_token": auth.csrf(raw),
    }


@api.get("/auth/config")
def auth_config(db: DB):
    g_enabled = auth_accounts.google_auth_enabled(db)
    bot_username = (
        os.getenv("TELEGRAM_BOT_USERNAME")
        or os.getenv("VITE_TELEGRAM_BOT_USERNAME")
        or "ThavireakBookmarkBot"
    ).lstrip("@").strip() or "ThavireakBookmarkBot"
    return {
        "email_auth_enabled": auth_accounts.email_auth_enabled(db),
        "google_auth_enabled": g_enabled,
        "google_client_id": google_auth.google_client_id() if g_enabled else None,
        "bot_username": bot_username,
    }


@api.post("/auth/email/start")
def email_signup_start(payload: schemas.EmailSignupStart, request: Request, db: DB):
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Open the dashboard directly.")
    auth_accounts.require_email_auth_enabled(db)
    return auth_accounts.start_email_verification(
        db, email=payload.email, password=payload.password, purpose="signup"
    )


@api.post("/auth/email/resend")
def email_signup_resend(payload: schemas.EmailAttemptToken, request: Request, db: DB):
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Open the dashboard directly.")
    auth_accounts.require_email_auth_enabled(db)
    return auth_accounts.resend_email_verification(
        db, attempt_token=payload.attempt_token, purpose="signup"
    )


@api.post("/auth/email/change")
def email_signup_change(payload: schemas.EmailChangeRequest, request: Request, db: DB):
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Open the dashboard directly.")
    auth_accounts.require_email_auth_enabled(db)
    return auth_accounts.change_email_verification(
        db, attempt_token=payload.attempt_token, new_email=payload.email, purpose="signup"
    )


@api.post("/auth/email/verify")
def email_signup_verify(payload: schemas.EmailVerifyRequest, request: Request, response: Response, db: DB):
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Open the dashboard directly.")
    auth_accounts.require_email_auth_enabled(db)
    user_id, raw = auth_accounts.verify_email_code(
        db, attempt_token=payload.attempt_token, code=payload.code, purpose="signup"
    )
    return sign_in(request, response, db, user_id, raw)


@api.post("/auth/google")
def google_sign_in(payload: schemas.GoogleCredentialRequest, request: Request, response: Response, db: DB):
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Open the dashboard directly.")
    auth_accounts.require_google_auth_enabled(db)
    user_id, raw = auth_accounts.authenticate_google(db, payload.credential)
    return sign_in(request, response, db, user_id, raw)


@api.post("/auth/google/confirm-link")
def google_confirm_link(
    payload: schemas.GoogleConfirmLinkRequest, request: Request, response: Response, db: DB
):
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Open the dashboard directly.")
    auth_accounts.require_google_auth_enabled(db)
    session_user_id = None
    raw_cookie = request.cookies.get(session_cookie_name(request), "")
    if 0 < len(raw_cookie) < 128:
        sess = auth.session_for(db, raw_cookie)
        if sess is not None:
            provided = request.headers.get("X-CSRF-Token", "")
            if provided.isascii() and compare_digest(auth.csrf(raw_cookie), provided):
                session_user_id = sess.user_id
    user_id, raw = auth_accounts.confirm_google_link(
        db, link_token=payload.link_token, password=payload.password, session_user_id=session_user_id
    )
    return sign_in(request, response, db, user_id, raw)


@api.post("/auth/exchange")
def exchange(payload: schemas.Token, request: Request, response: Response, db: DB):
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Open the dashboard link directly.")
    claimed = auth.exchange(db, payload.token)
    if claimed is None:
        raise HTTPException(401, "This login link has expired or has already been used.")
    user_id, raw = claimed
    return sign_in(request, response, db, user_id, raw)


@api.post("/auth/setup")
def password_setup(payload: schemas.PasswordSetup, request: Request, response: Response, db: DB):
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Open the dashboard directly.")
    try:
        claimed = auth.set_up_password(db, payload.token, payload.username, payload.password)
    except auth.CredentialConflict:
        raise HTTPException(409, "That username is unavailable. Choose another username.") from None
    if claimed is None:
        raise HTTPException(401, "This setup link is unavailable. Send /create_account to your Telegram bot for a fresh link.")
    user_id, raw = claimed
    return sign_in(request, response, db, user_id, raw)


@api.post("/auth/login")
def password_login(payload: schemas.PasswordLogin, request: Request, response: Response, db: DB):
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Open the dashboard directly.")
    claimed = auth.login_with_password(db, payload.username, payload.password)
    if claimed is None:
        raise HTTPException(401, "The username or password is incorrect.")
    user_id, raw = claimed
    return sign_in(request, response, db, user_id, raw)


@api.post("/auth/telegram")
def telegram_login(payload: schemas.TelegramAuth, request: Request, response: Response, db: DB):
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Open the dashboard directly.")
    claimed = auth.login_with_telegram_webapp(
        db, payload.init_data, os.getenv("TELEGRAM_BOT_TOKEN", "")
    )
    if claimed is None:
        raise HTTPException(401, "Sign in to the Telegram bot first or use your password.")
    user_id, raw = claimed
    return sign_in(request, response, db, user_id, raw)


def set_session_cookie(request, response, raw, max_age):
    name = session_cookie_name(request)
    embedded = name == EMBEDDED_COOKIE
    response.set_cookie(
        name,
        raw,
        max_age=max_age,
        httponly=True,
        secure=embedded or auth.secure_cookie(),
        samesite="none" if embedded else "lax",
        path="/",
    )
    if embedded:
        # The production Python version predates SimpleCookie's Partitioned attribute.
        header, cookie = response.raw_headers[-1]
        response.raw_headers[-1] = header, cookie + b"; Partitioned"


def sign_in(request, response, db, user_id, raw):
    set_session_cookie(request, response, raw, 14 * 86400)
    return profile(db, user_id, raw)


@api.get("/auth/me")
def me(request: Request, db: DB, session: Current):
    return profile(db, session.user_id, request.cookies[session_cookie_name(request)])


@api.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: DB, session: Current):
    user = db.get(User, session.user_id)
    if user and user.telegram_id is not None and user.telegram_id > 0:
        auth.sign_out_account(db, user.id)
    else:
        db.delete(session)
        db.commit()
    set_session_cookie(request, response, "", 0)


@api.get("/account/methods")
def get_account_methods(db: DB, session: Current):
    return auth_accounts.account_methods(db, session.user_id)


@api.post("/account/link/email/start")
def link_email_start(payload: schemas.EmailLinkStart, db: DB, session: Current):
    auth_accounts.require_email_auth_enabled(db)
    return auth_accounts.start_email_verification(
        db, email=payload.email, password=payload.password, purpose="link_email", user_id=session.user_id
    )


@api.post("/account/link/email/resend")
def link_email_resend(payload: schemas.EmailAttemptToken, db: DB, session: Current):
    auth_accounts.require_email_auth_enabled(db)
    return auth_accounts.resend_email_verification(
        db, attempt_token=payload.attempt_token, purpose="link_email", user_id=session.user_id
    )


@api.post("/account/link/email/change")
def link_email_change(payload: schemas.EmailChangeRequest, db: DB, session: Current):
    auth_accounts.require_email_auth_enabled(db)
    return auth_accounts.change_email_verification(
        db, attempt_token=payload.attempt_token, new_email=payload.email, purpose="link_email", user_id=session.user_id
    )


@api.post("/account/link/email/verify")
def link_email_verify(payload: schemas.EmailVerifyRequest, db: DB, session: Current):
    auth_accounts.require_email_auth_enabled(db)
    auth_accounts.verify_email_code(
        db, attempt_token=payload.attempt_token, code=payload.code, purpose="link_email", user_id=session.user_id
    )
    return auth_accounts.account_methods(db, session.user_id)


@api.post("/account/link/google")
def link_google(payload: schemas.GoogleCredentialRequest, db: DB, session: Current):
    auth_accounts.require_google_auth_enabled(db)
    auth_accounts.link_google_to_user(db, user_id=session.user_id, credential=payload.credential)
    return auth_accounts.account_methods(db, session.user_id)


@api.post("/account/link/telegram")
def link_telegram_start(db: DB, session: Current):
    bot_username = (
        os.getenv("TELEGRAM_BOT_USERNAME")
        or os.getenv("VITE_TELEGRAM_BOT_USERNAME")
        or "ThavireakBookmarkBot"
    )
    return auth_accounts.issue_telegram_link_token(db, session.user_id, bot_username=bot_username)


@api.get("/search")
@api.get("/bookmarks")
def bookmarks(
    db: DB,
    session: Current,
    q: str = Query("", max_length=512),
    category_id: int | None = Query(None, ge=0, le=schemas.MAX_ID),
    tag_id: int | None = Query(None, gt=0, le=schemas.MAX_ID),
    favorite: bool | None = None,
    sort: Literal["newest", "oldest", "title"] = "newest",
    page: int = Query(1, ge=1, le=10000000),
    page_size: int = Query(24, ge=1, le=100),
    recent: bool = False,
    source: str | None = Query(None, min_length=1, max_length=255),
    source_root: bool = False,
):
    items, total = service.list_bookmarks(
        db,
        session.user_id,
        q=q,
        category_id=category_id or None,
        uncategorized=category_id == 0,
        tag_id=tag_id,
        favorite=favorite,
        sort=sort,
        offset=(page - 1) * page_size,
        limit=page_size,
        recent=recent,
        source=source,
        source_root=source_root,
    )
    return {"items": items, "total": total}


@api.post("/bookmarks", status_code=201)
def add_bookmark(payload: schemas.BookmarkCreate, db: DB, session: Current):
    item, created = service.create_bookmark(
        db, session.user_id, read_page_title=True, **payload.model_dump(exclude_unset=True)
    )
    if not created:
        raise HTTPException(409, "This link is already in your bookmarks.")
    return item


@api.post("/bookmarks/batch")
def add_bookmarks_batch(payload: schemas.BatchBookmarkCreate, db: DB, session: Current):
    from . import url_parser

    raw_urls = []
    for match in url_parser.URL_CANDIDATE.finditer(payload.text):
        url = match.group().rstrip(".,;:!?'")
        for opening, closing in (("(", ")"), ("[", "]"), ("{", "}")):
            while url.endswith(closing) and url.count(closing) > url.count(opening):
                url = url[:-1]
        raw_urls.append(url)
    share_links = []
    seen_tokens = set()
    # Also detect standalone bare-domain share URLs on individual lines.
    for line in payload.text.splitlines():
        is_share, tok = bot_share.extract_share_token_from_text(line)
        if is_share and tok and tok not in seen_tokens:
            seen_tokens.add(tok)
            share_links.append({"url": f"/share#{tok}", "token": tok})

    candidates = {}
    failed = []
    seen_overflow = set()
    for url in raw_urls:
        if bot_share.is_share_wrapper_url(url):
            tok = bot_share.extract_share_token(url)
            if tok and tok not in seen_tokens:
                seen_tokens.add(tok)
                share_links.append({"url": f"/share#{tok}", "token": tok})
            continue
        try:
            normalized, _ = service.normalize_url(url)
        except ValueError as exc:
            failed.append({"url": url[:200], "reason": str(exc)})
            continue
        if normalized in candidates:
            continue
        if len(candidates) >= 20:
            if normalized not in seen_overflow:
                seen_overflow.add(normalized)
                failed.append(
                    {
                        "url": url[:200],
                        "reason": "Batch limit of 20 distinct links reached. Retry in another batch.",
                    }
                )
            continue
        candidates[normalized] = url

    saved = []
    existing = []
    for url in candidates.values():
        try:
            item, created = service.create_bookmark(
                db,
                session.user_id,
                url,
                category_id=payload.category_id,
                read_page_title=False,
            )
        except service.ServiceError as exc:
            db.rollback()
            failed.append({"url": url[:200], "reason": str(exc)})
        else:
            if created:
                saved.append(item)
            else:
                existing.append(item)
    return {
        "saved": saved,
        "existing": existing,
        "failed": failed,
        "share_links": share_links,
        "counts": {
            "saved": len(saved),
            "existing": len(existing),
            "failed": len(failed),
            "share_links": len(share_links),
        },
    }


@api.get("/bookmarks/{item_id}")
def bookmark(item_id: ItemId, db: DB, session: Current):
    return service.get_bookmark(db, session.user_id, item_id)


@api.get("/bookmarks/{item_id}/preview")
def bookmark_preview(item_id: ItemId, db: DB, session: Current):
    url = service.get_bookmark(db, session.user_id, item_id)["url"]
    db.commit()
    try:
        return {"url": video_reader.resolve_preview(url)}
    except video_reader.VideoUnavailable:
        raise HTTPException(
            404, "A public preview is unavailable. Open the original video to watch."
        ) from None


@api.get("/bookmarks/{item_id}/preview/clip")
def bookmark_preview_clip(item_id: ItemId, db: DB, session: Current):
    item = service.get_bookmark(db, session.user_id, item_id)
    db.commit()
    if item["domain"] not in {"facebook.com", "www.facebook.com", "m.facebook.com", "web.facebook.com"}:
        raise HTTPException(404, "No video preview is available for this bookmark.")
    try:
        clip = video_reader.preview_clip(item["url"])
    except video_reader.VideoUnavailable:
        raise HTTPException(404, "A public preview is unavailable.") from None
    return Response(content=clip, media_type="video/mp4")


@api.get("/bookmarks/{item_id}/page-preview")
def bookmark_page_preview(item_id: ItemId, db: DB, session: Current):
    item = service.get_bookmark(db, session.user_id, item_id)
    db.commit()
    page, image = page_metadata.website_preview(item["url"])
    return {
        "title": page.title or item["title"],
        "description": page.description or item["description"] or "",
        "image": image,
    }


@api.patch("/bookmarks/{item_id}")
def edit_bookmark(item_id: ItemId, payload: schemas.BookmarkPatch, db: DB, session: Current):
    return service.update_bookmark(
        db, session.user_id, item_id, **payload.model_dump(exclude_unset=True)
    )


@api.delete("/bookmarks/{item_id}", status_code=204)
def remove_bookmark(item_id: ItemId, db: DB, session: Current):
    service.delete_bookmark(db, session.user_id, item_id)


@api.get("/sources")
def sources(db: DB, session: Current):
    return service.list_sources(db, session.user_id)


@api.get("/categories")
def categories(db: DB, session: Current):
    return service.list_categories(db, session.user_id)


@api.post("/categories", status_code=201)
def add_category(payload: schemas.CategoryCreate, db: DB, session: Current):
    return service.create_category(db, session.user_id, **payload.model_dump(exclude_unset=True))


@api.patch("/categories/{item_id}")
def edit_category(item_id: ItemId, payload: schemas.CategoryPatch, db: DB, session: Current):
    return service.update_category(
        db, session.user_id, item_id, **payload.model_dump(exclude_unset=True)
    )


@api.delete("/categories/{item_id}", status_code=204)
def remove_category(item_id: ItemId, db: DB, session: Current):
    service.delete_category(db, session.user_id, item_id)


@api.get("/tags")
def tags(db: DB, session: Current):
    return service.list_tags(db, session.user_id)


@api.post("/tags", status_code=201)
def add_tag(payload: schemas.TagCreate, db: DB, session: Current):
    return service.create_tag(db, session.user_id, name=payload.name)


@api.delete("/tags/{item_id}", status_code=204)
def remove_tag(item_id: ItemId, db: DB, session: Current):
    service.delete_tag(db, session.user_id, item_id)


@api.get("/suggestions")
def suggestions(db: DB, session: Current, url: str = Query(min_length=1, max_length=2048)):
    return service.suggest_categories(db, session.user_id, url)


@api.get("/stats")
def stats(db: DB, session: Current):
    return service.stats(db, session.user_id)


@api.get("/notifications/reminders")
def reminder_notifications(db: DB, session: Current):
    return {"items": bot_reminders.list_due_notifications(db, session.user_id)}


@api.patch("/account/timezone")
def update_timezone(payload: schemas.TimezoneUpdate, db: DB, session: Current):
    parsed = bot_reminders.parse_timezone(payload.timezone)
    if parsed is None:
        raise HTTPException(422, "Invalid timezone. Example: Asia/Phnom_Penh or UTC+7.")
    user = db.get(User, session.user_id)
    user.timezone = parsed[0]
    db.commit()
    return {"timezone": user.timezone}


@api.get("/reminders")
def list_reminders(db: DB, session: Current):
    user = db.get(User, session.user_id)
    return {
        "timezone": user.timezone if user else None,
        "items": bot_reminders.list_upcoming_reminders(db, session.user_id),
    }


@api.post("/reminders/preview")
def preview_reminder(payload: schemas.ReminderPreviewRequest, db: DB, session: Current):
    user = db.get(User, session.user_id)
    raw_tz = payload.timezone or (user.timezone if user else None)
    if not raw_tz:
        raise HTTPException(422, "Set your timezone first.")
    parsed = bot_reminders.parse_timezone(raw_tz)
    if parsed is None:
        raise HTTPException(422, "Invalid timezone. Example: Asia/Phnom_Penh or UTC+7.")
    tz_name = parsed[0]
    is_ambiguous = False
    offset_label = None
    if payload.mode in {"1h", "tm"}:
        target_utc = bot_reminders.compute_remind_at(payload.mode, tz_name)
    elif payload.mode == "countdown":
        values = {
            "y": payload.years,
            "m": payload.months,
            "d": payload.days,
            "h": payload.hours,
            "n": payload.minutes,
        }
        try:
            target_utc = bot_reminders.compute_custom_remind_at(values, tz_name)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
    else:
        if None in (payload.year, payload.month, payload.day, payload.hour, payload.minute):
            raise HTTPException(422, "Choose year, month, day, hour, and minute.")
        target_utc, local_dt, is_ambiguous, err = bot_reminders.resolve_local_datetime(
            payload.year,
            payload.month,
            payload.day,
            payload.hour,
            payload.minute,
            tz_name,
            fold=payload.fold,
        )
        if err is not None:
            raise HTTPException(422, err)
        if is_ambiguous and local_dt is not None:
            offset_label = f"{local_dt.tzname() or ''} ({bot_reminders._format_utc_offset(local_dt)})".strip()
    epoch = int(target_utc.replace(tzinfo=UTC).timestamp())
    return {
        "remind_at": target_utc.replace(tzinfo=UTC).isoformat(),
        "epoch": epoch,
        "local_time": bot_reminders.format_local_time(target_utc, tz_name),
        "timezone": tz_name,
        "is_ambiguous": is_ambiguous,
        "offset_label": offset_label,
    }


@api.post("/reminders", status_code=201)
def schedule_reminder(payload: schemas.ReminderScheduleRequest, db: DB, session: Current):
    remind_at = datetime.fromtimestamp(payload.epoch, UTC).replace(tzinfo=None)
    current = bot_reminders.utcnow()
    if remind_at <= current:
        raise HTTPException(422, "That reminder time has already passed. Choose a future time.")
    if remind_at - current > timedelta(days=bot_reminders.MAX_TOTAL_DAYS):
        raise HTTPException(422, "Reminder cannot be more than 10 years in the future.")
    row = bot_reminders.schedule_reminder(db, session.user_id, payload.bookmark_id, remind_at)
    user = db.get(User, session.user_id)
    tz_name = (user.timezone if user else None) or "UTC"
    return {
        "id": row.id,
        "bookmark_id": row.bookmark_id,
        "remind_at": row.remind_at.replace(tzinfo=UTC).isoformat(),
        "local_time": bot_reminders.format_local_time(row.remind_at, tz_name),
        "status": row.status,
    }


@api.delete("/reminders/{item_id}", status_code=204)
def delete_reminder(item_id: ItemId, db: DB, session: Current):
    service.get_bookmark(db, session.user_id, item_id)
    bot_reminders.cancel_reminder(db, session.user_id, item_id)


@api.post("/shares/preview")
def preview_share(payload: schemas.SharePreviewRequest, db: DB, session: Current):
    return bot_share.preview_dashboard_share(
        db, session.user_id, payload.bookmark_ids, include_notes=payload.include_notes
    )


@api.post("/shares", status_code=201)
def create_share(payload: schemas.ShareCreateRequest, db: DB, session: Current):
    created = bot_share.create_dashboard_share(
        db,
        session.user_id,
        payload.bookmark_ids,
        include_notes=payload.include_notes,
        preview_hash=payload.preview_hash,
    )
    if created is None:
        raise HTTPException(
            409,
            "Some selected bookmarks changed or disappeared. Review the updated preview and confirm again.",
        )
    return created


@api.get("/shares")
def list_shares(db: DB, session: Current):
    return {"items": bot_share.list_user_share_links(db, session.user_id)}


@api.post("/shares/{item_id}/revoke", status_code=204)
def revoke_share(item_id: ItemId, db: DB, session: Current):
    if not bot_share.revoke_user_share_link(db, session.user_id, item_id):
        raise HTTPException(404, "Shared link not found.")


@api.post("/shares/import")
def import_share(payload: schemas.ShareImportRequest, db: DB, session: Current):
    result = bot_share.import_shared_bookmarks(
        db, session.user_id, payload.token, index=payload.index
    )
    if result is None:
        raise HTTPException(404, "This shared link is unavailable or has expired.")
    return result


@api.get("/topics")
def pending_topics(db: DB, session: Current):
    return {"items": video_review.list_pending_reviews(db, session.user_id)}


@api.post("/topics/{token}/accept")
def accept_topic(
    token: Annotated[str, PathParam(min_length=8, max_length=64)],
    payload: schemas.TopicAcceptRequest,
    db: DB,
    session: Current,
):
    folder = video_review.accept_video_review(
        db, session.user_id, token, category_id=payload.category_id
    )
    return {"folder": folder}


@api.post("/topics/{token}/skip", status_code=204)
def skip_topic(
    token: Annotated[str, PathParam(min_length=8, max_length=64)],
    db: DB,
    session: Current,
):
    video_review.dismiss_video_review(db, session.user_id, token)


@api.post("/shares/lookup")
def lookup_share(payload: schemas.ShareLookup, db: DB):
    found = bot_share.lookup_share_by_token(db, payload.token)
    if found is None:
        raise HTTPException(404, "This shared link is unavailable or has expired.")
    bot_username = (
        os.getenv("TELEGRAM_BOT_USERNAME")
        or os.getenv("VITE_TELEGRAM_BOT_USERNAME")
        or "ThavireakBookmarkBot"
    ).lstrip("@").strip() or "ThavireakBookmarkBot"
    return {
        "items": found["items"],
        "expires_at": found["expires_at"],
        "bot_username": bot_username,
    }


@app.get("/health")
def health(db: DB):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


app.include_router(api)
app.include_router(webhook.router)
assets = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if assets.is_dir():

    @app.get(TELEGRAM_PAGE, include_in_schema=False)
    @app.get("/login", include_in_schema=False)
    @app.get("/share", include_in_schema=False)
    def dashboard_page():
        return FileResponse(assets / "index.html")

    app.mount("/", StaticFiles(directory=assets, html=True), name="dashboard")
