"""A1 (Email OTP signup/login), A2 (Google GIS sign-in & conflict linking), and A3 (Account linking)."""

import hashlib
import hmac
import os
import re
import secrets
from datetime import timedelta

from sqlalchemy import delete, inspect, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from . import auth, email_sender, google_auth
from .models import (
    Bookmark,
    BookmarkReminder,
    Category,
    EmailVerification,
    GoogleLinkChallenge,
    LoginCredential,
    ShareLink,
    Tag,
    TelegramLinkToken,
    User,
)

CODE_TTL_MINUTES = 30
RESEND_COOLDOWN_SECONDS = 60
MAX_CODE_ATTEMPTS = 5
MAX_TOTAL_ATTEMPTS = 15
MAX_TOTAL_SENDS = 5
LINK_TOKEN_TTL_MINUTES = 10

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_CODE_RE = re.compile(r"^[0-9]{6}$")


def schema_ready(db: Session) -> bool:
    """Return True only when migration 0013 tables and columns are present in the database."""
    try:
        inspector = inspect(db.get_bind())
        tables = set(inspector.get_table_names())
        required_tables = {"email_verifications", "google_link_challenges", "telegram_link_tokens"}
        if not required_tables.issubset(tables):
            return False
        user_cols = {c["name"] for c in inspector.get_columns("users")}
        required_cols = {"email", "email_verified_at", "email_password_salt", "email_password_hash", "google_sub"}
        return required_cols.issubset(user_cols)
    except SQLAlchemyError:
        return False


def _email_sender_configured() -> bool:
    sender = (os.getenv("EMAIL_FROM") or "").strip()
    resend_key = (os.getenv("RESEND_API_KEY") or "").strip()
    smtp_host = (os.getenv("SMTP_HOST") or "").strip()
    return bool(sender and (resend_key or smtp_host))


def _code_secret_configured() -> bool:
    return len((os.getenv("AUTH_CODE_SECRET") or "").strip()) >= 16


def email_auth_enabled(db: Session | None = None) -> bool:
    enabled = (
        (os.getenv("EMAIL_AUTH_ENABLED") or "false").strip().lower() in {"true", "1", "yes"}
        and _code_secret_configured()
        and _email_sender_configured()
    )
    if not enabled:
        return False
    return True if db is None else schema_ready(db)


def google_auth_enabled(db: Session | None = None) -> bool:
    enabled = (
        (os.getenv("GOOGLE_AUTH_ENABLED") or "false").strip().lower() in {"true", "1", "yes"}
        and bool(google_auth.google_client_id())
    )
    if not enabled:
        return False
    return True if db is None else schema_ready(db)


def require_email_auth_enabled(db: Session) -> None:
    if not email_auth_enabled(db):
        raise AuthFlowError(503, "Email sign-in is not enabled on this server.")


def require_google_auth_enabled(db: Session) -> None:
    if not google_auth_enabled(db):
        raise AuthFlowError(503, "Google sign-in is not enabled on this server.")


class AuthFlowError(ValueError):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


class GoogleLinkRequiredError(AuthFlowError):
    def __init__(self, *, link_token: str, masked_email: str, has_password: bool, has_telegram: bool):
        super().__init__(
            409,
            "An account with this email already exists. Sign in to that account to confirm linking Google.",
        )
        self.link_token = link_token
        self.masked_email = masked_email
        self.has_password = has_password
        self.has_telegram = has_telegram


def normalize_email(raw: str) -> str:
    value = (raw or "").strip().lower()
    if not value or len(value) > 254 or not _EMAIL_RE.fullmatch(value):
        raise AuthFlowError(422, "Enter a valid email address.")
    return value


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    if not domain:
        return "***"
    if len(local) <= 1:
        masked_local = "*"
    elif len(local) == 2:
        masked_local = local[0] + "*"
    else:
        masked_local = local[0] + "***" + local[-1]
    return f"{masked_local}@{domain}"


def _code_hmac_key() -> bytes:
    secret = (os.getenv("AUTH_CODE_SECRET") or "").strip()
    if len(secret) < 16:
        raise AuthFlowError(503, "Email verification secret is not configured.")
    return hashlib.sha256(f"smart-bookmark/email-code:{secret}".encode()).digest()


def _code_digest(attempt_token_hash: str, code_salt: bytes, email: str, purpose: str, code: str) -> str:
    msg = b"|".join(
        (
            attempt_token_hash.encode("ascii"),
            code_salt,
            email.encode("utf-8"),
            purpose.encode("ascii"),
            code.encode("ascii"),
        )
    )
    return hmac.new(_code_hmac_key(), msg, hashlib.sha256).hexdigest()


