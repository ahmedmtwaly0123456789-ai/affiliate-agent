"""Publish only content explicitly approved by a human reviewer."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import load_catalog, load_posts, regenerate_feeds, save_posts, send_telegram_message, post_webhook_json
from safety_controls import claim_publish, finish_publish

ROOT = Path(__file__).resolve().parent.parent
QUEUE_PATH = ROOT / "data" / "review_queue.json"


def publish_record(record: dict) -> None:
    text = str(record.get("text") or "")
    allowed, key, reason = claim_publish(text, "approved", str(record.get("product_id") or ""))
    if not allowed:
        print(f"[review] Publish guard blocked: {reason}")
        return
    channel_id = (os.environ.get("TELEGRAM_CHANNEL_ID") or "").strip()
    if channel_id and send_telegram_message(channel_id, text):
        record.setdefault("channels", []).append("telegram_channel")
    webhook_url = (os.environ.get("AUTO_POST_WEBHOOK_URL") or "").strip()
    if webhook_url and post_webhook_json(webhook_url, record):
        record.setdefault("channels", []).append("webhook")
    discord_url = (os.environ.get("DISCORD_WEBHOOK_URL") or "").strip()
    if discord_url and post_webhook_json(discord_url, {"content": text[:1950]}):
        record.setdefault("channels", []).append("discord")
    finish_publish(key, "published", str(record.get("id") or ""))


def main() -> int:
    if not QUEUE_PATH.exists():
        print("[review] No review queue.")
        return 0
    queue = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
    approved = [item for item in queue.get("items", []) if item.get("status") == "approved"]
    if not approved:
        print("[review] No approved content.")
        return 0
    catalog = load_catalog()
    posts_data = load_posts()
    existing = posts_data.get("posts", [])
    for item in approved:
        record = item.get("post_record")
        if not record:
            continue
        publish_record(record)
        existing = [record, *existing]
        item["status"] = "published"
    posts_data["posts"] = existing[:50]
    save_posts(posts_data)
    regenerate_feeds(catalog, posts_data)
    QUEUE_PATH.write_text(json.dumps(queue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[review] Published {len(approved)} approved item(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
