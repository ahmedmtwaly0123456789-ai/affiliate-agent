"""Affiliate network connectors: Impact (Catalogs API) and CJ Affiliate (GraphQL product search).

Both lists come from official publisher APIs and carry the partner's own tracking link.
Parsing is tolerant: a missing field skips the item instead of failing the run.
"""

from __future__ import annotations

import base64
import json
import os
import re
import urllib.parse
import urllib.request
from typing import Any

UA = "AffiliateAgentBot/2.0"
IMPACT_BASE = "https://api.impact.com/Mediapartners"
CJ_URL = "https://ads.api.cj.com/query"
DEFAULT_KEYWORDS = ["software", "online course", "productivity", "fitness", "business tools", "web hosting"]
NETWORKS = ("impact", "cj")


def _safe_id(value: Any, prefix: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "-", str(value or "").strip()).strip("-")
    return f"{prefix}-{cleaned}"[:80] if cleaned else ""


def _request(url: str, headers: dict[str, str], data: bytes | None = None, timeout: int = 30) -> Any:
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **headers}, method="POST" if data else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _money(value: Any, currency: Any = "") -> str:
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return ""
    symbol = {"USD": "$", "EUR": "\u20ac", "GBP": "\u00a3"}.get(str(currency or "USD").upper(), f"{currency} ")
    return f"{symbol}{amount:,.0f}" if amount == int(amount) else f"{symbol}{amount:,.2f}"


# ---------------------------------------------------------------- Impact

def impact_headers(sid: str, token: str) -> dict[str, str]:
    basic = base64.b64encode(f"{sid}:{token}".encode()).decode()
    return {"Authorization": f"Basic {basic}", "Accept": "application/json"}


def fetch_impact_items(sid: str, token: str, keyword: str, page_size: int = 25) -> list[dict[str, Any]]:
    if not sid or not token or not keyword:
        return []
    url = f"{IMPACT_BASE}/{urllib.parse.quote(sid, safe='')}/Catalogs/ItemSearch?" + urllib.parse.urlencode(
        {"Keyword": keyword, "PageSize": page_size, "Page": 1}
    )
    payload = _request(url, impact_headers(sid, token))
    items = payload.get("Items") if isinstance(payload, dict) else None
    return [item for item in items or [] if isinstance(item, dict)]


def normalize_impact_entry(entry: dict[str, Any]) -> dict[str, Any] | None:
    item_id = str(entry.get("Id") or "").strip()
    name = str(entry.get("Name") or "").strip()
    link = str(entry.get("Url") or "").strip()
    if not item_id or not name or not link.startswith("https://"):
        return None
    return {
        "network": "impact",
        "source": "impact_api",
        "product_id": item_id,
        "id": _safe_id(item_id, "im"),
        "name": name,
        "name_en": name,
        "category": str(entry.get("Category") or entry.get("Manufacturer") or "general"),
        "lang": "en",
        "price_display": _money(entry.get("CurrentPrice"), entry.get("Currency")),
        "commission_pct": 0,
        "description": re.sub(r"<[^>]+>", " ", str(entry.get("Description") or "")).strip()[:400],
        "url": link,
        "image_url": str(entry.get("ImageUrl") or ""),
        "priority": 1.1,
        "tags": [t for t in ("impact", str(entry.get("Manufacturer") or "").strip()) if t],
    }


# -------------------------------------------------------------------- CJ

CJ_QUERY = """
query($company: ID!, $keywords: [String!], $limit: Int) {
  shoppingProducts(companyId: $company, keywords: $keywords, limit: $limit) {
    resultList { id title description link imageLink brand productType advertiserId advertiserName price { amount currency } }
  }
}
"""


def fetch_cj_products(company_id: str, token: str, keyword: str, limit: int = 25) -> list[dict[str, Any]]:
    if not company_id or not token or not keyword:
        return []
    body = json.dumps({"query": CJ_QUERY, "variables": {"company": company_id, "keywords": [keyword], "limit": limit}}).encode()
    payload = _request(CJ_URL, {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}, body)
    if isinstance(payload, dict) and payload.get("errors"):
        message = str((payload["errors"][0] or {}).get("message", "unknown"))[:200]
        raise RuntimeError(f"CJ GraphQL error: {message}")
    products = (((payload or {}).get("data") or {}).get("shoppingProducts") or {}).get("resultList")
    return [item for item in products or [] if isinstance(item, dict)]


def normalize_cj_entry(entry: dict[str, Any]) -> dict[str, Any] | None:
    advertiser = str(entry.get("advertiserId") or "").strip()
    pid = str(entry.get("id") or "").strip() or str(entry.get("link") or "").strip()[-40:]
    name = str(entry.get("title") or "").strip()
    link = str(entry.get("link") or "").strip()
    if not advertiser or not pid or not name or not link.startswith("https://"):
        return None
    price = entry.get("price") if isinstance(entry.get("price"), dict) else {}
    return {
        "network": "cj",
        "source": "cj_api",
        "product_id": f"{advertiser}:{pid}",
        "id": _safe_id(f"{advertiser}-{pid}", "cj"),
        "name": name,
        "name_en": name,
        "category": str(entry.get("productType") or entry.get("brand") or "general"),
        "lang": "en",
        "price_display": _money(price.get("amount"), price.get("currency")),
        "commission_pct": 0,
        "description": re.sub(r"<[^>]+>", " ", str(entry.get("description") or "")).strip()[:400],
        "url": link,
        "image_url": str(entry.get("imageLink") or ""),
        "priority": 1.1,
        "tags": [t for t in ("cj", str(entry.get("advertiserName") or "").strip()) if t],
    }


# ------------------------------------------------------------- settings

def discovery_settings(day: int | None = None) -> dict[str, Any]:
    keywords = [k.strip() for k in (os.environ.get("DISCOVERY_KEYWORDS") or "").split(",") if k.strip()] or DEFAULT_KEYWORDS
    per_run = max(1, int(os.environ.get("DISCOVERY_KEYWORDS_PER_RUN") or 2))
    start = ((day if day is not None else 0) * per_run) % len(keywords)
    chosen = [keywords[(start + i) % len(keywords)] for i in range(min(per_run, len(keywords)))]
    return {
        "networks": [n.strip().lower() for n in (os.environ.get("AFFILIATE_NETWORKS") or ",".join(NETWORKS)).split(",") if n.strip()],
        "keywords": chosen,
        "max_new_per_run": int(os.environ.get("DISCOVERY_MAX_NEW") or 4),
    }
