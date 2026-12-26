"""Correlation IDs, agent run telemetry, and cost tracking."""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
TRACE_PATH = ROOT / "data" / "agent_trace.json"


def correlation_id() -> str:
    return os.environ.get("AGENT_CORRELATION_ID") or uuid.uuid4().hex


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def append_trace(
    *,
    correlation: str,
    agent: str,
    tool: str,
    status: str,
    duration_ms: int,
    cost_usd: float = 0,
    metadata: dict[str, Any] | None = None,
) -> None:
    data = {"version": 1, "events": []}
    if TRACE_PATH.exists():
        try:
            loaded = json.loads(TRACE_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("events"), list):
                data = loaded
        except json.JSONDecodeError:
            pass
    data.setdefault("events", []).append({
        "time": utc_now(),
        "correlation_id": correlation,
        "agent": agent,
        "tool": tool,
        "status": status,
        "duration_ms": duration_ms,
        "cost_usd": round(cost_usd, 6),
        "metadata": metadata or {},
    })
    data["updated_at"] = utc_now()
    data["events"] = data["events"][-500:]
    TRACE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
