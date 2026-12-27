#!/usr/bin/env python3
"""Validate curriculum JSON files: structure + answer integrity."""
import json
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "curricula"
VALID_KINDS = {"mcq", "truefalse", "short"}


def fail(msg):
    print(f"❌ {msg}")
    sys.exit(1)


def main():
    files = sorted(DATA.glob("*.json"))
    if not files:
        fail("No curriculum files found")

    total_units = total_lessons = total_questions = 0
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:
            fail(f"{f.name}: invalid JSON — {e}")

        for key in ("id", "name", "grade", "curriculum", "units"):
            if key not in data:
                fail(f"{f.name}: missing key '{key}'")

        for unit in data["units"]:
            total_units += 1
            if "id" not in unit or "title" not in unit or "lessons" not in unit:
                fail(f"{f.name}: unit missing id/title/lessons")
            for lesson in unit["lessons"]:
                total_lessons += 1
                for key in ("id", "title", "summary", "content", "skills"):
                    if key not in lesson:
                        fail(f"{f.name} / {lesson.get('id', '?')}: missing key '{key}'")
                ids = set()
                for q in lesson.get("questions", []):
                    total_questions += 1
                    if q["kind"] not in VALID_KINDS:
                        fail(f"{q['id']}: invalid kind {q['kind']}")
                    if not str(q.get("prompt", "")).strip():
                        fail(f"{q['id']}: empty prompt")
                    if not str(q.get("answer", "")).strip() and q.get("answer") not in (0,):
                        fail(f"{q['id']}: missing answer")
                    if not str(q.get("explanation", "")).strip():
                        fail(f"{q['id']}: missing explanation")
                    if q["kind"] == "mcq" and q["answer"] not in q.get("options", []):
                        fail(f"{q['id']}: mcq answer not in options: {q['answer']} ∉ {q.get('options')}")
                    if not 1 <= int(q.get("difficulty", 0)) <= 3:
                        fail(f"{q['id']}: difficulty out of range")
                    if q["id"] in ids:
                        fail(f"{q['id']}: duplicate question id in lesson")
                    ids.add(q["id"])

    print(f"✅ curricula OK: {len(files)} file(s), {total_units} units, {total_lessons} lessons, {total_questions} questions")


if __name__ == "__main__":
    main()
