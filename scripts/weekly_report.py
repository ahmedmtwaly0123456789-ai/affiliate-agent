#!/usr/bin/env python3
"""
Weekly progress report — runs in GitHub Actions.
Fetches /api/admin/students + per-student reports from the deployed site,
writes Markdown + JSON into reports/, and optionally sends a Telegram summary.
"""
import json
import os
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = (os.environ.get("SITE_BASE_URL") or "").rstrip("/")
ADMIN_SECRET = os.environ.get("ADMIN_SECRET") or ""
TG_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN") or ""
TG_CHAT = os.environ.get("TELEGRAM_CHAT_ID") or ""
OUT = Path(__file__).resolve().parent.parent / "reports"


def api(path):
    req = urllib.request.Request(
        f"{BASE}/api/{path}",
        headers={"Authorization": f"Bearer {ADMIN_SECRET}"} if ADMIN_SECRET else {},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def send_telegram(text):
    if not (TG_TOKEN and TG_CHAT):
        return False
    body = json.dumps({"chat_id": TG_CHAT, "text": text}).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status == 200
    except Exception:
        return False


def main():
    if not BASE:
        print("SITE_BASE_URL not set — nothing to do.")
        return
    OUT.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    lines = [f"# التقرير الأسبوعي — {stamp}", ""]

    try:
        data = api("admin/students")
    except Exception as e:
        lines.append(f"تعذر جلب بيانات الطلاب: {e}")
        (OUT / f"weekly-{stamp}.md").write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return

    students = data.get("students", [])
    lines += [f"عدد الطلاب: **{len(students)}**", ""]
    summary_tg = [f"📊 التقرير الأسبوعي — {stamp}", f"عدد الطلاب: {len(students)}"]

    for s in students:
        lines.append(f"## {s['name']} ({s['grade']})")
        lines.append(
            f"- دروس متقنة: {s.get('masteredLessons', 0)} | قيد التعلم: {s.get('lessonsInProgress', 0)}"
        )
        lines.append(
            f"- آخر نتيجة: {s.get('lastScore') if s.get('lastScore') is not None else '—'}"
            f" | المتوسط: {s.get('avgScore') if s.get('avgScore') is not None else '—'}"
        )
        try:
            rep = api(f"admin/students/{s['id']}/report?subjectId=math-g6-national")
            weaknesses = rep.get("report", {}).get("weaknesses", [])
            if weaknesses:
                lines.append("- موضوعات تحتاج دعماً: " + "، ".join(w["lesson"] for w in weaknesses[:5]))
                summary_tg.append(
                    f"• {s['name']}: يحتاج دعماً في {len(weaknesses)} درساً ({weaknesses[0]['lesson']}…)"
                )
            else:
                lines.append("- لا نقاط ضعف ظاهرة ✅")
                summary_tg.append(f"• {s['name']}: أداء جيد بدون نقاط ضعف ظاهرة ✅")
        except Exception:
            lines.append("- تعذر توليد التقرير التفصيلي")
        lines.append("")

    md_path = OUT / f"weekly-{stamp}.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")
    (OUT / f"weekly-{stamp}.json").write_text(
        json.dumps(students, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\n".join(lines))
    print(f"\nSaved: {md_path}")
    if send_telegram("\n".join(summary_tg)):
        print("Telegram summary sent.")


if __name__ == "__main__":
    main()
