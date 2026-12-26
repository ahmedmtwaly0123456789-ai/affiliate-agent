"""Publish guards, kill switch, and daily automation quotas."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
STATE_PATH = ROOT / "data" / "automation_state.json"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_date() -> str:
    return utc_now().date().isoformat()


def load_state() -> dict[str, Any]:
    if not STATE_PATH.exists():
        return {"version": 1, "days": {}, "publish_attempts": {}}
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"version": 1, "days": {}, "publish_attempts": {}}
    except json.JSONDecodeError:
        return {"version": 1, "days": {}, "publish_attempts": {}}


def save_state(state: dict[str, Any]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def automation_enabled() -> bool:
    return os.environ.get("AUTOMATION_ENABLED", "1") != "0"


def check_kill_switch() -> tuple[bool, str]:
    if not automation_enabled():
        return False, "AUTOMATION_ENABLED=0"
    failures = int(os.environ.get("MAX_FAILURES_BEFORE_PAUSE", "3"))
    state = load_state()
    if int(state.get("consecutive_failures", 0)) >= failures:
        return False, "Failure threshold reached"
    return True, ""


def check_quota(kind: str) -> tuple[bool, str]:
    state = load_state()
    day = utc_date()
    day_state = state.setdefault("days", {}).setdefault(day, {})
    limits = {
        "publish": int(os.environ.get("MAX_PUBLISHES_PER_DAY", "5")),
        "agent_run": int(os.environ.get("MAX_AGENT_RUNS_PER_DAY", "10")),
        "network_request": int(os.environ.get("MAX_NETWORK_REQUESTS_PER_HOUR", "100")),
    }
    limit = limits.get(kind)
    if limit is None:
        return False, f"Unknown quota: {kind}"
    key = kind if kind != "network_request" else f"{kind}:{utc_now().strftime('%Y%m%d%H')}"
    used = int(day_state.get(key, 0))
    if used >= limit:
        return False, f"{kind} quota reached"
    day_state[key] = used + 1
    save_state(state)
    return True, ""


def publish_key(text: str, channel: str, campaign: str = "") -> str:
    payload = json.dumps(
        {"text": text.strip(), "channel": channel, "campaign": campaign},
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def claim_publish(text: str, channel: str, campaign: str = "") -> tuple[bool, str, str]:
    ok, reason = check_kill_switch()
    if not ok:
        return False, "", reason
    ok, reason = check_quota("publish")
    if not ok:
        return False, "", reason
    key = publish_key(text, channel, campaign)
    state = load_state()
    attempts = state.setdefault("publish_attempts", {})
    previous = attempts.get(key)
    if previous and previous.get("status") in {"publishing", "published", "verification_pending"}:
        return False, key, f"Duplicate publish: {previous.get('status')}"
    attempts[key] = {
        "status": "publishing",
        "created_at": utc_now().isoformat(),
        "updated_at": utc_now().isoformat(),
        "channel": channel,
        "campaign": campaign,
    }
    save_state(state)
    return True, key, ""


def finish_publish(key: str, status: str, post_id: str = "", reason: str = "") -> bool:
    state = load_state()
    attempt = state.setdefault("publish_attempts", {}).get(key)
    if not attempt:
        return False
    attempt.update({
        "status": status,
        "post_id": post_id,
        "reason": reason,
        "updated_at": utc_now().isoformat(),
    })
    save_state(state)
    return True


def record_failure() -> None:
    state = load_state()
    state["consecutive_failures"] = int(state.get("consecutive_failures", 0)) + 1
    save_state(state)


def record_success() -> None:
    state = load_state()
    state["consecutive_failures"] = 0
    save_state(state)
