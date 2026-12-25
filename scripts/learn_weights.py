"""Weekly self-learning loop updating catalog dynamic_score from clicks & conversions."""

from __future__ import annotations

import csv
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (
    CONVERSIONS_PATH,
    HISTORY_DIR,
    kv_list_json,
    kv_set_json,
    load_catalog,
    load_posts,
    regenerate_feeds,
    save_catalog,
    storage_mode,
)


def load_conversions() -> dict[str, float]:
    conv: dict[str, float] = {}
    if CONVERSIONS_PATH.exists():
        with CONVERSIONS_PATH.open("r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                pid = (row.get("product_id") or "").strip()
                if not pid:
                    continue
                c = float(row.get("conversions") or 0)
                r = float(row.get("revenue_usd") or 0)
                conv[pid] = conv.get(pid, 0.0) + c + (r * 0.02)

    for rec in kv_list_json("conv:", scope="events", limit=5000):
        if rec.get("refunded"):
            continue
        pid = str(rec.get("catalog_id") or rec.get("product_id") or "").strip()
        if not pid:
            continue
        c = float(rec.get("conversions") or 0)
        r = float(rec.get("revenue_usd") or 0)
        conv[pid] = conv.get(pid, 0.0) + c + (r * 0.02)
    return conv


def main() -> None:
    catalog = load_catalog()
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    shutil.copy2(Path(__file__).resolve().parent.parent / "catalog.json", HISTORY_DIR / f"catalog_{stamp}.json")

    mode = storage_mode()
    clicks = kv_list_json("click:", scope="events", limit=20000) if mode != "none" else []
    conv_scores = load_conversions() if mode != "none" or CONVERSIONS_PATH.exists() else {}

    click_counts: dict[str, int] = {}
    for c in clicks:
        pid = str(c.get("product_id") or c.get("id") or "").strip()
        if pid:
            click_counts[pid] = click_counts.get(pid, 0) + 1

    for item in catalog["items"]:
        pid = str(item.get("id") or "")
        ds_pid = str(item.get("product_id") or "")
        base = float(item.get("priority") or 1.0)
        prev = float(item.get("dynamic_score") or base)
        item_clicks = click_counts.get(pid, 0) + (click_counts.get(ds_pid, 0) if ds_pid else 0)
        item_conv = conv_scores.get(pid, 0.0) + (conv_scores.get(ds_pid, 0.0) if ds_pid else 0.0)
        signal = (item_clicks * 0.05) + (item_conv * 0.25)
        target = max(0.3, min(base * 2.5, base + signal))
        # Smooth blend so weights adapt steadily without wild jumps
        item["dynamic_score"] = round((prev * 0.35) + (target * 0.65), 4)

    save_catalog(catalog)
    regenerate_feeds(catalog, load_posts())

    if mode != "none":
        ok = kv_set_json("ACTIVE_CATALOG", catalog, scope="catalog")
        print(f"[learn] KV sync ({mode}): {'OK' if ok else 'FAILED'}")
    else:
        print("[learn] No cloud KV configured — updated catalog.json from local CSV/defaults.")

    print(f"[learn] Updated dynamic_score for {len(catalog['items'])} products (clicks={len(clicks)}).")


if __name__ == "__main__":
    main()
