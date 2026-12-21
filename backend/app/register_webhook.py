"""Register one trusted production origin after deploying the webhook."""

import os
import sys
from urllib.parse import urlsplit

import httpx

from .webhook import webhook_secret


def register(origin):
    parts = urlsplit(origin)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username
        or parts.path.strip("/")
        or parts.query
        or parts.fragment
    ):
        raise SystemExit("Provide the trusted production HTTPS origin only.")
    url = origin.rstrip("/") + "/telegram/webhook"
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    secret = webhook_secret(token)
    api = f"https://api.telegram.org/bot{token}/"
    with httpx.Client(timeout=30) as client:
        probe = {"update_id": 0}
        if client.post(url, json=probe).status_code != 403:
            raise SystemExit("Expected the deployed webhook to reject unsigned requests.")
        headers = {"X-Telegram-Bot-Api-Secret-Token": secret}
        if client.post(url, json=probe, headers=headers).status_code != 200:
            raise SystemExit("The deployed webhook failed its signed check.")
        result = client.post(
            api + "setWebhook",
            json={
                "url": url,
                "secret_token": secret,
                "allowed_updates": ["message", "callback_query"],
                "max_connections": 1,
                "drop_pending_updates": False,
            },
        ).json()
        if not result.get("ok"):
            raise SystemExit("Telegram rejected the webhook.")
        info = client.get(api + "getWebhookInfo").json()["result"]
        if info["url"] != url:
            raise SystemExit("Unexpected webhook URL.")
        print("Registered", url, "pending", info["pending_update_count"])


if __name__ == "__main__":
    try:
        register(sys.argv[1])
    except Exception as exc:  # noqa: BLE001 - keep bot credentials out of logs
        raise SystemExit(f"Registration failed ({type(exc).__name__}).") from None
