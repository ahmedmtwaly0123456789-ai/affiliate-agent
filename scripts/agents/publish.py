"""Turn an approved, tested patch into a pull request, or explain on the issue why not."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from shared import LESSONS_PATH, ROOT, redact


def sh(*cmd: str) -> None:
    subprocess.run(cmd, cwd=ROOT, check=True)


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def one_line(text: str, limit: int = 200) -> str:
    return " ".join(redact(text).split())[:limit]


def main() -> None:
    work, number, tests = Path(sys.argv[1]), str(int(sys.argv[2])), sys.argv[3]
    result, review = load(work / "result.json"), load(work / "review.json")
    sh("gh", "issue", "edit", number, "--add-label", "agent-tried")
    if not (result.get("changed") and tests == "success" and review.get("approve")):
        note = f"لم أفتح إصلاحاً.\n\nالتشخيص: {result.get('diagnosis', '-')}\nالاختبارات: {tests}\nالمراجع: {review.get('notes', '-')}"
        sh("gh", "issue", "comment", number, "--body", redact(note)[:6000])
        return
    branch = f"agent/fix-{number}"
    sh("git", "checkout", "-b", branch)
    sh("git", "apply", "--index", str(work / "fix.patch"))
    day = datetime.now(timezone.utc).date()
    with LESSONS_PATH.open("a", encoding="utf-8") as out:
        out.write(f"- {day} (#{number}): {one_line(result.get('lesson', ''))}\n")
    sh("git", "add", "data/lessons.md")
    sh("git", "commit", "-m", f"fix: agent proposal for #{number}")
    sh("git", "push", "--force", "origin", branch)
    body = f"يعالج #{number}\n\nالتشخيص: {result.get('diagnosis')}\nالمراجع: {review.get('notes')}\nالاختبارات: ناجحة في بيئة دون مفاتيح.\n\nاقرأ التعديل قبل الدمج."
    sh("gh", "pr", "create", "--base", "main", "--head", branch, "--title", f"إصلاح مقترح للبلاغ #{number}", "--body", redact(body)[:6000])


if __name__ == "__main__":
    main()