def _generate_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _cooldown_remaining(ver: EmailVerification, current) -> int:
    if ver.delivery_failed:
        return 0
    elapsed = (current - ver.last_sent_at).total_seconds()
    return max(0, int(RESEND_COOLDOWN_SECONDS - elapsed))


# ---- A1 & A3: Email verification (signup & link_email) ----


def start_email_verification(
    db: Session,
    *,
    email: str,
    password: str | None = None,
    purpose: str = "signup",
    user_id: int | None = None,
) -> dict:
    clean_email = normalize_email(email)
    if purpose == "signup":
        if not password or len(password) < 12 or len(password) > 128:
            raise AuthFlowError(422, "Use a password between 12 and 128 characters.")
        if db.scalar(select(User.id).where(User.email == clean_email)) is not None:
            raise AuthFlowError(409, "An account with this email already exists. Sign in instead.")
        p_salt = secrets.token_bytes(16)
        p_hash = auth.password_hash(password, p_salt)
    elif purpose == "link_email":
        if user_id is None:
            raise AuthFlowError(401, "Sign in to link an email address.")
        existing_owner = db.scalar(select(User.id).where(User.email == clean_email))
        if existing_owner is not None and existing_owner != user_id:
            raise AuthFlowError(409, "That email address is already linked to another account.")
        if not password or len(password) < 12 or len(password) > 128:
            raise AuthFlowError(422, "Set a password between 12 and 128 characters for email sign-in.")
        p_salt = secrets.token_bytes(16)
        p_hash = auth.password_hash(password, p_salt)
    else:
        raise AuthFlowError(400, "Unsupported verification purpose.")

    current = auth.now()
    attempt_token = secrets.token_urlsafe(24)
    attempt_hash = auth.digest(attempt_token)
    code = _generate_code()
    c_salt = secrets.token_bytes(16)
    c_digest = _code_digest(attempt_hash, c_salt, clean_email, purpose, code)

    ver = EmailVerification(
        attempt_token_hash=attempt_hash,
        purpose=purpose,
        user_id=user_id,
        email=clean_email,
        code_salt=c_salt,
        code_digest=c_digest,
        password_salt=p_salt,
        password_hash=p_hash,
        expires_at=current + timedelta(minutes=CODE_TTL_MINUTES),
        last_sent_at=current,
        send_count=1,
        code_attempts=0,
        total_attempts=0,
        delivery_failed=False,
    )
    db.add(ver)
    db.flush()

    delivery_failed = False
    detail = None
    try:
        email_sender.send_verification_code(clean_email, code, purpose=purpose)
    except email_sender.EmailDeliveryError as exc:
        ver.delivery_failed = True
        delivery_failed = True
        detail = str(exc)
    db.commit()
    return {
        "attempt_token": attempt_token,
        "masked_email": mask_email(clean_email),
        "delivery_failed": delivery_failed,
        "detail": detail,
        "cooldown_seconds": 0 if delivery_failed else RESEND_COOLDOWN_SECONDS,
        "expires_in_minutes": CODE_TTL_MINUTES,
    }


def _load_pending_verification(
    db: Session, attempt_token: str, *, purpose: str, user_id: int | None = None
) -> EmailVerification:
    ver = db.scalar(
        select(EmailVerification).where(
            EmailVerification.attempt_token_hash == auth.digest(attempt_token),
            EmailVerification.purpose == purpose,
        )
    )
    if ver is None or ver.completed_at is not None:
        raise AuthFlowError(400, "This verification session has expired or was already completed. Start again.")
    if purpose == "link_email" and ver.user_id != user_id:
        raise AuthFlowError(403, "This verification session belongs to a different account.")
    return ver


