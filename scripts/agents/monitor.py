"""Monitor agent: runs checks and opens one GitHub issue per new problem."""

from __future__ import annotations

import json
import os
import subprocess
import urllib.request
from datetime import datetime, timedelta, timezone

from shared import ROOT, redact

from ai_common import notify_admin

LABEL = "agent-bug"
IGNORED_WORKFLOWS = {"Agents: Fix", "Agents: Monitor", "Alert on Workflow Failure"}


def run(cmd: list[str], env: dict | None = None) -> tuple[int, str]:
    done = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=300)
    return done.returncode, done.stdout + done.stderr


def check_tests() -> list[tuple[str, str]]:
    clean = {"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", "")}
    problems = []
    for title, cmd in (
        ("فشل فحص JavaScript", ["npm", "run", "check"]),
        ("فشل اختبارات Node", ["npm", "run", "test:node"]),
        ("فشل اختبارات Python", ["python", "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py"]),
    ):
        code, output = run(cmd, env=clean)
        if code:
            problems.append((title, output[-4000:]))
    return problems


def fetch(url: str) -> str:
    with urllib.request.urlopen(url, timeout=20) as resp:
        return resp.read(200_000).decode("utf-8", errors="ignore")


def check_site() -> list[tuple[str, str]]:
    base = (os.environ.get("SITE_BASE_URL") or "").rstrip("/")
    if not base:
        return []
    problems = []
    for path in ("/", "/api/health", "/api/catalog", "/api/feed"):
        try:
            fetch(base + path)
        except Exception as exc:
            problems.append((f"الموقع لا يستجيب: {path}", str(exc)))
    return problems


def check_bot() -> list[tuple[str, str]]:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        return []
    try:
        info = json.loads(fetch(f"https://api.telegram.org/bot{token}/getWebhookInfo")).get("result", {})
    except Exception:
        return []
    recent = info.get("last_error_date", 0) > datetime.now(timezone.utc).timestamp() - 86400
    return [("خطأ في Webhook تيليجرام", str(info.get("last_error_message")))] if recent else []


def check_workflows() -> list[tuple[str, str]]:
    code, output = run(["gh", "run", "list", "--status", "failure", "--limit", "20", "--json", "databaseId,workflowName,createdAt"])
    if code:
        return []
    since = datetime.now(timezone.utc) - timedelta(days=1)
    problems: dict[str, str] = {}
    for item in json.loads(output or "[]"):
        name = item["workflowName"]
        when = datetime.fromisoformat(item["createdAt"].replace("Z", "+00:00"))
        if when < since or name in IGNORED_WORKFLOWS or name in problems:
            continue
        problems[name] = run(["gh", "run", "view", str(item["databaseId"]), "--log-failed"])[1][-4000:]
    return [(f"فشل المهمة: {name}", log) for name, log in problems.items()]


def main() -> None:
    problems = check_tests() + check_site() + check_bot() + check_workflows()
    run(["gh", "label", "create", LABEL, "--force"])
    run(["gh", "label", "create", "agent-tried", "--force"])
    code, output = run(["gh", "issue", "list", "--label", LABEL, "--state", "open", "--limit", "100", "--json", "title"])
    if code:
        raise SystemExit(f"Cannot read issues (are Issues enabled?): {output}")
    open_titles = {i["title"] for i in json.loads(output or "[]")}
    opened = []
    for title, detail in problems:
        if title in open_titles:
            continue
        body = "```\n" + redact(detail).replace("```", "'''") + "\n```"
        code, out = run(["gh", "issue", "create", "--title", title, "--label", LABEL, "--body", body])
        if code == 0:
            opened.append(f"• {title}\n{out.strip().splitlines()[-1]}")
    if opened:
        notify_admin("🔎 وكيل المراقبة وجد:\n" + "\n".join(opened))
    print(f"[monitor] problems={len(problems)} new_issues={len(opened)}")


if __name__ == "__main__":
    main()
