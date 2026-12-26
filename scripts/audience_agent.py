"""Build audience personas from catalog products."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import generate_with_gemini, load_catalog

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_PATH = ROOT / "data" / "audience_personas.json"


def build_persona(product: dict[str, Any]) -> dict[str, Any]:
    prompt = "\n".join([
        "أنشئ شخصية جمهور للمنتج التالي.",
        "أعد JSON فقط بهذا الشكل:",
        '{"persona":"...","pain_points":["..."],"motivators":["..."],"buying_triggers":["..."],"avoid":["..."]}',
        "لا تخترع بيانات ديموغرافية أو ادعاءات سوقية.",
        f"المنتج: {product.get('name')}",
        f"التصنيف: {product.get('category')}",
        f"الوصف: {product.get('description')}",
        f"الميزة: {product.get('pro')}",
        f"القيود: {product.get('con')}",
    ])
    raw = generate_with_gemini(prompt, temperature=0.3, max_tokens=2048)
    if raw:
        try:
            start = raw.find("{")
            end = raw.rfind("}")
            parsed = json.loads(raw[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return {
        "persona": f"قارئ مهتم بـ{product.get('category') or 'المنتج'} ويبحث عن حل عملي.",
        "pain_points": ["الحاجة إلى حل واضح", "تجنب الضياع في الخيارات"],
        "motivators": ["وضوح المزايا", "توقعات واقعية"],
        "buying_triggers": ["عرض عملي", "تقييم صادق"],
        "avoid": ["وعود ربح أو نتيجة مضمونة"],
    }


def main() -> int:
    personas = []
    for product in load_catalog().get("items", []):
        if product.get("active") is False:
            continue
        personas.append({
            "product_id": product.get("id"),
            "product_name": product.get("name"),
            "persona": build_persona(product),
        })
    payload = {
        "version": 1,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "personas": personas,
    }
    OUTPUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "count": len(personas)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
