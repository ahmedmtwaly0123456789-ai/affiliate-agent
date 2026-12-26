"""Turn automatic short articles in content/articles into static pages under public/articles."""

from __future__ import annotations

import html
import json
import os
import re
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (
    DEFAULT_DISCLOSURE_AR,
    PUBLIC_DIR,
    get_site_base_url,
    load_catalog,
    load_posts,
    regenerate_feeds,
    send_telegram_message,
)
from draft_article import ARTICLES_DIR, REVIEW_MARKER, SLUG_RE
from og_images import make_image

OUT_DIR = PUBLIC_DIR / "articles"


def parse_article(text: str) -> tuple[dict[str, str], str]:
    match = re.match(r"(?s)^---\n(.*?)\n---\n(.*)$", text.replace("\r\n", "\n"))
    if not match:
        return {}, ""
    meta = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip()
    return meta, match.group(2).strip()


def inline(text: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(text))


def markdown_to_html(body: str) -> str:
    """Headings, bullet lists, bold and paragraphs. All raw HTML is escaped."""
    out: list[str] = []
    in_list = False
    for line in body.splitlines():
        line = line.strip()
        bullet = re.match(r"^[-*]\s+(.*)", line)
        if in_list and not bullet:
            out.append("</ul>")
            in_list = False
        if not line:
            continue
        heading = re.match(r"^(#{1,4})\s+(.*)", line)
        if bullet:
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{inline(bullet.group(1))}</li>")
        elif heading:
            level = max(2, len(heading.group(1)))
            out.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
        else:
            out.append(f"<p>{inline(line)}</p>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def page(title: str, content: str, lang: str = "ar", head: str = "") -> str:
    lang = "en" if lang == "en" else "ar"
    direction = "ltr" if lang == "en" else "rtl"
    return f"""<!DOCTYPE html>
<html lang="{lang}" dir="{direction}">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(title)} — مُختار</title>
  <link rel="stylesheet" href="/styles.css" />{head}
</head>
<body>
  <main class="section">
    <div class="container">
      <p><a href="/">الرئيسية</a> · <a href="/articles">المقالات</a></p>
      <h1 id="article-title">{html.escape(title)}</h1>
{content}
    </div>
  </main>
</body>
</html>
"""


def offer_link(meta: dict[str, str], catalog_ids: set[str]) -> str:
    if meta.get("catalog_id") in catalog_ids:
        return f"/api/r?id={urllib.parse.quote(meta['catalog_id'])}&ch=article&sub={meta['slug']}"
    link = meta.get("link", "")
    return link if link.startswith("https://") else ""


def title_test(slug: str, title_b: str) -> str:
    """Show one of two titles per browser and tag the offer link with .a or .b."""
    other = json.dumps(title_b, ensure_ascii=False).replace("<", "\\u003c")
    return f"""<script>
(() => {{
  let v;
  try {{ v = localStorage.getItem("t:{slug}"); }} catch {{}}
  if (v !== "a" && v !== "b") v = Math.random() < 0.5 ? "a" : "b";
  try {{ localStorage.setItem("t:{slug}", v); }} catch {{}}
  if (v === "b") document.getElementById("article-title").textContent = {other};
  const link = document.getElementById("offer-link");
  if (link && link.getAttribute("href").startsWith("/api/r")) link.href += "." + v;
}})();
</script>"""


def build(articles_dir: Path, out_dir: Path, catalog_ids: set[str]) -> list[dict[str, str]]:
    """Build every approved-format article and return the ones that are new."""
    out_dir.mkdir(parents=True, exist_ok=True)
    listed, new = [], []
    for path in sorted(articles_dir.glob("*.md")):
        meta, body = parse_article(path.read_text(encoding="utf-8"))
        slug = path.stem
        if not SLUG_RE.match(slug) or not meta.get("title") or REVIEW_MARKER in body:
            print(f"[build] Skipped {path.name}: missing title or legacy review marker.")
            continue
        meta["slug"] = slug
        lang = meta.get("lang") or "ar"
        disclosure = (
            "Disclosure: we may earn a commission from purchases through links on this page, at no extra cost to you."
            if lang == "en"
            else DEFAULT_DISCLOSURE_AR
        )
        content = f"<p><em>{html.escape(disclosure)}</em></p>\n{markdown_to_html(body)}"
        link = offer_link(meta, catalog_ids)
        if link:
            content += f'\n<p><a class="btn btn-primary" rel="sponsored noopener" id="offer-link" href="{html.escape(link)}">{"View offer" if lang == "en" else "عرض المنتج"}</a></p>'
        target = out_dir / f"{slug}.html"
        if not target.exists():
            new.append(meta)
        if link.startswith("/api/r") and meta.get("title_b"):
            content += "\n" + title_test(slug, meta["title_b"])
        head = ""
        image = out_dir.parent / "assets" / "og" / f"{slug}.png"
        if make_image(meta["title"], image, lang) and os.environ.get("SITE_BASE_URL"):
            url = f"{get_site_base_url()}/assets/og/{slug}.png"
            head = (
                f'\n  <meta property="og:title" content="{html.escape(meta["title"])}" />'
                f'\n  <meta property="og:image" content="{html.escape(url)}" />'
                '\n  <meta name="twitter:card" content="summary_large_image" />'
            )
        target.write_text(page(meta["title"], content, lang, head), encoding="utf-8")
        listed.append(meta)

    items = "\n".join(f'<li><a href="/articles/{m["slug"]}">{html.escape(m["title"])}</a></li>' for m in listed)
    index = f"<ul>\n{items}\n</ul>" if items else "<p>لا توجد مقالات منشورة بعد.</p>"
    (out_dir / "index.html").write_text(page("المقالات", index), encoding="utf-8")
    return new


def main() -> None:
    catalog = load_catalog()
    ids = {x["id"] for x in catalog["items"] if x.get("active") is not False}
    new = build(ARTICLES_DIR, OUT_DIR, ids)
    regenerate_feeds(catalog, load_posts())
    channel = (os.environ.get("TELEGRAM_CHANNEL_ID") or "").strip()
    if channel and os.environ.get("SITE_BASE_URL"):
        for meta in new:
            url = f"{get_site_base_url()}/articles/{meta['slug']}"
            send_telegram_message(channel, f"{meta['title']}\n{url}\n\n{DEFAULT_DISCLOSURE_AR}")
    print(f"[build] Done. New articles: {len(new)}")


if __name__ == "__main__":
    main()
