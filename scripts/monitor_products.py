"""Weekly check of the official product pages listed in data/topics.json."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ai_common import notify_admin
from common import ROOT
from draft_article import SLUG_RE, TOPICS_PATH, page_text

SNAPSHOT_PATH = ROOT / "data" / "product_snapshots.json"
PRICE_RE = re.compile(r"(?:[$€£]\s?\d+(?:[.,]\d{2})?|\d+(?:[.,]\d{2})?\s?(?:€|USD|EUR))")


def extract_prices(text: str) -> list[str]:
    return sorted({re.sub(r"\s", "", m) for m in PRICE_RE.findall(text)})


def compare(old: dict | None, new: dict) -> str | None:
    if not new["reachable"]:
        return "الصفحة لا تفتح"
    if old and old.get("reachable") and old.get("prices") != new["prices"]:
        return f"تغيرت الأسعار الظاهرة: {old.get('prices')} ← {new['prices']}"
    return None


def main() -> None:
    topics = json.loads(TOPICS_PATH.read_text(encoding="utf-8")).get("topics", [])
    old = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8")) if SNAPSHOT_PATH.exists() else {}
    new: dict[str, dict] = {}
    alerts = []
    changed: list[str] = []
    for topic in topics:
        url = str(topic.get("source_url") or "")
        if not url.startswith("https://"):
            continue
        try:
            snap = {"reachable": True, "prices": extract_prices(page_text(url))}
        except Exception as exc:
            print(f"[monitor] {url}: {exc}")
            snap = {"reachable": False, "prices": []}
        problem = compare(old.get(url), snap)
        if problem:
            if snap["reachable"]:
                changed.append(str(topic.get("slug")))
            alerts.append(f"• {topic.get('slug')}: {problem}\n{url}")
        # keep the last good prices while a page is down
        new[url] = snap if snap["reachable"] else {**snap, "prices": old.get(url, {}).get("prices", [])}
    SNAPSHOT_PATH.write_text(json.dumps(new, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if alerts:
        notify_admin("⚠️ راجع صفحات المنتجات:\n\n" + "\n\n".join(alerts))
    if changed and os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
            out.write(f"changed={' '.join(s for s in changed if SLUG_RE.match(s))}\n")
    print(f"[monitor] Checked {len(new)} pages, {len(alerts)} alerts.")


if __name__ == "__main__":
    main()
