"""Generate and send weekly affiliate performance report to Telegram."""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import generate_with_gemini, kv_list_json, load_catalog, load_posts, send_telegram_message, storage_mode


def title_results(clicks: list[dict]) -> list[str]:
    counts: dict[str, dict[str, int]] = {}
    for c in clicks:
        slug, _, variant = str(c.get("sub") or "").rpartition(".")
        if c.get("ch") == "article" and slug and variant in ("a", "b"):
            counts.setdefault(slug, {"a": 0, "b": 0})[variant] += 1
    lines = []
    for slug, n in counts.items():
        total = n["a"] + n["b"]
        # below 100 clicks, or a gap within normal chance, no winner is named
        if total < 100 or abs(n["a"] - n["b"]) < 2 * total**0.5:
            verdict = "لا فائز بعد"
        else:
            verdict = "الأفضل: " + ("الأصلي" if n["a"] > n["b"] else "البديل")
        lines.append(f"• {slug}: الأصلي {n['a']} / البديل {n['b']} — {verdict}")
    return lines


def main() -> None:
    chat_id = (os.environ.get("TELEGRAM_CHAT_ID") or "").strip()
    bot_token = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    mode = storage_mode()
    catalog = load_catalog()
    posts = load_posts()

    clicks = kv_list_json("click:", scope="events", limit=20000) if mode != "none" else []
    convs = kv_list_json("conv:", scope="events", limit=5000) if mode != "none" else []
    valid_convs = [c for c in convs if not c.get("refunded")]
    rev = sum(float(c.get("revenue_usd") or 0) for c in valid_convs)

    by_prod: dict[str, int] = {}
    by_ch: dict[str, int] = {}
    for c in clicks:
        pid = str(c.get("product_id") or c.get("id") or "unknown")
        ch = str(c.get("ch") or "direct")
        by_prod[pid] = by_prod.get(pid, 0) + 1
        by_ch[ch] = by_ch.get(ch, 0) + 1

    active_cnt = sum(1 for x in catalog["items"] if x.get("active") is not False)
    top_prod = "\n".join(
        f"• {k}: {v} نقرة" for k, v in sorted(by_prod.items(), key=lambda x: -x[1])[:5]
    ) or "لا توجد نقرات مسجّلة بعد"
    top_ch = "\n".join(
        f"• {k}: {v}" for k, v in sorted(by_ch.items(), key=lambda x: -x[1])[:5]
    ) or "لا توجد قنوات مسجّلة بعد"

    msg = "\n".join(
        [
            "📊 التقرير الأسبوعي — مُختار",
            f"التخزين السحابي: {mode}",
            f"المنتجات النشطة: {active_cnt}/{len(catalog['items'])}",
            f"المنشورات التلقائية: {len(posts.get('posts', []))}",
            f"إجمالي النقرات: {len(clicks)}",
            f"التحويلات: {len(valid_convs)}",
            f"الإيرادات: ${rev:.2f}",
            "",
            "أكثر المنتجات نقراً:",
            top_prod,
            "",
            "النقرات حسب القناة:",
            top_ch,
        ]
    )

    tests = title_results(clicks)
    if tests:
        msg += "\n\n🔤 تجربة العناوين:\n" + "\n".join(tests)

    if len(clicks) >= 30:
        advice = generate_with_gemini(
            "اقترح تحسيناً واحداً عملياً بناءً على هذه الأرقام فقط، في 3 أسطر، دون افتراض ما ليس فيها:\n" + msg,
            max_tokens=2048,
        )
        if advice:
            msg += f"\n\n🧭 اقتراح الأسبوع:\n{advice}"
    else:
        msg += "\n\n🧭 البيانات قليلة (أقل من 30 نقرة) ولا تكفي لاقتراح موثوق."

    if bot_token and chat_id:
        sent = send_telegram_message(chat_id, msg, bot_token=bot_token)
        print(f"[report] Telegram send: {'OK' if sent else 'FAILED'}")
    else:
        print("[report] Telegram secrets not configured — printing report only:")
        print(msg)


if __name__ == "__main__":
    main()
