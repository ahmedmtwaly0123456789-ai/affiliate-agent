"""Evidence registry for claims and source attribution."""

from __future__ import annotations

import json
from datetime import timedelta
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE_PATH = ROOT / "data" / "evidence_registry.json"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load_registry() -> dict[str, Any]:
    if not EVIDENCE_PATH.exists():
        return {"version": 1, "claims": []}
    try:
        data = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"version": 1, "claims": []}
    except json.JSONDecodeError:
        return {"version": 1, "claims": []}


def register_claim(
    *,
    claim: str,
    source_url: str,
    source_title: str,
    published_at: str,
    evidence_excerpt: str,
    status: str = "pending",
) -> dict[str, Any]:
    if not claim or not source_url or not evidence_excerpt:
        raise ValueError("claim, source_url and evidence_excerpt are required")
    record = {
        "claim": claim,
        "source_url": source_url,
        "source_title": source_title,
        "published_at": published_at,
        "evidence_excerpt": evidence_excerpt,
        "status": status,
        "created_at": utc_now(),
    }
    registry = load_registry()
    registry.setdefault("claims", []).append(record)
    registry["updated_at"] = utc_now()
    EVIDENCE_PATH.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


def verified_claims() -> list[dict[str, Any]]:
    return [
        item
        for item in load_registry().get("claims", [])
        if item.get("status") == "verified"
    ]


def freshness_status(published_at: str, *, max_age_days: int = 365) -> str:
    if not published_at:
        return "unknown"
    try:
        published = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        age = datetime.now(timezone.utc) - published
        if age <= timedelta(days=max_age_days):
            return "fresh"
        return "stale"
    except ValueError:
        return "invalid"


def main() -> int:
    registry = load_registry()
    print(json.dumps({"ok": True, "claims": len(registry.get("claims", []))}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
