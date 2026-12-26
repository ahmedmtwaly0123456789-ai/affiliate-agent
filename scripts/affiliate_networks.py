"""Official affiliate-network discovery adapters."""

from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from typing import Any

from safety_controls import check_quota


def _json_request(url: str, headers: dict[str, str], *, method: str = "GET", timeout: int = 25) -> dict[str, Any]:
    ok, reason = check_quota("network_request")
    if not ok:
        raise RuntimeError(reason)
    request = urllib.request.Request(url, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise RuntimeError("Affiliate network returned a non-object response")
    return payload


def _safe_id(value: Any, prefix: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "-", str(value or "").strip()).strip("-")
    return f"{prefix}-{cleaned}" if cleaned else ""


def fetch_partnerstack_partnerships(
    api_key: str,
    *,
    max_pages: int = 5,
    limit: int = 250,
) -> list[dict[str, Any]]:
    if not api_key:
        return []
    partnerships: list[dict[str, Any]] = []
    cursor = ""
    for _ in range(max(1, max_pages)):
        params = {
            "include_offers": "true",
            "limit": str(min(250, max(1, limit))),
        }
        if cursor:
            params["starting_after"] = cursor
        url = f"https://api.partnerstack.com/api/v2/partnerships?{urllib.parse.urlencode(params)}"
        payload = _json_request(
            url,
            {"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
        )
        data = payload.get("data")
        if not isinstance(data, dict):
            break
        batch = data.get("items")
        if not isinstance(batch, list):
            break
        partnerships.extend(item for item in batch if isinstance(item, dict))
        if not data.get("has_more") or not batch:
            break
        cursor = str(batch[-1].get("key") or "").strip()
        if not cursor:
            break
    return partnerships


def _partnerstack_commission(offers: list[dict[str, Any]]) -> tuple[int, str]:
    for offer in offers:
        raw = offer.get("base_rate")
        if raw is None:
            continue
        text = str(raw).strip()
        match = re.search(r"([0-9]+(?:\.[0-9]+)?)", text)
        if not match:
            continue
        value = float(match.group(1))
        if 0 <= value <= 100:
            return int(round(value)), text
    return 0, ""


def normalize_partnerstack_entry(entry: dict[str, Any]) -> dict[str, Any] | None:
    company = entry.get("company")
    link = entry.get("link")
    if not isinstance(company, dict) or not isinstance(link, dict):
        return None
    if str(entry.get("status") or "").lower() != "active":
        return None
    referral_url = str(link.get("url") or "").strip()
    company_key = str(company.get("key") or company.get("id") or "").strip()
    company_name = str(company.get("name") or "").strip()
    if not referral_url or not company_key or not company_name:
        return None
    offers = entry.get("offers")
    offer_items = [item for item in offers if isinstance(item, dict)] if isinstance(offers, list) else []
    commission_pct, commission_display = _partnerstack_commission(offer_items)
    category = "general"
    description = ""
    for offer in offer_items:
        category = str(offer.get("type") or offer.get("type_") or category)
        description = str(offer.get("description") or description)
        if description:
            break
    return {
        "network": "partnerstack",
        "source": "partnerstack_api",
        "product_id": company_key,
        "id": _safe_id(company_key, "ps"),
        "name": company_name,
        "name_en": company_name,
        "category": category,
        "lang": "en",
        "price_display": "",
        "commission_pct": commission_pct,
        "commission_display": commission_display,
        "description": description,
        "url": referral_url,
        "priority": 1.0 + (commission_pct * 0.01),
        "tags": ["partnerstack", category],
        "raw": entry,
    }


def discovery_settings() -> dict[str, Any]:
    return {
        "networks": [
            network.strip().lower()
            for network in (os.environ.get("AFFILIATE_NETWORKS") or "digistore24,partnerstack").split(",")
            if network.strip()
        ],
        "partnerstack_max_pages": int(os.environ.get("PARTNERSTACK_DISCOVERY_MAX_PAGES") or 5),
    }
