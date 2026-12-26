"""Niche, keyword, and SEO brief agent."""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import generate_with_gemini, load_catalog

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_PATH = ROOT / "data" / "seo_briefs.json"


def score_niche(niche: str, keywords: list[str], competition: int) -> int:
    demand = min(40, len(keywords) * 4)
    relevance = min(30, sum(1 for word in keywords if word.lower() in niche.lower()) * 10)
    competition_score = max(0, 30 - competition)
    return max(0, min(100, demand + relevance + competition_score))


def analyze_niche(niche: str) -> dict[str, Any]:
    prompt = "\n".join([
        "حلل النيتش التالي للتسويق بالعمولة.",
        "أعد JSON صالحاً فقط بهذا الشكل:",
        '{"keywords":["..."],"competition":0,"intent":"informational","monetization":"medium","summary":"...","recommendations":["..."]}',
        "لا تخترع حجم بحث أو بيانات سوقية لا تعرفها.",
        f"النيتش: {niche}",
    ])
    raw = generate_with_gemini(prompt, temperature=0.2, max_tokens=2048)
    if raw:
        try:
            start = raw.find("{")
            end = raw.rfind("}")
            parsed = json.loads(raw[start : end + 1])
            if isinstance(parsed, dict):
                keywords = [str(x) for x in parsed.get("keywords", [])][:20]
                competition = max(0, min(100, int(parsed.get("competition", 50))))
                return {
                    "niche": niche,
                    "keywords": keywords,
                    "competition": competition,
                    "intent": str(parsed.get("intent", "informational")),
                    "monetization": str(parsed.get("monetization", "medium")),
                    "score": score_niche(niche, keywords, competition),
                    "summary": str(parsed.get("summary", "")),
                    "recommendations": parsed.get("recommendations", []),
                }
        except (json.JSONDecodeError, ValueError, TypeError):
            pass
    words = [word for word in re.findall(r"[A-Za-z\u0600-\u06FF]{3,}", niche) if word]
    keywords = list(dict.fromkeys(words + [f"{niche} review", f"{niche} guide"]))
    return {
        "niche": niche,
        "keywords": keywords,
        "competition": 50,
        "intent": "informational",
        "monetization": "medium",
        "score": score_niche(niche, keywords, 50),
        "summary": "Fallback analysis based on niche wording only.",
        "recommendations": ["Validate keyword volume and competitor authority before publishing."],
    }


def build_seo_brief(niche: str, analysis: dict[str, Any]) -> dict[str, Any]:
    keyword = analysis["keywords"][0] if analysis["keywords"] else niche
    return {
        "target_keyword": keyword,
        "secondary_keywords": analysis["keywords"][1:8],
        "search_intent": analysis["intent"],
        "title": f"{keyword} — دليل ومراجعة صادقة",
        "meta_description": f"دليل عملي ومراجعة صادقة حول {keyword} مع المزايا والقيود.",
        "outline": [
            "المقدمة والمشكلة",
            "من يناسبه ومن لا يناسبه",
            "المزايا والقيود",
            "مقارنة البدائل",
            "الأسئلة الشائعة",
            "الخلاصة والإفصاح",
        ],
        "internal_links": [
            item["id"] for item in load_catalog().get("items", []) if item.get("active") is not False
        ][:5],
        "evidence_required": True,
    }


def main() -> int:
    niches = os.environ.get("SEO_NICHES", "").strip()
    if not niches:
        niches = " ".join(
            str(item.get("category") or "general")
            for item in load_catalog().get("items", [])[:3]
        )
    briefs = []
    for niche in [item.strip() for item in niches.split(",") if item.strip()]:
        analysis = analyze_niche(niche)
        briefs.append({"analysis": analysis, "brief": build_seo_brief(niche, analysis)})
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps({"version": 1, "updated_at": datetime.now(timezone.utc).isoformat(), "briefs": briefs}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"ok": True, "count": len(briefs)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
