"""Deterministic content quality and compliance gate."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import DEFAULT_DISCLOSURE_AR, check_url, generate_with_gemini

PROHIBITED_PATTERNS = [
    r"(guaranteed?|100%|ضمان|مضمون|يضمن).*(income|earn|profit|ربح|دخل|نتيجة)",
    r"(cure|treat|FDA approved|clinically proven|يعالج|يشفي|معتمد من FDA)",
    r"(quit your job|financial freedom|استقالة|حرية مالية)",
    r"(lose|فقد).*\d+\s*(kg|كجم|pounds|رطل)",
]

CTA_PATTERNS = [
    r"\b(click|buy|visit|subscribe|register)\b",
    r"(اضغط|اشتر|تصفح|سجل|ابدأ|اشتراك)",
]


def check_disclosure(text: str) -> bool:
    return "إفصاح" in text or "affiliate" in text.lower() or "#ad" in text.lower()


def check_prohibited_claims(text: str) -> list[str]:
    findings: list[str] = []
    lowered = text.lower()
    for pattern in PROHIBITED_PATTERNS:
        if re.search(pattern, lowered, flags=re.IGNORECASE):
            findings.append(pattern)
    return findings


def check_single_cta(text: str) -> bool:
    count = sum(
        1
        for pattern in CTA_PATTERNS
        for match in re.finditer(pattern, text, flags=re.IGNORECASE)
    )
    return count <= 1


def check_platform_policy(text: str, platform: str) -> tuple[bool, str]:
    platform = str(platform or "").lower()
    lowered = text.lower()
    if platform in {"facebook", "instagram", "meta"}:
        if "paid partnership" not in lowered and "#ad" not in lowered:
            return False, "Meta requires visible paid-partnership disclosure"
    if platform == "tiktok":
        if "#ad" not in lowered and "paid partnership" not in lowered:
            return False, "TikTok requires visible paid-partnership disclosure"
    if platform == "reddit":
        if "affiliate" not in lowered and "إفصاح" not in text:
            return False, "Reddit requires explicit affiliate disclosure"
    if platform == "youtube":
        if "disclosure" not in lowered and "إفصاح" not in text:
            return False, "YouTube requires a visible disclosure"
    return True, "Platform policy check passed"


def verify_claims_with_gemini(text: str) -> dict[str, Any]:
    prompt = "\n".join([
        "راجع النص التالي وحدد الادعاءات الواقعية فقط.",
        "أعد JSON صالحاً بهذا الشكل:",
        '{"status":"pass|fail","unsupported_claims":[],"recommendations":[]}',
        "ضع fail إذا كان ادعاء غير مدعوم أو مبالغاً أو مضللاً.",
        "لا تختلق مصادر ولا تؤكد ادعاءً لا تعرفه.",
        text,
    ])
    raw = generate_with_gemini(prompt, temperature=0.1, max_tokens=2048)
    if not raw:
        return {"status": "skipped", "unsupported_claims": [], "recommendations": []}
    try:
        start = raw.find("{")
        end = raw.rfind("}")
        parsed = json.loads(raw[start : end + 1])
        if not isinstance(parsed, dict):
            raise ValueError("Invalid evidence response")
        return {
            "status": parsed.get("status", "fail"),
            "unsupported_claims": parsed.get("unsupported_claims", []),
            "recommendations": parsed.get("recommendations", []),
        }
    except (json.JSONDecodeError, ValueError):
        return {"status": "fail", "unsupported_claims": ["Invalid evidence response"], "recommendations": []}


def quality_gate(
    text: str,
    product: dict[str, Any],
    track_url: str,
    *,
    check_link: bool = True,
    require_evidence: bool = False,
    platform: str = "",
) -> dict[str, Any]:
    checks: dict[str, Any] = {}
    checks["disclosure"] = {
        "passed": check_disclosure(text),
        "detail": "Affiliate disclosure is required",
    }
    forbidden = check_prohibited_claims(text)
    checks["prohibited_claims"] = {
        "passed": not forbidden,
        "detail": forbidden,
    }
    checks["single_cta"] = {
        "passed": check_single_cta(text),
        "detail": "Use one clear CTA",
    }
    checks["track_url"] = {
        "passed": track_url in text,
        "detail": "Tracked affiliate URL must be present",
    }
    checks["affiliate_link"] = {
        "passed": not check_link or check_url(str(product.get("url") or "")),
        "detail": "Affiliate link must be reachable",
    }
    platform_ok, platform_detail = check_platform_policy(text, platform)
    checks["platform_policy"] = {
        "passed": platform_ok,
        "detail": platform_detail,
    }
    evidence = verify_claims_with_gemini(text) if require_evidence else {
        "status": "skipped",
        "unsupported_claims": [],
        "recommendations": [],
    }
    checks["evidence"] = {
        "passed": evidence["status"] == "pass" or (evidence["status"] == "skipped" and not require_evidence),
        "detail": evidence,
    }
    passed = all(check["passed"] for check in checks.values())
    return {
        "status": "pass" if passed else "fail",
        "passed": passed,
        "checks": checks,
        "text": text,
    }


def self_check() -> int:
    sample = {
        "name": "Demo",
        "url": "https://example.com",
    }
    result = quality_gate(
        f"إفصاح: قد نحصل على عمولة صغيرة.\nاضغط هنا\nhttps://example.com/go/demo\n{DEFAULT_DISCLOSURE_AR}",
        sample,
        "https://example.com/go/demo",
        check_link=False,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(self_check())
