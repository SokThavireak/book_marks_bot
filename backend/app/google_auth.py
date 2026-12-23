"""Google Identity Services (GIS) ID token verification using google-auth."""

import os
from dataclasses import dataclass

from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

VALID_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}


class GoogleAuthError(ValueError):
    """Raised when a Google ID token is missing, invalid, expired, or unverified."""


@dataclass(frozen=True)
class GoogleIdentity:
    sub: str
    email: str
    name: str | None


def google_client_id() -> str | None:
    value = (os.getenv("GOOGLE_CLIENT_ID") or "").strip()
    return value or None


def verify_google_id_token(credential: str) -> GoogleIdentity:
    """Validate a Google ID token's signature, audience, issuer, expiry, and verified email."""
    client_id = google_client_id()
    if not client_id:
        raise GoogleAuthError("Google sign-in is not configured on this server.")
    token = (credential or "").strip()
    if not token:
        raise GoogleAuthError("Missing Google credential.")
    try:
        claims = id_token.verify_oauth2_token(
            token,
            google_requests.Request(),
            audience=client_id,
        )
    except Exception:  # noqa: BLE001 - google-auth raises ValueError/GoogleAuthError/TransportError
        raise GoogleAuthError("Google sign-in could not be verified. Please try again.") from None

    if claims.get("iss") not in VALID_ISSUERS:
        raise GoogleAuthError("Google token issuer is invalid.")
    if claims.get("aud") != client_id:
        raise GoogleAuthError("Google token audience does not match this application.")
    if claims.get("email_verified") is not True:
        raise GoogleAuthError("Your Google account email must be verified to sign in.")

    sub = str(claims.get("sub") or "").strip()
    email = str(claims.get("email") or "").strip().lower()
    if not sub or not email or "@" not in email:
        raise GoogleAuthError("Google account details are incomplete.")

    name = str(claims.get("name") or "").strip() or None
    return GoogleIdentity(sub=sub, email=email, name=name[:255] if name else None)
