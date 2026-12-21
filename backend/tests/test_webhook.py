import hmac
from unittest.mock import AsyncMock

from app import bot
from app.main import app
from fastapi.testclient import TestClient
from telegram import Bot, User


def test_telegram_webhook(monkeypatch):
    token = "123:fake"
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", token)
    monkeypatch.setattr(Bot, "get_me", AsyncMock(return_value=User(123, "Bot", True)))
    handle = AsyncMock()
    monkeypatch.setattr(bot, "handle", handle)
    payload = {
        "update_id": 1,
        "message": {"message_id": 2, "date": 1, "chat": {"id": 7, "type": "private"}, "text": "/help"},
    }
    path = "/telegram/webhook"
    headers = {
        "X-Telegram-Bot-Api-Secret-Token": hmac.digest(
            token.encode(), b"smart-bookmark-webhook-v1", "sha256"
        ).hex()
    }
    with TestClient(app) as client:
        assert client.post(path, json=payload).status_code == 403
        handle.assert_not_called()
        assert client.post(path, json=payload, headers=headers).status_code == 200
        handle.assert_awaited_once()
        assert handle.await_args.args[0].message.text == "/help"
        monkeypatch.delenv("TELEGRAM_BOT_TOKEN")
        assert client.post(path, json=payload, headers=headers).status_code == 403
