"""Generate a fresh affiliate review post and publish across Web/RSS/Telegram/Webhook/Discord."""

from __future__ import annotations

import os
import json
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (
    DEFAULT_DISCLOSURE_AR,
    generate_with_gemini,
    get_site_base_url,
    load_catalog,
    load_posts,
    post_webhook_json,
    regenerate_feeds,
    save_posts,
    send_telegram_message,
    utc_now_iso,
)
from content_quality import quality_gate
from safety_controls import claim_publish, finish_publish, record_failure, record_success

ANGLES = [
    ("مراجعة مختصرة", "اكتب مراجعة صريحة ومختصرة من 4-6 أسطر تشرح لمن يناسب المنتج."),
    ("ميزة وملاحظة", "قدّم المنتج بأسلوب مباشر يوضح أقوى ميزة وملاحظة واقعية قبل الشراء."),
    ("ترشيح اليوم", "اكتب ترشيحاً مشوّقاً وخفيفاً يبدأ بمشكلة شائعة ويقدم المنتج كحل عملي."),
    ("دليل سريع", "قدّم المنتج في شكل نقاط سريعة تساعد القارئ على اتخاذ قرار واعٍ."),
]


def pick_next_product(items: list[dict[str, Any]], posts: list[dict[str, Any]]) -> dict[str, Any] | None:
    active = [x for x in items if x.get("active") is not False]
    if not active:
        return None
    recent_ids = [str(p.get("product_id")) for p in posts[: len(active) - 1]] if len(active) > 1 else []
    candidates = [x for x in active if str(x.get("id")) not in recent_ids]
    pool = candidates or active
    pool.sort(key=lambda x: float(x.get("dynamic_score") or 1.0), reverse=True)
    return pool[0]


def build_template_post(product: dict[str, Any], track_url: str, angle_label: str) -> str:
    price = f" ({product.get('price_display')})" if product.get("price_display") else ""
    lines = [
        f"{angle_label}: {product.get('name')}{price}",
        "",
        product.get("description") or "",
        f"✅ ميزة: {product.get('pro') or '-'}",
        f"⚠️ ملاحظة: {product.get('con') or '-'}",
        "",
        f"🔗 التفاصيل والرابط المباشر:\n{track_url}",
        "",
        DEFAULT_DISCLOSURE_AR,
    ]
    return "\n".join(line for line in lines if line is not None).strip()


