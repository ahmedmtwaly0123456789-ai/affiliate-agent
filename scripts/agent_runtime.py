"""Cloud-native agent runtime with Gemini tool-calling, delegation, memory, permissions, and self-evaluation."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
AGENTS_DIR = ROOT / ".github" / "agents"
MEMORY_PATH = ROOT / "data" / "agent_memory.json"
PERMISSIONS_PATH = ROOT / "data" / "agent_permissions.json"
REPORT_PATH = ROOT / "data" / "agent_runs.json"
sys.path.insert(0, str(ROOT / "scripts"))

from common import generate_with_gemini  # noqa: E402
from observability import append_trace, correlation_id
from safety_controls import check_kill_switch, check_quota, record_failure, record_success


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return default


def save_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_permissions() -> dict[str, list[str]]:
    default = {
        "affiliate-orchestrator": ["delegate", "read_memory", "write_memory", "run_tests"],
        "affiliate-deployment": ["run_tests", "sync_catalog", "db_migrate", "read_memory", "write_memory"],
        "affiliate-storage": ["run_tests", "read_memory", "write_memory"],
        "affiliate-testing": ["run_tests", "agent_eval", "read_memory", "write_memory", "monitor", "fix"],
        "affiliate-content": ["quality", "publish", "publish_approved", "social", "audience", "ab_hooks", "read_memory", "write_memory", "draft_article", "build_articles"],
        "affiliate-crm-b2b": ["run_tests", "db_migrate", "read_memory", "write_memory"],
        "affiliate-niche-seo": ["seo_niche", "audience", "ab_hooks", "read_memory", "write_memory"],
        "affiliate-compliance": ["quality", "read_memory", "write_memory"],
        "affiliate-performance": ["performance", "read_memory", "write_memory", "learn", "weekly_report"],
        "affiliate-campaigns": ["campaigns", "read_memory", "write_memory"],
        "affiliate-human-review": ["publish_approved", "read_memory", "write_memory"],
        "affiliate-knowledge": ["knowledge", "knowledge_engine", "experiment", "evidence", "read_memory", "write_memory", "assistant"],
        "affiliate-social-publisher": ["social", "quality", "read_memory", "write_memory"],
        "affiliate-audience-hooks": ["audience", "ab_hooks", "quality", "read_memory", "write_memory"],
        "affiliate-intent-hunter": ["intent", "read_memory", "write_memory"],
    }
    configured = load_json(PERMISSIONS_PATH, default)
    return configured if isinstance(configured, dict) else default


def load_agent_definitions() -> dict[str, dict[str, str]]:
    agents: dict[str, dict[str, str]] = {}
    for path in sorted(AGENTS_DIR.glob("*.agent.md")):
        text = path.read_text(encoding="utf-8")
        name = path.stem
        description = ""
        in_frontmatter = False
        lines = text.splitlines()
        for line in lines:
            if line.strip() == "---":
                in_frontmatter = not in_frontmatter
                continue
            if in_frontmatter and line.startswith("name:"):
                name = line.split(":", 1)[1].strip()
            if in_frontmatter and line.startswith("description:"):
                description = line.split(":", 1)[1].strip()
        agents[name] = {
            "description": description,
            "instructions": text,
            "path": str(path),
        }
    return agents


def load_memory(limit: int = 20) -> list[dict[str, Any]]:
    data = load_json(MEMORY_PATH, {"version": 1, "records": []})
    records = data.get("records", []) if isinstance(data, dict) else []
    return records[-limit:]


def slim(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: slim(v) for k, v in value.items() if k not in {"stdout", "stderr"}}
    if isinstance(value, list):
        return [slim(v) for v in value]
    return value


def append_memory(agent: str, kind: str, content: Any) -> None:
    content = slim(content)
    data = load_json(MEMORY_PATH, {"version": 1, "records": []})
    records = data.get("records", []) if isinstance(data, dict) else []
    records.append({
        "time": utc_now_iso(),
        "agent": agent,
        "kind": kind,
        "content": content,
    })
    data = {"version": 1, "updated_at": utc_now_iso(), "records": records[-100:]}
    save_json(MEMORY_PATH, data)


TOOL_COMMANDS = {
    "run_tests": [
        ["npm", "run", "check"],
        ["npm", "run", "test:node"],
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py", "-v"],
    ],
    "sync_catalog": [
        [sys.executable, "scripts/discover_products.py"],
        [sys.executable, "scripts/sync_catalog.py"],
    ],
    "publish": [[sys.executable, "scripts/generate_and_publish.py"]],
    "learn": [[sys.executable, "scripts/learn_weights.py"]],
    "monitor": [[sys.executable, "scripts/monitor_products.py"]],
    "weekly_report": [[sys.executable, "scripts/weekly_report.py"]],
    "db_migrate": [["npm", "run", "db:migrate"]],
    "seo_niche": [[sys.executable, "scripts/seo_agent.py"]],
    "quality": [[sys.executable, "scripts/content_quality.py"]],
    "knowledge": [[sys.executable, "scripts/knowledge_updater.py"]],
    "performance": [[sys.executable, "scripts/performance_agent.py"]],
    "campaigns": [[sys.executable, "scripts/campaign_agent.py"]],
    "publish_approved": [[sys.executable, "scripts/publish_approved.py"]],
    "social": [[sys.executable, "scripts/social_publisher.py"]],
    "audience": [[sys.executable, "scripts/audience_agent.py"]],
    "ab_hooks": [[sys.executable, "scripts/ab_hooks.py"]],
    "experiment": [[sys.executable, "scripts/experiment_engine.py"]],
    "knowledge_engine": [[sys.executable, "scripts/knowledge_engine.py"]],
    "evidence": [[sys.executable, "scripts/evidence_registry.py"]],
    "agent_eval": [[sys.executable, "scripts/agent_eval.py"]],
    "intent": [[sys.executable, "scripts/intent_hunter.py"]],
}

FALLBACK_TOOLS = {
    "affiliate-deployment": "sync_catalog",
    "affiliate-storage": "run_tests",
    "affiliate-testing": "run_tests",
    "affiliate-content": "quality",
    "affiliate-crm-b2b": "db_migrate",
    "affiliate-niche-seo": "seo_niche",
    "affiliate-compliance": "quality",
    "affiliate-performance": "performance",
    "affiliate-campaigns": "campaigns",
    "affiliate-human-review": "publish_approved",
    "affiliate-knowledge": "knowledge",
    "affiliate-social-publisher": "social",
    "affiliate-audience-hooks": "audience",
    "affiliate-intent-hunter": "intent",
}


def tool_declarations() -> list[dict[str, Any]]:
    declarations = []
    for name in sorted(TOOL_COMMANDS):
        # Gemini rejects an object schema with no properties, so omit "parameters"
        declarations.append({
            "name": name,
            "description": f"Run the {name} automation tool.",
        })
    declarations.extend([
        {
            "name": "delegate",
            "description": "Delegate a task to a specialized agent.",
            "parameters": {
                "type": "object",
                "properties": {
                    "agent": {"type": "string"},
                    "task": {"type": "string"},
                },
                "required": ["agent", "task"],
            },
        },
        {
            "name": "read_memory",
            "description": "Read recent agent memory.",
        },
        {
            "name": "write_memory",
            "description": "Write a durable agent memory record.",
            "parameters": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["kind", "content"],
            },
        },
    ])
    return declarations


SECRET_NAME_RE = re.compile(r"(TOKEN|KEY|SECRET|PASSWORD|DATABASE_URL|WEBHOOK_URL|_API_)")


def test_environment() -> dict[str, str]:
    """Tests run code that agents may have changed, so they get no credentials."""
    return {name: value for name, value in os.environ.items() if not SECRET_NAME_RE.search(name)}


def execute_command(command: list[str], env: dict[str, str] | None = None) -> dict[str, Any]:
    started_at = utc_now_iso()
    try:
        result = subprocess.run(command, cwd=ROOT, check=False, capture_output=True, text=True, env=env)
        return {
            "command": command,
            "started_at": started_at,
            "finished_at": utc_now_iso(),
            "status": "passed" if result.returncode == 0 else "failed",
            "exit_code": result.returncode,
            "stdout": result.stdout[-4000:],
            "stderr": result.stderr[-4000:],
        }
    except OSError as error:
        return {
            "command": command,
            "started_at": started_at,
            "finished_at": utc_now_iso(),
            "status": "failed",
            "error": str(error),
        }


def execute_tool(name: str, args: dict[str, Any] | None = None, agent: str = "affiliate-orchestrator") -> dict[str, Any]:
    args = args or {}
    permissions = load_permissions()
    allowed = permissions.get(agent, [])
    started = time.monotonic()
    correlation = correlation_id()
    enabled, pause_reason = check_kill_switch()
    # tests are read-only and are how the system recovers, so a failure pause does not block them
    if not enabled and (name != "run_tests" or pause_reason == "AUTOMATION_ENABLED=0"):
        append_trace(correlation=correlation, agent=agent, tool=name, status="paused", duration_ms=0)
        return {"status": "paused", "reason": pause_reason}
    if name not in allowed:
        append_trace(correlation=correlation, agent=agent, tool=name, status="denied", duration_ms=0)
        return {"status": "denied", "error": f"{agent} lacks permission for {name}"}
    if name in TOOL_COMMANDS:
        if name != "run_tests":
            ok, quota_reason = check_quota("agent_run")
            if not ok:
                return {"status": "paused", "reason": quota_reason}
        if name == "db_migrate" and not os.environ.get("DATABASE_URL"):
            return {"status": "skipped", "reason": "DATABASE_URL is not configured"}
        env = test_environment() if name == "run_tests" else None
        results = [execute_command(command, env) for command in TOOL_COMMANDS[name]]
        result = {
            "status": "passed" if all(item["status"] == "passed" for item in results) else "failed",
            "commands": results,
        }
        append_trace(
            correlation=correlation,
            agent=agent,
            tool=name,
            status=result["status"],
            duration_ms=int((time.monotonic() - started) * 1000),
            metadata={"commands": len(results)},
        )
        if result["status"] == "passed":
            record_success()
        else:
            record_failure()
        return result
    if name == "read_memory":
        result = {"status": "passed", "memory": load_memory()}
        append_trace(correlation=correlation, agent=agent, tool=name, status="passed", duration_ms=int((time.monotonic() - started) * 1000))
        return result
    if name == "write_memory":
        append_memory(agent, str(args.get("kind", "note")), args.get("content", ""))
        append_trace(correlation=correlation, agent=agent, tool=name, status="passed", duration_ms=int((time.monotonic() - started) * 1000))
        return {"status": "passed"}
    if name == "delegate":
        target = str(args.get("agent", "")).strip()
        task = str(args.get("task", "")).strip()
        result = run_specialized_agent(target, task)
        append_trace(correlation=correlation, agent=agent, tool=name, status=result["status"], duration_ms=int((time.monotonic() - started) * 1000))
        return result
    return {"status": "failed", "error": f"Unknown tool: {name}"}


def gemini_tool_call(prompt: str, declarations: list[dict[str, Any]], contents: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    keys = [key for key in (os.environ.get("GEMINI_API_KEY"), os.environ.get("GEMINI_API_KEY_FALLBACK")) if key]
    if not keys:
        return {"type": "text", "text": "", "error": "GEMINI_API_KEY is not set"}
    error = "empty response"
    model = os.environ.get("GEMINI_MODEL") or "gemini-3.8-flash"
    message_contents = contents or [{"role": "user", "parts": [{"text": prompt}]}]
    body = {
        "contents": message_contents,
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 2048},
    }
    if declarations:
        body["tools"] = [{"functionDeclarations": declarations}]
    for api_key in keys:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{urllib.parse.quote(model)}:generateContent?key={urllib.parse.quote(api_key)}"
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as response:
                data = json.loads(response.read().decode("utf-8"))
            parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            for part in parts:
                if "functionCall" in part:
                    return {"type": "function", "function": part["functionCall"]}
                if part.get("text"):
                    return {"type": "text", "text": part["text"]}
        except urllib.error.HTTPError as exc:
            # keep the reason (never the key): the report is committed to a public repository
            detail = exc.read().decode("utf-8", errors="ignore")
            for secret in keys:
                detail = detail.replace(secret, "[redacted]")
            error = f"HTTP {exc.code}: {' '.join(detail.split())[:300]}"
        except (urllib.error.URLError, json.JSONDecodeError, TimeoutError, OSError) as exc:
            error = type(exc).__name__
    print(f"[agent] Gemini call failed: {error}", file=sys.stderr)
    if not declarations and not contents:
        from common import generate_with_zai

        backup = generate_with_zai(prompt, 0.2, 2048)
        if backup:
            print("[agent] Answered by the z.ai backup.", file=sys.stderr)
            return {"type": "text", "text": backup, "backup": "z.ai"}
    return {"type": "text", "text": "", "error": error}


def evaluate_result(result: dict[str, Any], task: str) -> dict[str, Any]:
    status = result.get("status")
    if status == "failed":
        return {"passed": False, "reason": "Tool execution failed"}
    if status == "denied":
        return {"passed": False, "reason": "Permission denied"}
    if status == "skipped":
        return {"passed": True, "reason": "Optional dependency unavailable"}
    if status == "passed" and result.get("commands"):
        failed = [item for item in result["commands"] if item.get("status") == "failed"]
        if failed:
            return {"passed": False, "reason": "One or more commands failed"}
    if not task.strip():
        return {"passed": False, "reason": "Task is empty"}
    return {"passed": True, "reason": "Result is internally consistent"}


def run_specialized_agent(agent_name: str, task: str, max_retries: int = 1) -> dict[str, Any]:
    definitions = load_agent_definitions()
    definition = definitions.get(agent_name)
    if not definition:
        return {"status": "failed", "error": f"Unknown agent: {agent_name}"}
    permissions = load_permissions()
    allowed = permissions.get(agent_name, [])
    declarations = [
        declaration
        for declaration in tool_declarations()
        if declaration["name"] in allowed
    ]
    memory = load_memory()
    prompt = "\n".join([
        definition["instructions"],
        "المهمة:",
        task,
        "الذاكرة الحديثة:",
        json.dumps(memory, ensure_ascii=False),
        "نفذ الأدوات المسموحة فقط. أعد نتيجة واضحة.",
    ])
    attempts = []
    for attempt in range(max_retries + 1):
        call = gemini_tool_call(prompt, declarations)
        if call["type"] == "text":
            fallback_tool = FALLBACK_TOOLS.get(agent_name)
            if fallback_tool and fallback_tool in allowed:
                tool_result = execute_tool(fallback_tool, agent=agent_name)
                result = {
                    "status": tool_result.get("status", "failed"),
                    "summary": f"Deterministic fallback executed {fallback_tool}",
                    "tool_calls": [{"name": fallback_tool, "result": tool_result}],
                }
            else:
                result = {"status": "passed", "summary": call["text"], "tool_calls": []}
        else:
            function = call["function"]
            tool_name = str(function.get("name", ""))
            tool_args = function.get("args", {})
            tool_result = execute_tool(tool_name, tool_args, agent=agent_name)
            result = {
                "status": tool_result.get("status", "failed"),
                "summary": f"Executed {tool_name}",
                "tool_calls": [{"name": tool_name, "args": tool_args, "result": tool_result}],
            }
        evaluation = evaluate_result(result, task)
        attempts.append({"attempt": attempt + 1, "result": result, "evaluation": evaluation})
        if evaluation["passed"]:
            append_memory(agent_name, "result", {"task": task, "result": result, "evaluation": evaluation})
            return {"status": "passed", "agent": agent_name, "task": task, "attempts": attempts}
        prompt = f"{prompt}\nفشلت المحاولة السابقة: {evaluation['reason']}. صحح التنفيذ وأعد المحاولة."
    append_memory(agent_name, "failure", {"task": task, "attempts": attempts})
    return {"status": "failed", "agent": agent_name, "task": task, "attempts": attempts}


def run_orchestrator(task: str) -> dict[str, Any]:
    definitions = load_agent_definitions()
    agents = [
        f"{name}: {definition['description']}"
        for name, definition in definitions.items()
    ]
    prompt = "\n".join([
        "أنت منسق وكلاء.",
        "اختر الوكيل المناسب وقم بتفويض المهمة باستخدام tool delegate.",
        "لا تنفذ أوامر shell مباشرة.",
        "الوكلاء:",
        *agents,
        "المهمة:",
        task,
    ])
    declarations = [
        declaration
        for declaration in tool_declarations()
        if declaration["name"] in load_permissions().get("affiliate-orchestrator", [])
    ]
    call = gemini_tool_call(prompt, declarations)
    if call["type"] == "text":
        fallback_agent = "affiliate-testing"
        fallback_task = "Run all project tests and report failures."
        result = run_specialized_agent(fallback_agent, fallback_task)
        return {"status": result["status"], "mode": "fallback", "reason": call.get("error", "no tool call"), "result": result}
    function = call["function"]
    if function.get("name") != "delegate":
        return {"status": "failed", "error": "Orchestrator did not delegate"}
    result = run_specialized_agent(
        str(function.get("args", {}).get("agent", "")),
        str(function.get("args", {}).get("task", "")),
    )
    return {"status": result["status"], "mode": "gemini", "result": result}


def save_report(report: dict[str, Any]) -> None:
    data = load_json(REPORT_PATH, {"version": 1, "runs": []})
    runs = data.get("runs", []) if isinstance(data, dict) else []
    runs.append(report)
    save_json(REPORT_PATH, {"version": 1, "updated_at": report["finished_at"], "runs": runs[-30:]})


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", default="", help="delegate one ad-hoc task instead of running the scheduled cycle")
    parser.add_argument("--slot", choices=["morning", "evening", "check"], default="morning")
    parser.add_argument("--mode", choices=["cloud", "local"], default="cloud")
    args = parser.parse_args()
    started_at = utc_now_iso()
    if args.task:
        result = run_orchestrator(args.task)
    else:
        from agent_jobs import run_cycle

        result = run_cycle(args.slot)
    report = {
        "started_at": started_at,
        "finished_at": utc_now_iso(),
        "mode": args.mode,
        "task": args.task or f"{args.slot} cycle",
        "status": result["status"],
        "result": result,
    }
    save_report(report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    sys.modules.setdefault("agent_runtime", sys.modules[__name__])
    raise SystemExit(main())
