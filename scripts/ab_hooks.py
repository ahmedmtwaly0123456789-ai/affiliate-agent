"""Generate and score A/B hooks for affiliate content."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import generate_with_gemini, load_catalog

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_PATH = ROOT / "data" / "ab_hooks.json"


def score_hook(hook: str) -> int:
    score = 5
    if 20 <= len(hook) <= 90:
        score += 2
    if "?" in hook or "؟" in hook:
        score += 1
    if any(word in hook.lower() for word in ("كيف", "لماذا", "how", "why")):
        score += 1
    if any(word in hook.lower() for word in ("مضمون", "ضمان", "guaranteed", "100%")):
        score -= 5
    return max(0, min(10, score))


def generate_hooks(product: dict[str, Any]) -> list[dict[str, Any]]:
    prompt = "\n".join([
        "أنشئ 5 hooks قصيرة ومختلفة لمحتوى تسويقي بالعمولة.",
        "أعد JSON array فقط، كل عنصر يحتوي hook وtrigger.",
        "لا تستخدم وعود ربح أو نتيجة مضمونة.",
        f"المنتج: {product.get('name')}",
        f"الميزة: {product.get('pro')}",
        f"القيود: {product.get('con')}",
    ])
    raw = generate_with_gemini(prompt, temperature=0.7, max_tokens=2048)
    if raw:
        try:
            start = raw.find("[")
            end = raw.rfind("]")
            parsed = json.loads(raw[start : end + 1])
            if isinstance(parsed, list) and parsed:
                return [
                    {
                        "hook": str(item.get("hook", "")),
                        "trigger": str(item.get("trigger", "")),
                        "score": score_hook(str(item.get("hook", ""))),
                    }
                    for item in parsed
                    if isinstance(item, dict) and item.get("hook")
                ]
        except json.JSONDecodeError:
            pass
    base = str(product.get("name") or "هذا المنتج")
    hooks = [
        f"هل تبحث عن حل عملي لـ{base}؟",
        f"قبل أن تختار {base}، راجع هذه النقطة.",
        f"ثلاثة أسباب تجعل {base} يستحق النظر.",
        f"ما الذي يجعلك تختار {base}؟",
        f"مراجعة صادقة لـ{base}: الميزة والقيود.",
    ]
    return [{"hook": hook, "trigger": "curiosity", "score": score_hook(hook)} for hook in hooks]


def main() -> int:
    variants = []
    for product in load_catalog().get("items", []):
        if product.get("active") is False:
            continue
        variants.append({
            "product_id": product.get("id"),
            "product_name": product.get("name"),
            "hooks": generate_hooks(product),
        })
    payload = {
        "version": 1,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "variants": variants,
    }
    OUTPUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "count": len(variants)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
