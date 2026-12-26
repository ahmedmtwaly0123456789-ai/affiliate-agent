"""Update a local, evidence-aware knowledge base from automation results."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = ROOT / "data" / "knowledge"
REPORT_PATH = ROOT / "data" / "agent_runs.json"
QUEUE_PATH = ROOT / "data" / "review_queue.json"
PATTERN_PATH = KNOWLEDGE_DIR / "learned_patterns.json"
FAILURE_PATH = KNOWLEDGE_DIR / "failures.json"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load_json(path: Path, default: dict) -> dict:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return default


def main() -> int:
    KNOWLEDGE_DIR.mkdir(parents=True, exist_ok=True)
    reports = load_json(REPORT_PATH, {"runs": []})
    queue = load_json(QUEUE_PATH, {"items": []})
    patterns = load_json(PATTERN_PATH, {"version": 1, "patterns": []})
    failures = load_json(FAILURE_PATH, {"version": 1, "failures": []})

    for run in reports.get("runs", [])[-30:]:
        if run.get("status") == "failed":
            failures.setdefault("failures", []).append({
                "time": run.get("finished_at"),
                "plan": run.get("plan", []),
                "reason": "agent_run_failed",
            })
    for item in queue.get("items", []):
        if item.get("status") == "quality_failed":
            failures.setdefault("failures", []).append({
                "time": item.get("created_at"),
                "id": item.get("id"),
                "reason": "quality_gate_failed",
            })
        if item.get("status") == "rejected":
            patterns.setdefault("patterns", []).append({
                "time": item.get("reviewed_at"),
                "pattern": "human_rejected_content",
                "instruction": "Increase evidence and reduce unsupported claims.",
            })

    for failure in failures.get("failures", []):
        if failure.get("reason") == "quality_gate_failed":
            patterns.setdefault("patterns", []).append({
                "time": failure.get("time"),
                "pattern": "quality_gate_failure",
                "instruction": "Avoid the failed checks and preserve disclosure, tracked URL, and one CTA.",
            })

    patterns["updated_at"] = utc_now_iso()
    failures["updated_at"] = utc_now_iso()
    PATTERN_PATH.write_text(json.dumps(patterns, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    FAILURE_PATH.write_text(json.dumps(failures, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "patterns": len(patterns["patterns"]), "failures": len(failures["failures"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
