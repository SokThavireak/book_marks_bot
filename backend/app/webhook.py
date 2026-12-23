"""Authenticated Telegram delivery for the hosted FastAPI container."""
import hmac
import logging
import os
from types import SimpleNamespace

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from telegram import Bot, Update

from . import bot, bot_reminders

router = APIRouter()
state = {}


def webhook_secret(token):
    return hmac.digest(token.encode(), b"smart-bookmark-webhook-v1", "sha256").hex()


async def refresh_menu():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if token:
        try:
            async with Bot(token) as client:
                await bot.refresh_login_prompts(client)
                await bot_reminders.dispatch_due_reminders(client, bot.SessionLocal)
        except Exception as exc:  # noqa: BLE001 - keep bot credentials out of logs
            logging.getLogger(__name__).warning("Menu refresh failed (%s)", type(exc).__name__)


class Reviews:
    def __init__(self):
        self.jobs = []

    def create_task(self, job):
        self.jobs.append(job)

    async def finish(self, client):
        try:
            for job in self.jobs:
                try:
                    await job
                except Exception as exc:  # noqa: BLE001 - keep bot credentials out of logs
                    logging.getLogger(__name__).warning("Video review failed (%s)", type(exc).__name__)
        finally:
            await client.shutdown()


@router.post("/telegram/webhook", include_in_schema=False)
async def telegram_webhook(request: Request, background: BackgroundTasks):
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    supplied = request.headers.get("x-telegram-bot-api-secret-token", "")
    if not token or not hmac.compare_digest(supplied.encode(), webhook_secret(token).encode()):
        raise HTTPException(403)
    data = await request.json()
    client = Bot(token)
    reviews = Reviews()
    try:
        await client.initialize()
        update = Update.de_json(data, client)
        message = update.message
        if update.callback_query or (message and (message.text or message.caption)):
            context = SimpleNamespace(bot=client, bot_data=state, application=reviews)
            await bot.handle(update, context)
    except Exception as exc:  # noqa: BLE001 - keep bot credentials out of logs
        await reviews.finish(client)
        logging.getLogger(__name__).error("Telegram webhook failed (%s)", type(exc).__name__)
        raise HTTPException(503) from None
    background.add_task(reviews.finish, client)
    return {"ok": True}
