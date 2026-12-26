"""Merge an approved, tested patch into main, or explain on the issue why not."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from shared import LESSONS_PATH, ROOT, redact

from ai_common import notify_admin


def sh(*cmd: str) -> None:
    subprocess.run(cmd, cwd=ROOT, check=True)


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def one_line(text: str, limit: int = 200) -> str:
    return " ".join(redact(text).split())[:limit]


def should_merge(result: dict, review: dict, tests: str) -> bool:
    return bool(result.get("changed")) and tests == "success" and review.get("approve") is True


def record_lesson(text: str) -> None:
    with LESSONS_PATH.open("a", encoding="utf-8") as out:
        out.write(f"- {datetime.now(timezone.utc).date()} {one_line(text)}\n")
    sh("git", "add", "data/lessons.md")


def code_moved() -> bool:
    """True when main received code changes that the tests never saw."""
    sh("git", "fetch", "-q", "origin", "main")
    paths = ["api", "lib", "scripts", "tests", "public/*.js", "package.json"]
    return subprocess.run(["git", "diff", "--quiet", "HEAD", "origin/main", "--", *paths], cwd=ROOT).returncode != 0


def main() -> None:
    work, number, tests = Path(sys.argv[1]), str(int(sys.argv[2])), sys.argv[3]
    result, review = load(work / "result.json"), load(work / "review.json")
    sh("gh", "issue", "edit", number, "--add-label", "agent-tried")

    if not should_merge(result, review, tests):
        note = f"لم أدمج إصلاحاً.\n\nالتشخيص: {result.get('diagnosis', '-')}\nالاختبارات: {tests}\nالمراجع: {review.get('notes', '-')}"
        sh("gh", "issue", "comment", number, "--body", redact(note)[:6000])
        if result.get("changed"):
            record_lesson(f"(#{number}) رُفض إصلاح: الاختبارات {tests}، المراجع: {review.get('notes', '-')}")
            sh("git", "commit", "-m", f"chore(agents): lesson from #{number}")
            sh("git", "pull", "--rebase", "origin", "main")
            sh("git", "push", "origin", "HEAD:main")
        notify_admin(f"🛠 البلاغ #{number} لم يُصلح تلقائياً. التفاصيل في صفحة البلاغ.")
        return

    if code_moved():
        print("[publish] main changed during the run; retrying next cycle.")
        sh("gh", "issue", "edit", number, "--remove-label", "agent-tried")
        return
    sh("git", "apply", "--index", str(work / "fix.patch"))
    record_lesson(f"(#{number}) {result.get('lesson', '')}")
    sh("git", "commit", "-m", f"fix: agent fix for #{number}")
    sh("git", "pull", "--rebase", "origin", "main")
    sh("git", "push", "origin", "HEAD:main")
    body = f"دُمج الإصلاح تلقائياً بعد نجاح الاختبارات.\n\nالتشخيص: {result.get('diagnosis')}\nالمراجع: {review.get('notes')}\nللتراجع: git revert للالتزام «fix: agent fix for #{number}»."
    sh("gh", "issue", "close", number, "--comment", redact(body)[:6000])
    sh("gh", "workflow", "run", "ci_check.yml", "--ref", "main")
    notify_admin(f"✅ دُمج إصلاح تلقائي للبلاغ #{number}: {one_line(str(result.get('diagnosis')))}")


if __name__ == "__main__":
    main()
