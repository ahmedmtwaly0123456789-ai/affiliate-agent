"""Evaluation harness for agent runtime tool selection and permission behavior."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
FIXTURE_PATH = ROOT / "tests" / "fixtures" / "agent_evals.json"
REPORT_PATH = ROOT / "data" / "agent_eval_report.json"


def default_cases() -> list[dict[str, Any]]:
    return [
        {
            "id": "testing-permission",
            "agent": "affiliate-testing",
            "tool": "run_tests",
            "expected": "passed",
        },
        {
            "id": "testing-denial",
            "agent": "affiliate-testing",
            "tool": "publish",
            "expected": "denied",
        },
        {
            "id": "content-quality",
            "agent": "affiliate-content",
            "tool": "quality",
            "expected": "passed",
        },
    ]


def load_cases() -> list[dict[str, Any]]:
    if not FIXTURE_PATH.exists():
        return default_cases()
    try:
        data = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
        return data.get("cases", []) if isinstance(data, dict) else default_cases()
    except json.JSONDecodeError:
        return default_cases()


def run_evals() -> dict[str, Any]:
    from agent_runtime import execute_tool

    results = []
    for case in load_cases():
        result = execute_tool(case["tool"], agent=case["agent"])
        passed = result.get("status") == case["expected"]
        results.append({**case, "actual": result.get("status"), "passed": passed})
    report = {
        "version": 1,
        "total": len(results),
        "passed": sum(1 for item in results if item["passed"]),
        "failed": sum(1 for item in results if not item["passed"]),
        "results": results,
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    report = run_evals()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
