"""Automatic Digistore24 product discovery & AI enrichment.

Modes:
1. Official Digistore24 API (`DIGISTORE24_API_KEY`):
   Calls `listMarketplaceEntries`, scores products by commission & performance,
   verifies links, enriches metadata with Gemini, and merges into catalog.json.
2. Watchlist / Env IDs (`data/watchlist.json` candidates or `DISCOVERY_PRODUCT_IDS`):
   Verifies each Digistore24 product ID, optionally scrapes title/description,
   enriches with Gemini, and merges into catalog.json.
3. Safe no-op when neither source is configured yet.
"""

from __future__ import annotations

import html
import json
import os
import re
import urllib.parse
import urllib.request
from typing import Any

from common import (
    DEFAULT_AFFILIATE_ID,
    WATCHLIST_PATH,
    check_url,
    generate_with_gemini,
    load_catalog,
    save_catalog,
    utc_now_iso,
)
from affiliate_networks import (
    discovery_settings,
    fetch_awin_products,
    fetch_partnerstack_partnerships,
    normalize_awin_entry,
    normalize_partnerstack_entry,
)

CATEGORY_MAP = {
    "fitness": "health",
    "health": "health",
    "diet": "health",
    "sports": "health",
    "business": "business",
    "marketing": "business",
    "internet": "business",
    "finance": "business",
    "email": "business",
    "productivity": "productivity",
    "self": "productivity",
    "personal": "productivity",
    "software": "software",
    "tech": "software",
    "app": "software",
    "education": "education",
    "language": "education",
    "course": "education",
}


def load_watchlist() -> dict[str, Any]:
    if not WATCHLIST_PATH.exists():
        return {"min_commission_pct": 40, "max_items": 12, "categories": [], "candidates": []}
    try:
        data = json.loads(WATCHLIST_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def map_category(raw_category: str) -> str:
    low = str(raw_category or "").lower()
    for needle, target in CATEGORY_MAP.items():
        if needle in low:
            return target
    return "general"


def fetch_ds24_marketplace(api_key: str) -> list[dict[str, Any]]:
    url = "https://www.digistore24.com/api/call/listMarketplaceEntries"
    req = urllib.request.Request(
        url,
        headers={
            "X-DS-API-KEY": api_key,
            "Accept": "application/json",
            "User-Agent": "AffiliateAgentBot/2.0",
        },
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        payload = json.loads(resp.read().decode("utf-8"))

    if payload.get("result") == "error":
        raise RuntimeError(f"Digistore24 API error: {payload.get('message')}")

    data = payload.get("data")
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        for key in ("entries", "items", "marketplace_entries", "products"):
            if isinstance(data.get(key), list):
                return [x for x in data[key] if isinstance(x, dict)]
        # Sometimes dict keyed by entry id
        values = [v for v in data.values() if isinstance(v, dict)]
        if values:
            return values
    return []


def score_marketplace_entry(entry: dict[str, Any]) -> float:
    commission = float(
        entry.get("affiliate_commission")
        or entry.get("commission_rate")
        or entry.get("commission_pct")
        or 0
    )
    popularity = float(entry.get("popularity") or entry.get("rank") or entry.get("cart_conversion") or 0)
    earnings_per_sale = float(entry.get("earning_per_sale") or entry.get("avg_earning") or 0)
    refund_rate = float(entry.get("cancellation_rate") or entry.get("refund_rate") or 0)

    score = 1.0
    score += min(commission, 90.0) * 0.015
    score += min(earnings_per_sale, 200.0) * 0.005
    score += min(popularity, 100.0) * 0.004
    score -= min(refund_rate, 50.0) * 0.015
    return round(max(0.5, min(2.5, score)), 3)


def fetch_page_meta(url: str) -> tuple[str, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "AffiliateAgentBot/2.0"})
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw = resp.read(65536).decode("utf-8", errors="ignore")
    except Exception:
        return "", ""
    title_m = re.search(r"<title[^>]*>(.*?)</title>", raw, re.IGNORECASE | re.DOTALL)
    desc_m = re.search(
        r'<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']',
        raw,
        re.IGNORECASE | re.DOTALL,
    )
    title = html.unescape(re.sub(r"\s+", " ", title_m.group(1)).strip()) if title_m else ""
    desc = html.unescape(re.sub(r"\s+", " ", desc_m.group(1)).strip()) if desc_m else ""
    return title[:120], desc[:260]


