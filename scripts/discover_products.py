"""Automatic product discovery from Impact and CJ Affiliate, with AI enrichment.

Each run searches a few rotating keywords on every configured network, keeps products
that have the partner's own tracking link, asks the model for an honest pro/con, and
merges them into catalog.json. Nothing is typed by hand.
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))

from affiliate_networks import (
    discovery_settings,
    fetch_cj_products,
    fetch_impact_items,
    normalize_cj_entry,
    normalize_impact_entry,
)
from common import check_url, generate_with_gemini, load_catalog, save_catalog, utc_now_iso

CATEGORY_MAP = {
    "fitness": "health", "health": "health", "diet": "health", "sport": "health",
    "business": "business", "marketing": "business", "finance": "business", "email": "business",
    "productivity": "productivity", "personal": "productivity",
    "software": "software", "tech": "software", "app": "software", "hosting": "software", "web": "software",
    "education": "education", "language": "education", "course": "education",
}


def map_category(raw_category: str) -> str:
    low = str(raw_category or "").lower()
    for needle, target in CATEGORY_MAP.items():
        if needle in low:
            return target
    return "general"


def enrich(name: str, description: str, category: str) -> dict[str, Any]:
    prompt = f"""Analyse this affiliate product and reply with JSON only (no markdown):
{{"name": "short Arabic title", "name_en": "short English title",
"category": "health|business|productivity|software|education|general",
"pro": "one practical benefit in Arabic", "pro_en": "one practical benefit in English",
"con": "one honest limitation in Arabic", "con_en": "one honest limitation in English",
"description": "one Arabic sentence", "description_en": "one English sentence",
"tags": ["arabic keyword", "english keyword"]}}
Do not promise results, income or health outcomes. Title: {name}
Description: {description}
Suggested category: {category}"""
    raw = generate_with_gemini(prompt, temperature=0.3)
    if not raw:
        return {}
    try:
        parsed = json.loads(re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip())
        return parsed if isinstance(parsed, dict) else {}
    except ValueError:
        return {}


def build_item(normalized: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    category = extra.get("category") or map_category(normalized["category"])
    return {
        "id": normalized["id"],
        "product_id": normalized["product_id"],
        "network": normalized["network"],
        "source": normalized["source"],
        "name": extra.get("name") or normalized["name"],
        "name_en": extra.get("name_en") or normalized["name_en"],
        "category": category,
        "lang": normalized["lang"],
        "price_display": normalized["price_display"],
        "commission_pct": normalized["commission_pct"],
        "pro": extra.get("pro") or "\u0645\u062a\u0627\u062d \u0639\u0628\u0631 \u0634\u0628\u0643\u0629 \u062a\u0633\u0648\u064a\u0642 \u0645\u0639\u062a\u0645\u062f\u0629",
        "pro_en": extra.get("pro_en") or "Available through an approved affiliate network",
        "con": extra.get("con") or "\u0631\u0627\u062c\u0639 \u0627\u0644\u062a\u0641\u0627\u0635\u064a\u0644 \u0648\u0627\u0644\u0634\u0631\u0648\u0637 \u0642\u0628\u0644 \u0627\u0644\u0634\u0631\u0627\u0621",
        "con_en": extra.get("con_en") or "Check the details and terms before buying",
        "description": extra.get("description") or normalized["description"][:180],
        "description_en": extra.get("description_en") or normalized["description"][:180],
        "tags": extra.get("tags") or normalized["tags"],
        "url": normalized["url"],
        "image_url": normalized.get("image_url", ""),
        "priority": normalized["priority"],
        "dynamic_score": normalized["priority"],
        "active": True,
        "featured": False,
        "last_discovered": utc_now_iso(),
    }


def fetchers(keyword: str) -> dict[str, Callable[[], tuple[list, Callable]]]:
    sid, token = os.environ.get("IMPACT_ACCOUNT_SID", "").strip(), os.environ.get("IMPACT_AUTH_TOKEN", "").strip()
    cid, pat = os.environ.get("CJ_COMPANY_ID", "").strip(), os.environ.get("CJ_ACCESS_TOKEN", "").strip()
    return {
        "impact": lambda: (fetch_impact_items(sid, token, keyword), normalize_impact_entry) if sid and token else ([], None),
        "cj": lambda: (fetch_cj_products(cid, pat, keyword), normalize_cj_entry) if cid and pat else ([], None),
    }


def collect(settings: dict[str, Any]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for keyword in settings["keywords"]:
        for network, call in fetchers(keyword).items():
            if network not in settings["networks"]:
                continue
            try:
                entries, normalizer = call()
            except Exception as exc:
                print(f"[warn] {network} search '{keyword}' failed: {type(exc).__name__}: {str(exc)[:160]}")
                continue
            if normalizer is None:
                print(f"[discover] {network}: credentials not set, skipped.")
                continue
            normalized = [n for n in (normalizer(e) for e in entries) if n]
            print(f"[discover] {network} '{keyword}': {len(entries)} entries, {len(normalized)} usable")
            found += normalized
    return found


def main() -> None:
    catalog = load_catalog()
    settings = discovery_settings(datetime.now(timezone.utc).timetuple().tm_yday)
    known = {f"{i.get('network')}:{i.get('product_id')}": i for i in catalog["items"] if i.get("network")}
    max_active = int(os.environ.get("DISCOVERY_MAX_ITEMS") or 12)
    added = updated = 0
    for normalized in collect(settings):
        key = f"{normalized['network']}:{normalized['product_id']}"
        if key in known:
            known[key]["url"] = normalized["url"]
            known[key]["last_discovered"] = utc_now_iso()
            updated += 1
            continue
        active = sum(1 for i in catalog["items"] if i.get("active", True))
        if added >= settings["max_new_per_run"] or active >= max_active or not check_url(normalized["url"]):
            continue
        item = build_item(normalized, enrich(normalized["name"], normalized["description"], map_category(normalized["category"])))
        catalog["items"].append(item)
        known[key] = item
        added += 1
    if added or updated:
        save_catalog(catalog)
    print(f"[discover] Done. keywords={settings['keywords']} Added={added}, Updated={updated}, Total={len(catalog['items'])}.")


if __name__ == "__main__":
    main()
