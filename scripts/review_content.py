"""Approve or reject generated content from the human review queue."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUEUE_PATH = ROOT / "data" / "review_queue.json"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load_queue() -> dict:
    if not QUEUE_PATH.exists():
        return {"version": 1, "items": []}
    return json.loads(QUEUE_PATH.read_text(encoding="utf-8"))


def save_queue(data: dict) -> None:
    QUEUE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def update_item(item_id: str, status: str, note: str = "") -> int:
    queue = load_queue()
    for item in queue.get("items", []):
        if item.get("id") == item_id:
            item["status"] = status
            item["review_note"] = note
            item["reviewed_at"] = utc_now_iso()
            save_queue(queue)
            print(f"[review] {item_id}: {status}")
            return 0
    print(f"[review] Item not found: {item_id}")
    return 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["approve", "reject"])
    parser.add_argument("item_id")
    parser.add_argument("--note", default="")
    args = parser.parse_args()
    return update_item(args.item_id, "approved" if args.action == "approve" else "rejected", args.note)


if __name__ == "__main__":
    raise SystemExit(main())
