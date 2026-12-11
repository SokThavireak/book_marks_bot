"""Build dashboard links for the Telegram bot."""

import os
from urllib.parse import urlencode, urlsplit

from telegram import InlineKeyboardButton, WebAppInfo

from .url_parser import normalize_url

DASHBOARD_BUTTON = "🔗 Open dashboard"


def dashboard_target():
    configured = os.getenv("DASHBOARD_URL", "").strip().removeprefix("DASHBOARD_URL=").strip()
    if len(configured) >= 2 and configured[0] in ('"', "'") and configured[-1] == configured[0]:
        configured = configured[1:-1].strip()

    production_host = os.getenv("VERCEL_PROJECT_PRODUCTION_URL", "").strip()
    if production_host:
        try:
            address, host = normalize_url(configured)
        except ValueError:
            pass
        else:
            if host not in {"localhost", "127.0.0.1", "::1"}:
                return urlsplit(address)
        configured = f"https://{production_host}"

    address, _ = normalize_url(configured or "http://localhost:8000")
    return urlsplit(address)


def dashboard_link(url, *, login=False, setup_token=None):
    if login and not url.path.rstrip("/").endswith("/login"):
        url = url._replace(path=url.path.rstrip("/") + "/login")
    params = {"token": setup_token, "setup": "1"} if setup_token is not None else {}
    if url.hostname == "localhost":
        # Telegram URL buttons accept the numeric loopback address as a host.
        address = f"127.0.0.1:{url.port}" if url.port else "127.0.0.1"
        url = url._replace(netloc=address)
        params["return_to_localhost"] = "1"
    return url._replace(fragment=urlencode(params)).geturl()


def telegram_dashboard_url(url):
    path = url.path.rstrip("/").removesuffix("/login")
    if not path.endswith("/telegram"):
        path += "/telegram"
    return url._replace(path=path, fragment="").geturl()


def dashboard_button(target=None):
    try:
        target = target if target is not None else dashboard_target()
    except ValueError:
        return InlineKeyboardButton(DASHBOARD_BUTTON, callback_data="web")
    if target.scheme == "https" and target.hostname not in {"localhost", "127.0.0.1", "::1"}:
        return InlineKeyboardButton(DASHBOARD_BUTTON, web_app=WebAppInfo(telegram_dashboard_url(target)))
    return InlineKeyboardButton(DASHBOARD_BUTTON, url=dashboard_link(target))
