"""AI-agent orchestration for scheduled repository automation."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
AGENTS_DIR = ROOT / ".github" / "agents"
REPORT_PATH = ROOT / "data" / "agent_runs.json"
sys.path.insert(0, str(ROOT / "scripts"))

from common import generate_with_gemini  # noqa: E402

ALLOWLIST = {
    "test",
    "sync_catalog",
    "publish",
    "learn",
    "monitor",
    "weekly_report",
    "db_migrate",
    "seo_niche",
    "quality",
    "knowledge",
    "performance",
    "campaigns",
    "publish_approved",
    "social",
    "audience",
    "ab_hooks",
}

DEFAULT_ACTIONS = [
    "test",
    "sync_catalog",
    "publish",
    "learn",
    "monitor",
    "weekly_report",
    "db_migrate",
    "seo_niche",
    "quality",
    "knowledge",
    "performance",
    "campaigns",
    "publish_approved",
    "social",
    "audience",
    "ab_hooks",
]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load_agent_definitions() -> list[dict[str, str]]:
    definitions: list[dict[str, str]] = []
    for path in sorted(AGENTS_DIR.glob("*.agent.md")):
        text = path.read_text(encoding="utf-8")
        name = ""
        description = ""
        for line in text.splitlines():
            if line.startswith("name:"):
                name = line.split(":", 1)[1].strip()
            elif line.startswith("description:"):
                description = line.split(":", 1)[1].strip()
        definitions.append(
            {
                "name": name or path.stem,
                "description": description,
                "instructions": text,
            }
        )
    return definitions


def parse_ai_plan(raw: str | None) -> list[str]:
    if not raw:
        return []
    text = raw.strip()
    if "```" in text:
        chunks = text.split("```")
        for chunk in chunks:
            candidate = chunk.strip()
            if candidate.startswith("json"):
                candidate = candidate[4:].strip()
            if candidate.startswith("["):
                text = candidate
                break
    start = text.find("[")
    end = text.rfind("]")
    if start < 0 or end <= start:
        return []
    try:
        parsed = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    actions: list[str] = []
    for entry in parsed:
        action = entry.get("action") if isinstance(entry, dict) else entry
        if isinstance(action, str) and action in ALLOWLIST and action not in actions:
            actions.append(action)
    return actions


def build_fallback_plan() -> list[str]:
    configured = os.environ.get("AGENT_ACTIONS", "").strip()
    if configured:
        return [
            action.strip()
            for action in configured.split(",")
            if action.strip() in ALLOWLIST
        ]
    return list(DEFAULT_ACTIONS)


def build_ai_plan() -> list[str]:
    definitions = load_agent_definitions()
    if not definitions:
        return build_fallback_plan()
    agent_text = "\n\n".join(
        f"## {item['name']}\n{item['description']}\n{item['instructions']}"
        for item in definitions
    )
    prompt = "\n".join([
        "أنت منسق وكلاء آلي لهذا المشروع.",
        "اختر فقط الإجراءات المسموحة التالية، ورتبها حسب الأولوية:",
        ", ".join(sorted(ALLOWLIST)),
        "أعد JSON array فقط، كل عنصر يحتوي action وreason وrisk.",
        "اجعل test أولاً دائماً. لا تعد أي إجراء غير موجود في القائمة.",
        "استخدم الوكلاء التالية:",
        agent_text,
    ])
    raw = generate_with_gemini(prompt, temperature=0.1, max_tokens=2048)
    plan = parse_ai_plan(raw)
    return plan or build_fallback_plan()


def action_commands(action: str) -> list[list[str]]:
    python = sys.executable
    commands = {
        "test": [
            ["npm", "run", "check"],
            ["npm", "run", "test:node"],
            [python, "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py", "-v"],
        ],
        "sync_catalog": [
            [python, "scripts/discover_products.py"],
            [python, "scripts/sync_catalog.py"],
        ],
        "publish": [[python, "scripts/generate_and_publish.py"]],
        "learn": [[python, "scripts/learn_weights.py"]],
        "monitor": [[python, "scripts/monitor_products.py"]],
        "weekly_report": [[python, "scripts/weekly_report.py"]],
        "db_migrate": [["npm", "run", "db:migrate"]],
        "seo_niche": [[python, "scripts/seo_agent.py"]],
        "quality": [[python, "scripts/content_quality.py"]],
        "knowledge": [[python, "scripts/knowledge_updater.py"]],
        "performance": [[python, "scripts/performance_agent.py"]],
        "campaigns": [[python, "scripts/campaign_agent.py"]],
        "publish_approved": [[python, "scripts/publish_approved.py"]],
        "social": [[python, "scripts/social_publisher.py"]],
        "audience": [[python, "scripts/audience_agent.py"]],
        "ab_hooks": [[python, "scripts/ab_hooks.py"]],
    }
    return commands[action]


def run_command(command: list[str], dry_run: bool = False) -> dict[str, Any]:
    started_at = utc_now_iso()
    if dry_run:
        return {
            "command": command,
            "started_at": started_at,
            "finished_at": utc_now_iso(),
            "status": "planned",
            "exit_code": None,
        }
    try:
        completed = subprocess.run(command, cwd=ROOT, check=False)
    except OSError as error:
        return {
            "command": command,
            "started_at": started_at,
            "finished_at": utc_now_iso(),
            "status": "failed",
            "exit_code": None,
            "error": str(error),
        }
    return {
        "command": command,
        "started_at": started_at,
        "finished_at": utc_now_iso(),
        "status": "passed" if completed.returncode == 0 else "failed",
        "exit_code": completed.returncode,
    }


def run_action(action: str, dry_run: bool = False) -> dict[str, Any]:
    if action == "db_migrate" and not os.environ.get("DATABASE_URL"):
        return {
            "action": action,
            "status": "skipped",
            "reason": "DATABASE_URL is not configured",
            "commands": [],
        }
    if action == "weekly_report" and datetime.now(timezone.utc).weekday() != 6:
        return {
            "action": action,
            "status": "skipped",
            "reason": "Weekly report runs on Sundays",
            "commands": [],
        }
    command_results = [run_command(command, dry_run=dry_run) for command in action_commands(action)]
    status = "planned" if dry_run else ("passed" if all(
        result["status"] == "passed" for result in command_results
    ) else "failed")
    return {
        "action": action,
        "status": status,
        "commands": command_results,
    }


def save_report(report: dict[str, Any], path: Path = REPORT_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    previous: list[Any] = []
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("runs"), list):
                previous = loaded["runs"]
        except json.JSONDecodeError:
            previous = []
    payload = {"version": 1, "updated_at": report["finished_at"], "runs": (previous + [report])[-30:]}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    started_at = utc_now_iso()
    dry_run = os.environ.get("AGENT_DRY_RUN") == "1"
    test_result = run_action("test", dry_run=dry_run)
    if test_result["status"] == "failed":
        report = {
            "started_at": started_at,
            "finished_at": utc_now_iso(),
            "mode": "dry_run" if dry_run else "auto",
            "plan": ["test"],
            "status": "failed",
            "results": [test_result],
        }
        save_report(report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1

    plan = build_ai_plan()
    plan = [action for action in plan if action != "test"]
    results = [test_result]
    results.extend(run_action(action, dry_run=dry_run) for action in plan)
    failed = [result for result in results if result["status"] == "failed"]
    report = {
        "started_at": started_at,
        "finished_at": utc_now_iso(),
        "mode": "dry_run" if dry_run else "auto",
        "plan": ["test", *plan],
        "status": "failed" if failed else "passed",
        "results": results,
    }
    save_report(report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
