"""Affiliate network connector: Impact (Catalogs API).

The list comes from the official publisher API and carries the partner's own tracking link.
Parsing is tolerant: a missing field skips the item instead of failing the run.
"""

from __future__ import annotations

import base64
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

UA = "AffiliateAgentBot/2.0"
IMPACT_BASE = "https://api.impact.com/Mediapartners"
DEFAULT_KEYWORDS = ["software", "online course", "productivity", "fitness", "business tools", "web hosting"]
NETWORKS = ("impact",)


def _safe_id(value: Any, prefix: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "-", str(value or "").strip()).strip("-")
    return f"{prefix}-{cleaned}"[:80] if cleaned else ""


def _request(url: str, headers: dict[str, str], data: bytes | None = None, timeout: int = 30) -> Any:
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **headers}, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        # the reason the network gives, with credentials removed (the run log is public)
        detail = " ".join(exc.read().decode("utf-8", errors="ignore").split())[:300]
        for secret in re.findall(r"[A-Za-z0-9+/=_-]{12,}", " ".join(headers.values())):
            detail = detail.replace(secret, "[redacted]")
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from None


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


# ------------------------------------------------------------- settings

def discovery_settings(day: int | None = None) -> dict[str, Any]:
    keywords = [k.strip() for k in (os.environ.get("DISCOVERY_KEYWORDS") or "").split(",") if k.strip()] or DEFAULT_KEYWORDS
    per_run = max(1, int(os.environ.get("DISCOVERY_KEYWORDS_PER_RUN") or 2))
    start = ((day if day is not None else 0) * per_run) % len(keywords)
    chosen = [keywords[(start + i) % len(keywords)] for i in range(min(per_run, len(keywords)))]
    return {
        # an old value such as "digistore24,partnerstack" must not switch discovery off
        "networks": [n.strip().lower() for n in (os.environ.get("AFFILIATE_NETWORKS") or "").split(",") if n.strip().lower() in NETWORKS] or list(NETWORKS),
        "keywords": chosen,
        "max_new_per_run": int(os.environ.get("DISCOVERY_MAX_NEW") or 4),
    }
