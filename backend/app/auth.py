"""Telegram login capabilities and server-side sessions."""

import hashlib
import hmac
import os
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import LoginCredential, LoginToken, User, UserSession
from .url_parser import normalize_url


def now():
    return datetime.now(UTC).replace(tzinfo=None)


def digest(raw: str):
    return hashlib.sha256(raw.encode()).hexdigest()


def csrf(raw: str):
    return hmac.new(raw.encode(), b"smart-bookmark/session-csrf", hashlib.sha256).hexdigest()


def secure_cookie():
    return os.getenv("COOKIE_SECURE", "false").lower() in {"true", "yes", "1"}


def mini_app_url():
    configured = os.getenv("TELEGRAM_MINI_APP_URL", "")
    try:
        url, host = normalize_url(configured)
    except ValueError:
        return None
    if url.startswith("https://") and host != "localhost" and "#" not in url:
        return url
    return None


class CredentialConflict(ValueError):
    pass


def password_hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=3, maxmem=64 * 1024**2, dklen=32)


def issue_token(db: Session, user_id: int) -> str:
    raw = secrets.token_urlsafe(32)
    current = now()
    db.execute(delete(LoginToken).where(LoginToken.expires_at <= current))
    db.add(
        LoginToken(user_id=user_id, token_hash=digest(raw), expires_at=current + timedelta(minutes=5))
    )
    db.commit()
    return raw


def claim_token(db: Session, token: str, eligible_users):
    current = now()
    return db.scalar(
        update(LoginToken)
        .where(
            LoginToken.token_hash == digest(token),
            LoginToken.used_at.is_(None),
            LoginToken.expires_at > current,
            LoginToken.user_id.in_(eligible_users),
        )
        .values(used_at=current)
        .returning(LoginToken.user_id)
    )


def exchange(db: Session, token: str):
    # The local demo CLI issues capabilities for its isolated sample account.
    claimed = claim_token(db, token, select(User.id).where(User.telegram_id == -1))
    if claimed is None:
        db.rollback()
        return None
    return claimed, create_session(db, claimed)


def set_up_password(db: Session, token: str, username: str, password: str):
    salt = secrets.token_bytes(16)
    hashed = password_hash(password, salt)
    eligible = (
        select(User.id)
        .outerjoin(LoginCredential, LoginCredential.user_id == User.id)
        .where(User.telegram_id > 0, LoginCredential.user_id.is_(None))
    )
    user_id = claim_token(db, token, eligible)
    if user_id is None:
        db.rollback()
        return None
    db.add(LoginCredential(user_id=user_id, username=username.lower(), salt=salt, password_hash=hashed))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise CredentialConflict from None
    return user_id, create_session(db, user_id, replace_existing=True)


def login_with_password(db: Session, username: str, password: str):
    account = db.scalar(select(LoginCredential).where(LoginCredential.username == username.lower()))
    candidate = password_hash(password, account.salt if account else bytes(16))
    expected = account.password_hash if account else bytes(32)
    if not hmac.compare_digest(candidate, expected) or account is None:
        return None
    return account.user_id, create_session(db, account.user_id)


def create_session(db: Session, user_id: int, *, replace_existing: bool = False) -> str:
    current = now()
    raw = secrets.token_urlsafe(32)
    # Serialize session creation and revocation on this account row.
    db.execute(update(User).where(User.id == user_id, User.telegram_id > 0).values(bot_signed_out=False))
    if replace_existing:
        db.execute(delete(UserSession).where(UserSession.user_id == user_id))
    db.execute(delete(UserSession).where(UserSession.expires_at <= current))
    db.add(UserSession(user_id=user_id, token_hash=digest(raw), expires_at=current + timedelta(days=14)))
    db.commit()
    return raw


def sign_out_account(db: Session, user_id: int):
    db.execute(delete(LoginToken).where(LoginToken.user_id == user_id, LoginToken.used_at.is_(None)))
    db.execute(update(User).where(User.id == user_id).values(bot_signed_out=True))
    db.execute(delete(UserSession).where(UserSession.user_id == user_id))
    db.commit()


def session_for(db: Session, raw: str):
    return db.scalar(
        select(UserSession)
        .join(User, User.id == UserSession.user_id)
        .outerjoin(LoginCredential, LoginCredential.user_id == User.id)
        .where(
            UserSession.token_hash == digest(raw),
            UserSession.expires_at > now(),
            or_(
                User.telegram_id == -1,
                User.bot_signed_out.is_(False) & LoginCredential.user_id.is_not(None),
            ),
        )
    )