def enrich_with_gemini(raw_title: str, raw_desc: str, category: str) -> dict[str, Any]:
    prompt = f"""حلّل المنتج الرقمي التالي وأعد JSON فقط بدون أي نص إضافي أو علامات ```:
{{
  "name": "عنوان عربي واضح ومختصر",
  "name_en": "Concise English title",
  "category": "one of: health, business, productivity, software, education, general",
  "pro": "ميزة عملية واحدة بالعربية",
  "pro_en": "One practical pro in English",
  "con": "ملاحظة أو عيب صريح واحد بالعربية",
  "con_en": "One honest caveat in English",
  "description": "وصف مختصر من جملة واحدة بالعربية",
  "description_en": "One-sentence English description",
  "tags": ["كلمة1", "كلمة2", "keyword1", "keyword2"]
}}
Title: {raw_title}
Description: {raw_desc}
Suggested category: {category}
"""
    raw = generate_with_gemini(prompt, temperature=0.3)
    if not raw:
        return {}
    cleaned = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def main() -> None:
    catalog = load_catalog()
    aff_id = os.environ.get("DIGISTORE24_ID") or catalog.get("affiliate_id") or DEFAULT_AFFILIATE_ID
    watchlist = load_watchlist()
    min_comm = float(os.environ.get("DIGISTORE24_MIN_COMMISSION") or watchlist.get("min_commission_pct") or 40)
    max_items = int(os.environ.get("DISCOVERY_MAX_ITEMS") or watchlist.get("max_items") or 12)

    existing_by_pid = {
        str(it.get("product_id")): it for it in catalog["items"] if it.get("product_id")
    }
    added = 0
    updated = 0
    settings = discovery_settings()
    networks = set(settings["networks"])
    existing_by_network_pid = {
        f"{it.get('source')}:{it.get('product_id')}": it
        for it in catalog["items"]
        if it.get("source") and it.get("product_id")
    }

    api_key = (os.environ.get("DIGISTORE24_API_KEY") or "").strip()
    if "digistore24" in networks and api_key:
        print("[discover] Calling Digistore24 Marketplace API...")
        try:
            entries = fetch_ds24_marketplace(api_key)
            print(f"[discover] Retrieved {len(entries)} marketplace entries.")
            scored: list[tuple[float, dict[str, Any]]] = []
            for entry in entries:
                comm = float(
                    entry.get("affiliate_commission")
                    or entry.get("commission_rate")
                    or entry.get("commission_pct")
                    or 0
                )
                if comm and comm < min_comm:
                    continue
                pid = str(entry.get("product_id") or entry.get("id") or "").strip()
                if not pid:
                    continue
                scored.append((score_marketplace_entry(entry), entry))

            scored.sort(key=lambda pair: pair[0], reverse=True)
            for base_score, entry in scored[:max_items]:
                pid = str(entry.get("product_id") or entry.get("id")).strip()
                promo_url = str(entry.get("affiliate_url") or f"https://www.digistore24.com/redir/{pid}/{aff_id}/").strip()
                if not check_url(promo_url):
                    continue

                raw_title = str(entry.get("product_name") or entry.get("title") or entry.get("name") or f"Product {pid}")
                raw_desc = str(entry.get("description") or entry.get("summary") or "")
                cat = map_category(str(entry.get("category_name") or entry.get("category") or ""))
                price_val = entry.get("price") or entry.get("product_price") or ""
                price_display = f"${float(price_val):.0f}" if str(price_val).replace(".", "", 1).isdigit() else str(price_val or "")
                comm_pct = int(float(entry.get("affiliate_commission") or entry.get("commission_rate") or 0))

                if pid in existing_by_pid:
                    existing_by_pid[pid]["active"] = True
                    existing_by_pid[pid]["last_discovered"] = utc_now_iso()
                    if comm_pct:
                        existing_by_pid[pid]["commission_pct"] = comm_pct
                    updated += 1
                    continue

                if len(catalog["items"]) >= max_items:
                    break

                enriched = enrich_with_gemini(raw_title, raw_desc, cat)
                item = {
                    "id": f"ds-{pid}",
                    "product_id": pid,
                    "name": enriched.get("name") or raw_title,
                    "name_en": enriched.get("name_en") or raw_title,
                    "category": enriched.get("category") or cat,
                    "lang": str(entry.get("language") or "en").lower()[:2],
                    "price_display": price_display,
                    "commission_pct": comm_pct,
                    "pro": enriched.get("pro") or "تقييم وعمولة جيدة ضمن سوق Digistore24",
                    "pro_en": enriched.get("pro_en") or "Strong marketplace performance and affiliate commission",
                    "con": enriched.get("con") or "تحقق من تفاصيل المنتج واللغة قبل الشراء",
                    "con_en": enriched.get("con_en") or "Check language and offer details before purchasing",
                    "description": enriched.get("description") or raw_desc[:180],
                    "description_en": enriched.get("description_en") or raw_desc[:180],
                    "tags": enriched.get("tags") or [cat, "digistore24"],
                    "url": promo_url,
                    "priority": base_score,
                    "dynamic_score": base_score,
                    "active": True,
                    "featured": base_score >= 1.7,
                    "source": "digistore24_api",
                    "last_discovered": utc_now_iso(),
                }
                catalog["items"].append(item)
                existing_by_pid[pid] = item
                added += 1
        except Exception as exc:
            print(f"[warn] Digistore24 API discovery failed (continuing safely): {exc}")
    elif "digistore24" in networks:
        print("[discover] DIGISTORE24_API_KEY not set — skipping live Marketplace API scan.")

    network_fetchers = [
        (
            "awin",
            lambda: fetch_awin_products(
                (os.environ.get("AWIN_API_TOKEN") or "").strip(),
                (os.environ.get("AWIN_PUBLISHER_ID") or "").strip(),
                query=settings["awin_query"],
                max_pages=settings["awin_max_pages"],
            ),
            normalize_awin_entry,
        ),
        (
            "partnerstack",
            lambda: fetch_partnerstack_partnerships(
                (os.environ.get("PARTNERSTACK_API_KEY") or "").strip(),
                max_pages=settings["partnerstack_max_pages"],
            ),
            normalize_partnerstack_entry,
        ),
    ]

    for network, fetcher, normalizer in network_fetchers:
        if network not in networks:
            continue
        try:
            entries = fetcher()
            print(f"[discover] Retrieved {len(entries)} {network} entries.")
            for raw_entry in entries:
                normalized = normalizer(raw_entry)
                if not normalized:
                    continue
                key = f"{normalized['source']}:{normalized['product_id']}"
                existing = existing_by_network_pid.get(key)
                if existing:
                    existing["active"] = True
                    existing["last_discovered"] = utc_now_iso()
                    existing["url"] = normalized["url"]
                    if normalized["commission_pct"]:
                        existing["commission_pct"] = normalized["commission_pct"]
                    updated += 1
                    continue
                if len(catalog["items"]) >= max_items:
                    break
                if not check_url(normalized["url"]):
                    continue

                raw_title = normalized["name"]
                raw_desc = normalized["description"]
                cat = map_category(normalized["category"])
                enriched = enrich_with_gemini(raw_title, raw_desc, cat)
                item = {
                    "id": normalized["id"],
                    "product_id": normalized["product_id"],
                    "name": enriched.get("name") or raw_title,
                    "name_en": enriched.get("name_en") or normalized["name_en"],
                    "category": enriched.get("category") or cat,
                    "lang": normalized["lang"],
                    "price_display": normalized["price_display"],
                    "commission_pct": normalized["commission_pct"],
                    "commission_display": normalized.get("commission_display", ""),
                    "pro": enriched.get("pro") or "منتج متاح للترويج عبر منصة معتمدة",
                    "pro_en": enriched.get("pro_en") or "Available through a connected affiliate network",
                    "con": enriched.get("con") or "راجع شروط البرنامج والعمولة قبل الترويج",
                    "con_en": enriched.get("con_en") or "Review program terms and commission before promoting",
                    "description": enriched.get("description") or raw_desc[:180],
                    "description_en": enriched.get("description_en") or raw_desc[:180],
                    "tags": enriched.get("tags") or normalized["tags"],
                    "url": normalized["url"],
                    "priority": normalized["priority"],
                    "dynamic_score": normalized["priority"],
                    "active": True,
                    "featured": normalized["priority"] >= 1.7,
                    "source": normalized["source"],
                    "network": normalized["network"],
                    "last_discovered": utc_now_iso(),
                }
                catalog["items"].append(item)
                existing_by_network_pid[key] = item
                added += 1
        except Exception as exc:
            print(f"[warn] {network} discovery failed (continuing safely): {exc}")

    # Process manual watchlist candidates & env DISCOVERY_PRODUCT_IDS
    env_ids = [x.strip() for x in (os.environ.get("DISCOVERY_PRODUCT_IDS") or "").split(",") if x.strip()]
    watchlist_candidates = watchlist.get("candidates") if isinstance(watchlist.get("candidates"), list) else []
    candidates: list[dict[str, Any]] = []
    for cid in env_ids:
        candidates.append({"product_id": cid})
    for entry in watchlist_candidates:
        if isinstance(entry, (str, int)):
            candidates.append({"product_id": str(entry).strip()})
        elif isinstance(entry, dict) and entry.get("product_id"):
            candidates.append(entry)

    for cand in candidates:
        pid = str(cand.get("product_id")).strip()
        if not pid or pid in existing_by_pid or len(catalog["items"]) >= max_items:
            continue
        url = str(cand.get("url") or f"https://www.digistore24.com/redir/{pid}/{aff_id}/")
        if not check_url(url):
            print(f"[discover] Skipping dead candidate product_id={pid}")
            continue
        page_title, page_desc = fetch_page_meta(url)
        cat = map_category(str(cand.get("category") or ""))
        enriched = enrich_with_gemini(cand.get("name") or page_title or f"Offer {pid}", page_desc, cat)
        item = {
            "id": str(cand.get("id") or f"ds-{pid}"),
            "product_id": pid,
            "name": cand.get("name") or enriched.get("name") or page_title or f"عرض رقمي {pid}",
            "name_en": enriched.get("name_en") or page_title or f"Digital Offer {pid}",
            "category": cand.get("category") or enriched.get("category") or cat,
            "lang": str(cand.get("lang") or "en"),
            "price_display": str(cand.get("price_display") or ""),
            "commission_pct": int(cand.get("commission_pct") or 0),
            "pro": cand.get("pro") or enriched.get("pro") or "رابط فعّال وتم فحصه تلقائياً",
            "pro_en": enriched.get("pro_en") or "Verified active link",
            "con": cand.get("con") or enriched.get("con") or "تحقق من تفاصيل المنتج واللغة قبل الشراء",
            "con_en": enriched.get("con_en") or "Verify language and terms before purchasing",
            "description": cand.get("description") or enriched.get("description") or page_desc[:180],
            "description_en": enriched.get("description_en") or page_desc[:180],
            "tags": cand.get("tags") or enriched.get("tags") or [cat],
            "url": url,
            "priority": float(cand.get("priority") or 1.0),
            "dynamic_score": float(cand.get("priority") or 1.0),
            "active": True,
            "featured": bool(cand.get("featured", False)),
            "source": "watchlist",
            "last_discovered": utc_now_iso(),
        }
        catalog["items"].append(item)
        existing_by_pid[pid] = item
        added += 1

    if added or updated:
        save_catalog(catalog)
    print(f"[discover] Done. Added={added}, Updated={updated}, Total={len(catalog['items'])}.")


if __name__ == "__main__":
    main()
