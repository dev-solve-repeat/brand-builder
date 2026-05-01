"""
Telegram Bot notifications — sends messages to owner's phone.
Free. Works from India. Instant delivery.

Setup (5 min):
1. Telegram → search @BotFather → /newbot → get token
2. Message your bot → visit https://api.telegram.org/bot{TOKEN}/getUpdates → get chat_id
3. Add TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID to .env
"""

import os
import requests
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")


def notify(message: str) -> bool:
    """Send a message to owner via Telegram. Returns True if sent successfully."""
    if not BOT_TOKEN or not CHAT_ID:
        print(f"[Telegram] Not configured — message skipped:\n{message}")
        return False

    try:
        r = requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            json={"chat_id": CHAT_ID, "text": message, "parse_mode": "Markdown"},
            timeout=10,
        )
        return r.ok
    except Exception as e:
        print(f"[Telegram] Failed to send: {e}")
        return False