def resend_email_verification(
    db: Session, *, attempt_token: str, purpose: str = "signup", user_id: int | None = None
) -> dict:
    ver = _load_pending_verification(db, attempt_token, purpose=purpose, user_id=user_id)
    current = auth.now()
    if ver.total_attempts >= MAX_TOTAL_ATTEMPTS:
        raise AuthFlowError(429, "Too many incorrect attempts. Please start a new verification.")
    if ver.send_count >= MAX_TOTAL_SENDS:
        raise AuthFlowError(429, "Maximum resend limit reached. Please start again later.")
    wait = _cooldown_remaining(ver, current)
    if wait > 0:
        raise AuthFlowError(429, f"Please wait {wait} seconds before requesting another code.")

    code = _generate_code()
    new_salt = secrets.token_bytes(16)
    new_digest = _code_digest(ver.attempt_token_hash, new_salt, ver.email, purpose, code)
    ver.send_count += 1
    ver.last_sent_at = current

    delivery_failed = False
    detail = None
    try:
        email_sender.send_verification_code(ver.email, code, purpose=purpose)
    except email_sender.EmailDeliveryError as exc:
        ver.delivery_failed = True
        delivery_failed = True
        detail = str(exc)
    else:
        # Successful resend invalidates the old code and resets per-code attempt counter.
        ver.code_salt = new_salt
        ver.code_digest = new_digest
        ver.code_attempts = 0
        ver.expires_at = current + timedelta(minutes=CODE_TTL_MINUTES)
        ver.delivery_failed = False

    db.commit()
    return {
        "attempt_token": attempt_token,
        "masked_email": mask_email(ver.email),
        "delivery_failed": delivery_failed,
        "detail": detail,
        "cooldown_seconds": 0 if delivery_failed else RESEND_COOLDOWN_SECONDS,
        "expires_in_minutes": CODE_TTL_MINUTES,
    }


def change_email_verification(
    db: Session, *, attempt_token: str, new_email: str, purpose: str = "signup", user_id: int | None = None
) -> dict:
    ver = _load_pending_verification(db, attempt_token, purpose=purpose, user_id=user_id)
    clean_email = normalize_email(new_email)
    existing_owner = db.scalar(select(User.id).where(User.email == clean_email))
    if purpose == "signup" and existing_owner is not None:
        raise AuthFlowError(409, "An account with this email already exists. Sign in instead.")
    if purpose == "link_email" and existing_owner is not None and existing_owner != user_id:
        raise AuthFlowError(409, "That email address is already linked to another account.")
    if ver.total_attempts >= MAX_TOTAL_ATTEMPTS:
        raise AuthFlowError(429, "Too many incorrect attempts. Please start a new verification.")
    if ver.send_count >= MAX_TOTAL_SENDS:
        raise AuthFlowError(429, "Maximum send limit reached. Please start again later.")

    current = auth.now()
    wait = _cooldown_remaining(ver, current)
    if wait > 0:
        raise AuthFlowError(429, f"Please wait {wait} seconds before requesting another code.")
    code = _generate_code()
    new_salt = secrets.token_bytes(16)
    new_digest = _code_digest(ver.attempt_token_hash, new_salt, clean_email, purpose, code)
    ver.email = clean_email
    ver.code_salt = new_salt
    ver.code_digest = new_digest
    ver.code_attempts = 0
    ver.expires_at = current + timedelta(minutes=CODE_TTL_MINUTES)
    ver.last_sent_at = current
    ver.send_count += 1

    delivery_failed = False
    detail = None
    try:
        email_sender.send_verification_code(clean_email, code, purpose=purpose)
    except email_sender.EmailDeliveryError as exc:
        ver.delivery_failed = True
        delivery_failed = True
        detail = str(exc)
    else:
        ver.delivery_failed = False

    db.commit()
    return {
        "attempt_token": attempt_token,
        "masked_email": mask_email(clean_email),
        "delivery_failed": delivery_failed,
        "detail": detail,
        "cooldown_seconds": 0 if delivery_failed else RESEND_COOLDOWN_SECONDS,
        "expires_in_minutes": CODE_TTL_MINUTES,
    }