def main() -> None:
    if os.environ.get("AUTOMATION_ENABLED", "1") == "0":
        print("[publish] Automation disabled by kill switch.")
        return
    catalog = load_catalog()
    posts_data = load_posts()
    existing_posts = posts_data.get("posts", [])

    product = pick_next_product(catalog.get("items", []), existing_posts)
    if not product:
        print("[publish] No active products found in catalog.json.")
        return

    base_url = get_site_base_url()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M")
    post_id = f"post-{product['id']}-{stamp}"
    angle_label, angle_instruction = ANGLES[len(existing_posts) % len(ANGLES)]
    track_url = f"{base_url}/api/r?id={urllib.parse.quote(str(product['id']))}&ch=tg_channel&sub={urllib.parse.quote(post_id)}"

    prompt = "\n".join(
        [
            "أنت كاتب محتوى تسويقي محترف وأمين باللغة العربية.",
            angle_instruction,
            "التزم بالحقيقة ولا تخترع أرقاماً أو وعوداً مبالغ فيها.",
            "لا تستخدم تنسيق Markdown معقد (اكتب نصاً نظيفاً مناسباً لتيليجرام والسوشيال ميديا).",
            f"المنتج: {product.get('name')} ({product.get('price_display') or ''})",
            f"التصنيف: {product.get('category')}",
            f"الوصف: {product.get('description') or ''}",
            f"ميزة: {product.get('pro') or '-'}",
            f"ملاحظة/عيب: {product.get('con') or '-'}",
            f"الرابط (استخدمه حرفياً): {track_url}",
            f"اختم حرفياً بجملة الإفصاح: {DEFAULT_DISCLOSURE_AR}",
        ]
    )

    text = generate_with_gemini(prompt)
    if not text:
        text = build_template_post(product, track_url, angle_label)
    elif "إفصاح" not in text:
        text = f"{text}\n\n{DEFAULT_DISCLOSURE_AR}"
    if track_url not in text:
        text = f"{text}\n\n🔗 {track_url}"

    summary = " ".join(text.splitlines()[:4]).strip()[:260]
    post_record = {
        "id": post_id,
        "product_id": str(product["id"]),
        "product_name": str(product.get("name") or ""),
        "category": str(product.get("category") or "general"),
        "title": f"{angle_label}: {product.get('name')}",
        "summary": summary,
        "text": text,
        "track_url": track_url,
        "created_at": utc_now_iso(),
        "channels": ["web", "rss"],
    }

    allowed, publish_guard_key, guard_reason = claim_publish(text, "web", str(product.get("id") or ""))
    if not allowed:
        print(f"[publish] Publish guard blocked: {guard_reason}")
        return

    gate = quality_gate(
        text,
        product,
        track_url,
        check_link=os.environ.get("SKIP_LINK_CHECK") != "1",
        require_evidence=os.environ.get("REQUIRE_EVIDENCE") == "1",
    )
    if not gate["passed"]:
        failure_path = Path(__file__).resolve().parent.parent / "data" / "knowledge" / "failures.json"
        failures = {"version": 1, "failures": []}
        if failure_path.exists():
            failures = json.loads(failure_path.read_text(encoding="utf-8"))
        failures.setdefault("failures", []).append({
            "time": utc_now_iso(),
            "id": post_id,
            "reason": "quality_gate_failed",
            "checks": gate["checks"],
            "product_id": str(product.get("id") or ""),
        })
        failure_path.write_text(json.dumps(failures, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        finish_publish(publish_guard_key, "failed", reason="quality_gate_failed")
        record_failure()
        print(f"[publish] Quality gate failed; deleted draft and recorded learning.")
        return

    if os.environ.get("REQUIRE_HUMAN_REVIEW") == "1":
        queue_path = Path(__file__).resolve().parent.parent / "data" / "review_queue.json"
        queue = {"version": 1, "items": []}
        if queue_path.exists():
            queue = json.loads(queue_path.read_text(encoding="utf-8"))
        queue.setdefault("items", []).append({
            "id": post_id,
            "status": "pending",
            "quality_gate": gate,
            "post_record": post_record,
            "created_at": utc_now_iso(),
        })
        queue_path.write_text(json.dumps(queue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[publish] Queued {post_id} for human approval.")
        return

    # 1. Telegram Channel publishing
    channel_id = (os.environ.get("TELEGRAM_CHANNEL_ID") or "").strip()
    if channel_id and send_telegram_message(channel_id, text):
        post_record["channels"].append("telegram_channel")
        print(f"[publish] Published to Telegram channel {channel_id}.")
    else:
        print("[publish] TELEGRAM_CHANNEL_ID not configured — skipped Telegram channel.")

    # 2. Generic outbound webhook (Make.com / n8n / Zapier / Buffer)
    webhook_url = (os.environ.get("AUTO_POST_WEBHOOK_URL") or "").strip()
    if webhook_url and post_webhook_json(webhook_url, post_record):
        post_record["channels"].append("webhook")
        print("[publish] Dispatched to AUTO_POST_WEBHOOK_URL.")

    # 3. Discord webhook (optional bonus channel)
    discord_url = (os.environ.get("DISCORD_WEBHOOK_URL") or "").strip()
    if discord_url and post_webhook_json(discord_url, {"content": text[:1950]}):
        post_record["channels"].append("discord")
        print("[publish] Published to Discord webhook.")

    posts_data["posts"] = [post_record, *existing_posts][:50]
    save_posts(posts_data)
    regenerate_feeds(catalog, posts_data)
    finish_publish(publish_guard_key, "published", post_id)
    record_success()
    print(f"[publish] Saved {post_id} and regenerated RSS/sitemap. Channels: {', '.join(post_record['channels'])}")


if __name__ == "__main__":
    main()
