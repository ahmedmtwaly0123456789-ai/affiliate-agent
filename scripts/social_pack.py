"""Write social posts and a short video script for each reviewed article (sent to the admin, not auto-posted)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ai_common import notify_admin
from build_articles import parse_article
from common import DEFAULT_DISCLOSURE_AR, ROOT, generate_with_gemini, get_site_base_url
from draft_article import ARTICLES_DIR, REVIEW_MARKER

SOCIAL_DIR = ROOT / "content" / "social"


def pending(articles_dir: Path, social_dir: Path) -> list[Path]:
    return [
        p
        for p in sorted(articles_dir.glob("*.md"))
        if not (social_dir / p.name).exists() and REVIEW_MARKER not in p.read_text(encoding="utf-8")
    ]


def main() -> None:
    for path in pending(ARTICLES_DIR, SOCIAL_DIR)[:3]:
        meta, body = parse_article(path.read_text(encoding="utf-8"))
        if not meta.get("title") or meta.get("lang") == "en":
            continue
        url = f"{get_site_base_url()}/articles/{path.stem}"
        prompt = "\n".join(
            [
                "من المقال التالي فقط اكتب بالعربية: سيناريو فيديو قصير (30-45 ثانية)، ومنشور تيليجرام، ومنشور فيسبوك.",
                "لا تضف معلومات أو تجارب أو وعوداً ليست في المقال.",
                f"ضع هذا الرابط: {url}",
                f"اختم كل منشور بـ: {DEFAULT_DISCLOSURE_AR}",
                body[:8000],
            ]
        )
        text = generate_with_gemini(prompt, max_tokens=8192)
        if not text:
            print(f"[social] No text for {path.name}.")
            continue
        SOCIAL_DIR.mkdir(parents=True, exist_ok=True)
        (SOCIAL_DIR / path.name).write_text(text + "\n", encoding="utf-8")
        notify_admin(f"📣 منشورات مقترحة: {meta['title']}\n\n{text}")
        print(f"[social] Wrote {path.name}.")


if __name__ == "__main__":
    main()
