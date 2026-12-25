"""Verify catalog links, sync to cloud KV (Upstash/Cloudflare), and rebuild RSS/sitemap."""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (
    check_url,
    kv_set_json,
    load_catalog,
    load_posts,
    regenerate_feeds,
    save_catalog,
    send_telegram_message,
    storage_mode,
    utc_now_iso,
)


def main() -> None:
    catalog = load_catalog()
    posts = load_posts()
    broken: list[str] = []
    skip_link_check = os.environ.get("SKIP_LINK_CHECK") == "1"

    if not skip_link_check:
        for item in catalog["items"]:
            url = str(item.get("url") or "")
            is_ok = check_url(url)
            item["last_checked"] = utc_now_iso()
            # Track consecutive failures to avoid disabling on a single transient timeout
            fails = int(item.get("fail_count") or 0)
            if is_ok:
                item["active"] = True
                item["fail_count"] = 0
            else:
                fails += 1
                item["fail_count"] = fails
                if fails >= 2:
                    item["active"] = False
                    broken.append(f"• {item.get('name')} ({item.get('id')})")

    save_catalog(catalog)
    regenerate_feeds(catalog, posts)

    mode = storage_mode()
    if mode != "none":
        ok = kv_set_json("ACTIVE_CATALOG", catalog, scope="catalog")
        print(f"[sync] KV sync ({mode}): {'OK' if ok else 'FAILED'}")
    else:
        print("[sync] No cloud KV configured (Upstash/Cloudflare) — saved catalog.json + public feeds locally.")

    if broken:
        chat_id = os.environ.get("TELEGRAM_CHAT_ID") or ""
        if chat_id:
            alert = "⚠️ روابط منتجات تم تعطيلها مؤقتاً بعد فشل الفحص مرتين:\n\n" + "\n".join(broken)
            send_telegram_message(chat_id, alert)
        print(f"[sync] Disabled {len(broken)} broken offers.")

    active_count = sum(1 for x in catalog["items"] if x.get("active") is not False)
    print(f"[sync] Done. Active={active_count}/{len(catalog['items'])}. Feeds regenerated.")


if __name__ == "__main__":
    main()