def verify_email_code(
    db: Session, *, attempt_token: str, code: str, purpose: str = "signup", user_id: int | None = None
) -> tuple[int, str | None]:
    """Verify a 6-digit code atomically. Returns (user_id, session_token_or_None)."""
    cleaned_code = (code or "").strip()
    if not _CODE_RE.fullmatch(cleaned_code):
        raise AuthFlowError(422, "Enter the 6-digit verification code.")
    ver = _load_pending_verification(db, attempt_token, purpose=purpose, user_id=user_id)
    current = auth.now()
    if ver.delivery_failed:
        raise AuthFlowError(400, "The verification email was not delivered yet. Tap Retry sending code first.")
    if ver.expires_at <= current:
        raise AuthFlowError(400, "This verification code has expired. Request a new code.")
    if ver.total_attempts >= MAX_TOTAL_ATTEMPTS:
        raise AuthFlowError(429, "Too many incorrect attempts. Please start a new signup.")
    if ver.code_attempts >= MAX_CODE_ATTEMPTS:
        raise AuthFlowError(429, "Too many incorrect attempts for this code. Request a new code.")

    expected = _code_digest(ver.attempt_token_hash, ver.code_salt, ver.email, purpose, cleaned_code)
    if not hmac.compare_digest(expected, ver.code_digest):
        ver.code_attempts += 1
        ver.total_attempts += 1
        remaining = max(0, MAX_CODE_ATTEMPTS - ver.code_attempts)
        db.commit()
        if remaining == 0:
            raise AuthFlowError(429, "Incorrect code. Too many attempts for this code — request a new code.")
        raise AuthFlowError(400, f"Incorrect verification code. {remaining} attempt(s) left for this code.")

    # Atomic single-use claim so simultaneous requests can only succeed once.
    claimed_id = db.scalar(
        update(EmailVerification)
        .where(
            EmailVerification.id == ver.id,
            EmailVerification.completed_at.is_(None),
            EmailVerification.code_digest == ver.code_digest,
            EmailVerification.expires_at > current,
        )
        .values(completed_at=current)
        .returning(EmailVerification.id)
    )
    if claimed_id is None:
        db.rollback()
        raise AuthFlowError(409, "This verification code has already been used.")

    if purpose == "signup":
        first_name = ver.email.split("@", 1)[0][:60] or "User"
        new_user = User(
            telegram_id=None,
            email=ver.email,
            email_verified_at=current,
            email_password_salt=ver.password_salt,
            email_password_hash=ver.password_hash,
            first_name=first_name,
            bot_signed_out=False,
        )
        db.add(new_user)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            raise AuthFlowError(409, "An account with this email already exists. Sign in instead.") from None
        return new_user.id, auth.create_session(db, new_user.id)

    # purpose == "link_email": preserve existing user_id, legacy LoginCredential, and all data!
    target = db.get(User, user_id)
    if target is None:
        db.rollback()
        raise AuthFlowError(404, "Account not found.")
    target.email = ver.email
    target.email_verified_at = current
    if ver.password_salt and ver.password_hash:
        target.email_password_salt = ver.password_salt
        target.email_password_hash = ver.password_hash
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AuthFlowError(409, "That email address is already linked to another account.") from None
    return target.id, None


# ---- A2: Continue with Google & explicit conflict linking ----


