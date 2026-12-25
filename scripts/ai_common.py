"""Helpers shared by the AI assistant scripts."""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import send_telegram_message


def notify_admin(text: str) -> bool:
    """Send a private message to the admin chat, split to fit Telegram limits."""
    chat_id = (os.environ.get("TELEGRAM_CHAT_ID") or "").strip()
    if not chat_id:
        return False
    results = [send_telegram_message(chat_id, text[i : i + 3800]) for i in range(0, len(text), 3800)]
    return bool(results) and all(results)
