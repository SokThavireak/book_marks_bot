"""Standalone periodic worker for dispatching due Telegram bookmark reminders in webhook deployments.

Usage:
    PYTHONPATH=backend python -m app.reminder_worker
    PYTHONPATH=backend python -m app.reminder_worker --once
"""

import argparse
import asyncio
import logging
import os

from dotenv import load_dotenv
from telegram import Bot

from . import bot_reminders
from .db import SessionLocal


async def run_once(token: str) -> int:
    async with Bot(token) as client:
        return await bot_reminders.dispatch_due_reminders(client, SessionLocal)


async def run_forever(token: str, interval: float):
    log = logging.getLogger(__name__)
    async with Bot(token) as client:
        while True:
            try:
                sent = await bot_reminders.dispatch_due_reminders(client, SessionLocal)
                if sent:
                    log.info("Dispatched %d due reminder(s).", sent)
            except Exception as exc:  # noqa: BLE001 - keep credentials out of logs
                log.warning("Reminder sweep failed (%s)", type(exc).__name__)
            await asyncio.sleep(interval)


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description="Dispatch due Smart Bookmark Telegram reminders.")
    parser.add_argument("--once", action="store_true", help="Run a single sweep and exit.")
    args = parser.parse_args()

    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN before starting the reminder worker.")
    interval = max(2.0, float(os.getenv("REMINDER_POLL_SECONDS", "15")))
    try:
        if args.once:
            sent = asyncio.run(run_once(token))
            print(f"Dispatched {sent} reminder(s).", flush=True)
        else:
            print(f"Reminder worker running (every {interval:g}s)...", flush=True)
            asyncio.run(run_forever(token, interval))
    except KeyboardInterrupt:
        print("Reminder worker stopped.")


if __name__ == "__main__":
    main()
