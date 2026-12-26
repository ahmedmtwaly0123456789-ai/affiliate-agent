"""Structured failure signatures and learned-rule engine."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
FAILURE_PATH = ROOT / "data" / "knowledge" / "failures.json"
SIGNATURE_PATH = ROOT / "data" / "failure_signatures.json"
RULES_PATH = ROOT / "data" / "learned_rules.json"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load(path: Path, default: dict) -> dict:
    if not path.exists():
        return default
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else default
    except json.JSONDecodeError:
        return default


def signature(failure: dict[str, Any]) -> str:
    checks = failure.get("checks", {})
    failed = sorted(name for name, value in checks.items() if isinstance(value, dict) and not value.get("passed"))
    return "|".join([str(failure.get("reason", "")), *failed])


def update_knowledge() -> dict[str, Any]:
    failures = load(FAILURE_PATH, {"failures": []})
    signatures = load(SIGNATURE_PATH, {"version": 1, "signatures": []})
    rules = load(RULES_PATH, {"version": 1, "rules": []})
    counts: dict[str, dict[str, Any]] = {
        item.get("signature"): item
        for item in signatures.get("signatures", [])
        if item.get("signature")
    }
    for failure in failures.get("failures", []):
        sig = signature(failure)
        entry = counts.setdefault(sig, {"signature": sig, "count": 0, "examples": []})
        entry["count"] += 1
        entry["updated_at"] = utc_now()
        entry.setdefault("examples", []).append(failure.get("id", ""))
        entry["examples"] = entry["examples"][-5:]
    signatures["signatures"] = list(counts.values())
    signatures["updated_at"] = utc_now()
    SIGNATURE_PATH.write_text(json.dumps(signatures, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for entry in signatures["signatures"]:
        if entry["count"] >= 3:
            rules.setdefault("rules", []).append({
                "signature": entry["signature"],
                "action": "tighten_prompt",
                "created_at": utc_now(),
            })
    rules["updated_at"] = utc_now()
    RULES_PATH.write_text(json.dumps(rules, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"signatures": len(signatures["signatures"]), "rules": len(rules["rules"])}


def main() -> int:
    report = update_knowledge()
    print(json.dumps({"ok": True, **report}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