def authenticate_google(db: Session, credential: str) -> tuple[int, str]:
    try:
        identity = google_auth.verify_google_id_token(credential)
    except google_auth.GoogleAuthError as exc:
        raise AuthFlowError(401, str(exc)) from None

    current = auth.now()
    # 1. Returning Google user by stable subject ID
    existing_google = db.scalar(select(User).where(User.google_sub == identity.sub))
    if existing_google is not None:
        if existing_google.google_email != identity.email:
            existing_google.google_email = identity.email
        return existing_google.id, auth.create_session(db, existing_google.id)

    # 2. Email already belongs to another sign-in method -> require explicit authenticated confirmation
    existing_email = db.scalar(select(User).where(User.email == identity.email))
    if existing_email is not None:
        raw_token = secrets.token_urlsafe(24)
        db.execute(delete(GoogleLinkChallenge).where(GoogleLinkChallenge.expires_at <= current))
        db.add(
            GoogleLinkChallenge(
                token_hash=auth.digest(raw_token),
                target_user_id=existing_email.id,
                google_sub=identity.sub,
                google_email=identity.email,
                expires_at=current + timedelta(minutes=LINK_TOKEN_TTL_MINUTES),
            )
        )
        db.commit()
        has_password = bool(
            (existing_email.email_password_hash is not None)
            or (db.get(LoginCredential, existing_email.id) is not None)
        )
        has_telegram = bool(existing_email.telegram_id and existing_email.telegram_id > 0)
        raise GoogleLinkRequiredError(
            link_token=raw_token,
            masked_email=mask_email(identity.email),
            has_password=has_password,
            has_telegram=has_telegram,
        )

    # 3. First Google sign-in -> create account atomically
    new_user = User(
        telegram_id=None,
        email=identity.email,
        email_verified_at=current,
        google_sub=identity.sub,
        google_email=identity.email,
        first_name=identity.name or identity.email.split("@", 1)[0][:60],
        bot_signed_out=False,
    )
    db.add(new_user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        winner = db.scalar(select(User).where(User.google_sub == identity.sub))
        if winner is not None:
            return winner.id, auth.create_session(db, winner.id)
        raise AuthFlowError(409, "An account with this email already exists. Sign in to link Google.") from None
    return new_user.id, auth.create_session(db, new_user.id)


def confirm_google_link(
    db: Session, *, link_token: str, password: str | None = None, session_user_id: int | None = None
) -> tuple[int, str]:
    current = auth.now()
    challenge = db.scalar(
        select(GoogleLinkChallenge).where(
            GoogleLinkChallenge.token_hash == auth.digest(link_token),
            GoogleLinkChallenge.used_at.is_(None),
            GoogleLinkChallenge.expires_at > current,
        )
    )
    if challenge is None:
        raise AuthFlowError(400, "This Google link confirmation has expired. Try Continue with Google again.")

    authorized = session_user_id is not None and session_user_id == challenge.target_user_id
    if not authorized:
        if not password:
            raise AuthFlowError(401, "Sign in with your existing account password to confirm linking Google.")
        target_user = db.get(User, challenge.target_user_id)
        cred = db.get(LoginCredential, challenge.target_user_id)
        email_ok = bool(
            target_user
            and target_user.email_password_salt
            and target_user.email_password_hash
            and hmac.compare_digest(
                auth.password_hash(password, target_user.email_password_salt),
                target_user.email_password_hash,
            )
        )
        legacy_ok = bool(
            cred
            and hmac.compare_digest(auth.password_hash(password, cred.salt), cred.password_hash)
        )
        if not (email_ok or legacy_ok):
            raise AuthFlowError(401, "Incorrect password for the existing account.")

    claimed = db.scalar(
        update(GoogleLinkChallenge)
        .where(GoogleLinkChallenge.id == challenge.id, GoogleLinkChallenge.used_at.is_(None))
        .values(used_at=current)
        .returning(GoogleLinkChallenge.id)
    )
    if claimed is None:
        db.rollback()
        raise AuthFlowError(409, "This confirmation was already used.")

    other = db.scalar(select(User.id).where(User.google_sub == challenge.google_sub))
    if other is not None and other != challenge.target_user_id:
        db.rollback()
        raise AuthFlowError(409, "This Google account is already linked to another Smart Bookmark account.")

    other_email = db.scalar(select(User.id).where(User.email == challenge.google_email))
    if other_email is not None and other_email != challenge.target_user_id:
        db.rollback()
        raise AuthFlowError(409, "That Google email already belongs to another Smart Bookmark account.")

    target = db.get(User, challenge.target_user_id)
    if target.google_sub and target.google_sub != challenge.google_sub:
        db.rollback()
        raise AuthFlowError(409, "This account is already linked to a different Google account.")
    target.google_sub = challenge.google_sub
    target.google_email = challenge.google_email
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise AuthFlowError(409, "This Google account is already linked to another Smart Bookmark account.") from None
    return target.id, auth.create_session(db, target.id)


def link_google_to_user(db: Session, *, user_id: int, credential: str) -> dict:
    try:
        identity = google_auth.verify_google_id_token(credential)
    except google_auth.GoogleAuthError as exc:
        raise AuthFlowError(401, str(exc)) from None

    other = db.scalar(select(User.id).where(User.google_sub == identity.sub))
    if other is not None and other != user_id:
        raise AuthFlowError(409, "This Google account is already linked to another Smart Bookmark account.")

    other_email = db.scalar(select(User.id).where(User.email == identity.email))
    if other_email is not None and other_email != user_id:
        raise AuthFlowError(409, "That Google email already belongs to another Smart Bookmark account.")

    user = db.get(User, user_id)
    if user is None:
        raise AuthFlowError(404, "Account not found.")
    if user.google_sub and user.google_sub != identity.sub:
        raise AuthFlowError(409, "This account is already linked to a different Google account.")
    user.google_sub = identity.sub
    user.google_email = identity.email
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AuthFlowError(409, "This Google account is already linked to another Smart Bookmark account.") from None
    return {"google_email": user.google_email}


# ---- A3: Sign-in methods summary & Telegram linking ----


def account_methods(db: Session, user_id: int) -> dict:
    user = db.get(User, user_id)
    cred = db.get(LoginCredential, user_id)
    has_email_password = bool(
        user
        and user.email
        and user.email_verified_at is not None
        and user.email_password_salt is not None
        and user.email_password_hash is not None
    )
    return {
        "email": user.email if user else None,
        "email_verified": bool(user and user.email_verified_at is not None),
        "has_email_password": has_email_password,
        "has_password": bool(cred is not None or has_email_password),
        "username": cred.username if cred else None,
        "google_connected": bool(user and user.google_sub),
        "google_email": user.google_email if user else None,
        "telegram_connected": bool(user and user.telegram_id and user.telegram_id > 0),
        "telegram_username": user.username if (user and user.telegram_id and user.telegram_id > 0) else None,
    }


def issue_telegram_link_token(db: Session, user_id: int, *, bot_username: str) -> dict:
    user = db.get(User, user_id)
    if user is None:
        raise AuthFlowError(404, "Account not found.")
    if user.telegram_id and user.telegram_id > 0:
        raise AuthFlowError(409, "A Telegram account is already connected to this Smart Bookmark account.")
    current = auth.now()
    db.execute(delete(TelegramLinkToken).where(TelegramLinkToken.expires_at <= current))
    raw_token = secrets.token_urlsafe(18)
    expires_at = current + timedelta(minutes=LINK_TOKEN_TTL_MINUTES)
    db.add(
        TelegramLinkToken(
            user_id=user_id,
            token_hash=auth.digest(raw_token),
            expires_at=expires_at,
        )
    )
    db.commit()
    clean_bot = bot_username.lstrip("@").strip() or "ThavireakBookmarkBot"
    return {
        "token": raw_token,
        "expires_in_minutes": LINK_TOKEN_TTL_MINUTES,
        "bot_link": f"https://t.me/{clean_bot}?start=link_{raw_token}",
        "bot_command": f"/link {raw_token}",
    }


def _user_has_data(db: Session, uid: int) -> bool:
    user = db.get(User, uid)
    if user is None:
        return False
    if user.email or user.google_sub or db.get(LoginCredential, uid) is not None:
        return True
    for model in (Bookmark, Category, Tag, BookmarkReminder, ShareLink):
        if db.scalar(select(model.id).where(model.user_id == uid).limit(1)) is not None:
            return True
    return False


def confirm_telegram_link(
    db: Session, *, raw_token: str, telegram_id: int, username: str | None = None, first_name: str | None = None
) -> tuple[bool, str]:
    """Attach telegram_id to the dashboard user that issued raw_token. Preserves both accounts on conflict."""
    current = auth.now()
    token_row = db.scalar(
        select(TelegramLinkToken).where(
            TelegramLinkToken.token_hash == auth.digest(raw_token.strip()),
            TelegramLinkToken.used_at.is_(None),
            TelegramLinkToken.expires_at > current,
        )
    )
    if token_row is None:
        return False, "This Telegram link request has expired or was already used. Generate a fresh link in Settings → Sign-in methods."

    target = db.get(User, token_row.user_id)
    if target is None:
        return False, "Target account is no longer available."
    if target.telegram_id == telegram_id:
        token_row.used_at = current
        db.commit()
        return True, "✅ Your Telegram account is already connected to this Smart Bookmark account."
    if target.telegram_id and target.telegram_id > 0:
        return False, "That Smart Bookmark account is already connected to a different Telegram account."

    existing_tg = db.scalar(select(User).where(User.telegram_id == telegram_id))
    if existing_tg is not None and existing_tg.id != target.id:
        if _user_has_data(db, existing_tg.id):
            # Preserve both accounts and explain the conflict clearly!
            return (
                False,
                (
                    "⚠️ This Telegram account already belongs to another Smart Bookmark account. "
                    "Both accounts were preserved with no data changed. Sign in to that Telegram account "
                    "and add your email or Google account under Settings → Sign-in methods instead."
                ),
            )
        # Empty placeholder row created only by opening the bot; remove before attaching.
        db.delete(existing_tg)
        db.flush()

    claimed = db.scalar(
        update(TelegramLinkToken)
        .where(TelegramLinkToken.id == token_row.id, TelegramLinkToken.used_at.is_(None))
        .values(used_at=current)
        .returning(TelegramLinkToken.id)
    )
    if claimed is None:
        db.rollback()
        return False, "This Telegram link request was already used."

    target.telegram_id = telegram_id
    target.bot_signed_out = False
    if username and not target.username:
        target.username = username
    if first_name and not target.first_name:
        target.first_name = first_name
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return (
            False,
            "⚠️ This Telegram account is already connected to another Smart Bookmark account. Both accounts were preserved.",
        )
    return True, "✅ Telegram connected! Your dashboard bookmarks and Telegram bot now share the same account."
