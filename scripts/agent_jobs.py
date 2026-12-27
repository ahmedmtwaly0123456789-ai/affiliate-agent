"""The orchestrator's daily cycle: every scheduled job is run by its owning agent.

The list of jobs is fixed in code, so no job depends on what the model answers.
Gemini is asked once per morning cycle to review the results. When it is not
available (quota), the jobs still run through their scripts and the admin is told.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import agent_runtime as runtime
from ai_common import notify_admin
from safety_controls import check_kill_switch

SUNDAY, MONDAY = 6, 0
ALL_SLOTS = ("morning", "evening", "check")

# Order matters: content is synced before it is published, errors are found before they are fixed.
# (job, owning agent, kind, target, slots, weekday or None, runs even if tests fail or content is paused)
JOBS = [
    ("sync_catalog", "affiliate-deployment", "workflow", "sync_catalog.yml", ("morning",), None, False),
    ("intent", "affiliate-intent-hunter", "tool", "intent", ("morning", "evening"), None, False),
    ("learn", "affiliate-performance", "workflow", "self_learning.yml", ("morning",), SUNDAY, False),
    ("publish", "affiliate-content", "workflow", "auto_publish.yml", ("morning", "evening"), None, False),
    ("weekly_report", "affiliate-performance", "workflow", "weekly_clicks_report.yml", ("morning",), SUNDAY, False),
    ("draft_article", "affiliate-content", "workflow", "draft_article.yml", ("morning",), MONDAY, False),
    ("build_articles", "affiliate-content", "workflow", "build_articles.yml", ("morning",), MONDAY, False),
    ("assistant", "affiliate-knowledge", "workflow", "ai_assistant.yml", ("morning",), MONDAY, False),
    ("monitor", "affiliate-testing", "workflow", "agents_monitor.yml", ("morning", "check"), None, True),
    ("fix", "affiliate-testing", "workflow", "agents_fix.yml", ("morning", "check"), None, True),
    ("social", "affiliate-social-publisher", "tool", "social", ("morning",), None, False),
    ("publish_approved", "affiliate-human-review", "tool", "publish_approved", ("morning",), None, False),
    ("knowledge", "affiliate-knowledge", "tool", "knowledge", ("morning",), None, False),
]


def due_jobs(slot: str, weekday: int) -> list[tuple]:
    return [job for job in JOBS if slot in job[4] and job[5] in (None, weekday)]


def gh(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], cwd=runtime.ROOT, capture_output=True, text=True, timeout=120)


def run_workflow(workflow: str, timeout: int = 1800, poll: int = 15) -> dict[str, Any]:
    """Start a workflow and wait for it: the repo-writes group keeps only one pending run."""
    ref = os.environ.get("GITHUB_REF_NAME") or "main"
    since = (datetime.now(timezone.utc) - timedelta(seconds=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    started = gh("workflow", "run", workflow, "--ref", ref)
    if started.returncode:
        return {"status": "failed", "error": started.stderr.strip()[:300]}
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        time.sleep(poll)
        listed = gh("run", "list", "--workflow", workflow, "--event", "workflow_dispatch", "--limit", "5",
                    "--json", "createdAt,status,conclusion,url")
        if listed.returncode:
            continue
        runs = sorted((r for r in json.loads(listed.stdout or "[]") if r["createdAt"] >= since), key=lambda r: r["createdAt"])
        if runs and runs[0]["status"] == "completed":
            status = "passed" if runs[0]["conclusion"] == "success" else "failed"
            return {"status": status, "conclusion": runs[0]["conclusion"], "url": runs[0]["url"]}
    return {"status": "failed", "error": "timed out waiting for the run"}


def pull_latest() -> None:
    """Bring in what the dispatched jobs committed before running local tools."""
    ref = os.environ.get("GITHUB_REF_NAME")
    if ref:
        subprocess.run(["git", "pull", "--rebase", "--autostash", "origin", ref], cwd=runtime.ROOT, check=False)


def review(outcomes: list[dict[str, Any]]) -> tuple[str, str]:
    """One Gemini call. Returns (advice, error)."""
    definition = runtime.load_agent_definitions().get("affiliate-orchestrator", {})
    rows = [{k: o.get(k) for k in ("job", "agent", "status", "reason", "error")} for o in outcomes]
    prompt = "\n".join([
        definition.get("instructions", ""),
        "هذه نتائج دورة اليوم. اكتب تقريراً عربياً قصيراً (خمسة أسطر على الأكثر): ما الذي فشل أو تُخطي، وما الإجراء المقترح.",
        "لا تخترع نتائج غير موجودة.",
        json.dumps(rows, ensure_ascii=False),
    ])
    call = runtime.gemini_tool_call(prompt, [])
    text = call.get("text", "").strip() if call.get("type") == "text" else ""
    return text, "" if text else str(call.get("error", "empty response"))


def run_cycle(slot: str) -> dict[str, Any]:
    weekday = datetime.now(timezone.utc).weekday()
    permissions = runtime.load_permissions()
    enabled, pause_reason = check_kill_switch()
    outcomes: list[dict[str, Any]] = []
    tests_ok = True

    if slot != "evening":
        tests = runtime.execute_tool("run_tests", agent="affiliate-testing")
        tests_ok = tests.get("status") == "passed"
        outcomes.append({"job": "run_tests", "agent": "affiliate-testing", "status": tests.get("status"), "reason": tests.get("reason")})

    pulled = False
    for name, agent, kind, target, _slots, _day, always in due_jobs(slot, weekday):
        outcome: dict[str, Any] = {"job": name, "agent": agent}
        allowed = permissions.get(agent, [])
        if os.environ.get("AUTOMATION_ENABLED", "1") == "0":
            outcome.update(status="paused", reason="AUTOMATION_ENABLED=0")
        elif not always and not enabled:
            outcome.update(status="paused", reason=pause_reason)
        elif not always and not tests_ok:
            outcome.update(status="skipped", reason="tests failed")
        elif name not in allowed:
            outcome.update(status="denied", reason=f"{agent} lacks permission for {name}")
        elif kind == "workflow":
            outcome.update(run_workflow(target))
        else:
            if not pulled:
                pull_latest()
                pulled = True
            result = runtime.execute_tool(target, agent=agent)
            outcome.update(status=result.get("status"), reason=result.get("reason") or result.get("error"))
        print(f"[orchestrator] {name} ({agent}): {outcome['status']}", flush=True)
        outcomes.append(outcome)
        runtime.append_memory(agent, "job", {"job": name, "status": outcome["status"]})

    if not pulled:
        pull_latest()
    failed = [o for o in outcomes if o["status"] in {"failed", "denied"}]
    report: dict[str, Any] = {"slot": slot, "mode": "scripts", "jobs": outcomes, "status": "failed" if failed else "passed"}

    # The evening cycle only publishes, so it spends no extra request.
    if slot == "evening":
        if failed:
            notify_admin("🚨 المنسق: فشل " + "، ".join(o["job"] for o in failed))
        return report

    advice, error = review(outcomes)
    lines = [f"🤖 دورة الوكلاء ({slot})"]
    lines += [f"• {o['job']}: {o['status']}" for o in outcomes]
    if advice:
        report.update(mode="ai", advice=advice)
        lines += ["", advice]
    else:
        report["ai_error"] = error
        reason = "انتهت حصة Gemini" if "429" in error else "Gemini غير متاح"
        lines += ["", f"⚠️ {reason}: نُفذت المهام بالسكربتات دون مراجعة الذكاء الاصطناعي."]
    notify_admin("\n".join(lines))
    return report
