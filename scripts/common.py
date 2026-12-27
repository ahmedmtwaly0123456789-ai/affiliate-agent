"""Shared utilities for automated affiliate workflows (pure Python stdlib)."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT / "catalog.json"
POSTS_PATH = ROOT / "data" / "posts.json"
CONVERSIONS_PATH = ROOT / "data" / "conversions.csv"
WATCHLIST_PATH = ROOT / "data" / "watchlist.json"
HISTORY_DIR = ROOT / "weights_history"
PUBLIC_DIR = ROOT / "public"
FEED_PATH = PUBLIC_DIR / "feed.xml"
SITEMAP_PATH = PUBLIC_DIR / "sitemap.xml"

DEFAULT_AFFILIATE_ID = os.environ.get("DIGISTORE24_ID") or "ahmedmtwaly012345678a793"
DEFAULT_DISCLOSURE_AR = os.environ.get(
    "DEFAULT_DISCLOSURE_AR",
    "إفصاح: قد نحصل على عمولة صغيرة عند الشراء عبر الروابط التالية دون أي تكلفة إضافية عليك.",
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def get_site_base_url() -> str:
    url = (os.environ.get("SITE_BASE_URL") or os.environ.get("VERCEL_PROJECT_URL") or "").strip().rstrip("/")
    if url and not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    return url or "https://affiliate-agent.vercel.app"


def normalize_catalog(raw: Any, affiliate_id: str | None = None) -> dict[str, Any]:
    """Accept either v2 object {version, items} or legacy array [...] and return v2 dict."""
    aff_id = affiliate_id or DEFAULT_AFFILIATE_ID
    if isinstance(raw, dict):
        aff_id = str(raw.get("affiliate_id") or aff_id).strip()
        items_raw = raw.get("items", []) if isinstance(raw.get("items"), list) else []
    elif isinstance(raw, list):
        items_raw = raw
    else:
        items_raw = []

    items: list[dict[str, Any]] = []
    for entry in items_raw:
        if not isinstance(entry, dict) or not entry.get("id"):
            continue
        pid = str(entry.get("product_id") or "").strip()
        url = str(entry.get("url") or "").strip()
        if not url and pid:
            url = f"https://www.digistore24.com/redir/{pid}/{aff_id}/"
        if not url:
            continue
        priority = float(entry.get("priority") if entry.get("priority") is not None else 1.0)
        dyn_score = float(entry.get("dynamic_score") if entry.get("dynamic_score") is not None else priority)
        item = dict(entry)
        item["id"] = str(entry["id"]).strip()
        item["product_id"] = pid
        item["category"] = str(entry.get("category") or "general").strip().lower()
        item["url"] = url
        item["priority"] = round(priority, 4)
        item["dynamic_score"] = round(dyn_score, 4)
        item["active"] = entry.get("active") is not False
        items.append(item)

    return {
        "version": 2,
        "updated_at": utc_now_iso(),
        "affiliate_id": aff_id,
        "items": items,
    }


def load_catalog() -> dict[str, Any]:
    if not CATALOG_PATH.exists():
        return normalize_catalog({"items": []})
    raw = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    return normalize_catalog(raw)


def save_catalog(data: dict[str, Any]) -> None:
    normalized = normalize_catalog(data, affiliate_id=data.get("affiliate_id"))
    CATALOG_PATH.write_text(json.dumps(normalized, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_posts() -> dict[str, Any]:
    if not POSTS_PATH.exists():
        return {"version": 1, "updated_at": utc_now_iso(), "posts": []}
    raw = json.loads(POSTS_PATH.read_text(encoding="utf-8"))
    posts = raw.get("posts", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    return {"version": 1, "updated_at": utc_now_iso(), "posts": posts}


def save_posts(data: dict[str, Any]) -> None:
    POSTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "updated_at": utc_now_iso(),
        "posts": list(data.get("posts", []))[:50],
    }
    POSTS_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def check_url(url: str, timeout: int = 10) -> bool:
    if not url or not url.startswith(("http://", "https://")):
        return False
    if "example.com" in url:
        return False
    headers = {"User-Agent": "AffiliateAgentBot/2.0 (+https://github.com)"}
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if 200 <= resp.status < 400:
                    return True
        except urllib.error.HTTPError as exc:
            # 405 Method Not Allowed on HEAD -> retry with GET
            if method == "HEAD" and exc.code in (403, 405):
                continue
            return False
        except Exception:
            if method == "HEAD":
                continue
            return False
    return False


# --- Unified Cloud KV (Upstash Redis / Vercel KV + Cloudflare KV) ---


def _upstash_cfg() -> tuple[str, str] | None:
    url = (os.environ.get("KV_REST_API_URL") or os.environ.get("UPSTASH_REDIS_REST_URL") or "").rstrip("/")
    token = os.environ.get("KV_REST_API_TOKEN") or os.environ.get("UPSTASH_REDIS_REST_TOKEN") or ""
    if url and token:
        return url, token
    return None


def _cf_cfg(scope: str = "events") -> tuple[str, str, str] | None:
    account = os.environ.get("CF_ACCOUNT_ID") or ""
    token = os.environ.get("CF_API_TOKEN") or ""
    events_id = os.environ.get("CF_CHAT_KV_ID") or os.environ.get("CF_CATALOG_KV_ID") or ""
    catalog_id = os.environ.get("CF_CATALOG_KV_ID") or os.environ.get("CF_CHAT_KV_ID") or ""
    ns_id = catalog_id if scope == "catalog" else events_id
    if account and token and ns_id:
        return account, ns_id, token
    return None


def storage_mode() -> str:
    if _upstash_cfg():
        return "upstash_redis"
    if _cf_cfg("events"):
        return "cloudflare_kv"
    return "none"


def _upstash_cmd(cfg: tuple[str, str], command: list[str]) -> Any:
    url, token = cfg
    req = urllib.request.Request(
        url,
        data=json.dumps(command).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        if data.get("error"):
            raise RuntimeError(data["error"])
        return data.get("result")


def kv_set_json(key: str, value: Any, scope: str = "events") -> bool:
    payload = json.dumps(value, ensure_ascii=False)
    synced = False

    up = _upstash_cfg()
    if up:
        try:
            _upstash_cmd(up, ["SET", key, payload])
            synced = True
        except Exception as exc:
            print(f"[warn] Upstash write failed for {key}: {exc}")

    cf = _cf_cfg(scope)
    if cf:
        account, ns_id, token = cf
        url = f"https://api.cloudflare.com/client/v4/accounts/{account}/storage/kv/namespaces/{ns_id}/values/{urllib.parse.quote(key, safe='')}"
        req = urllib.request.Request(
            url,
            data=payload.encode("utf-8"),
            method="PUT",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                if resp.status in (200, 201):
                    synced = True
        except Exception as exc:
            print(f"[warn] Cloudflare KV write failed for {key}: {exc}")

    return synced


def kv_list_json(prefix: str, scope: str = "events", limit: int = 500) -> list[dict[str, Any]]:
    up = _upstash_cfg()
    if up:
        try:
            keys: list[str] = []
            seen: set[str] = set()  # SCAN may return a key more than once
            cursor = "0"
            while len(keys) < limit:
                res = _upstash_cmd(up, ["SCAN", cursor, "MATCH", f"{prefix}*", "COUNT", "200"])
                cursor = str(res[0] if isinstance(res, list) and res else "0")
                batch = res[1] if isinstance(res, list) and len(res) > 1 and isinstance(res[1], list) else []
                for k in batch:
                    if len(keys) < limit and str(k) not in seen:
                        seen.add(str(k))
                        keys.append(str(k))
                if cursor == "0":
                    break
            if not keys:
                return []
            values: list[Any] = []
            for i in range(0, len(keys), 500):
                values.extend(_upstash_cmd(up, ["MGET", *keys[i : i + 500]]) or [])
            rows: list[dict[str, Any]] = []
            for raw in values:
                if not raw:
                    continue
                try:
                    parsed = json.loads(raw) if isinstance(raw, str) else raw
                    if isinstance(parsed, dict):
                        rows.append(parsed)
                except Exception:
                    continue
            return rows
        except Exception as exc:
            print(f"[warn] Upstash list failed for {prefix}: {exc}")
            return []

    cf = _cf_cfg(scope)
    if cf:
        account, ns_id, token = cf
        rows = []
        cursor = ""
        limit = min(limit, 1000)  # one request per value
        try:
            while len(rows) < limit:
                params = {"prefix": prefix, "limit": str(max(10, min(1000, limit - len(rows))))}
                if cursor:
                    params["cursor"] = cursor
                keys_url = f"https://api.cloudflare.com/client/v4/accounts/{account}/storage/kv/namespaces/{ns_id}/keys?{urllib.parse.urlencode(params)}"
                req = urllib.request.Request(keys_url, headers={"Authorization": f"Bearer {token}"})
                with urllib.request.urlopen(req, timeout=20) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                keys = payload.get("result") or []
                for entry in keys:
                    if len(rows) >= limit:
                        break
                    name = entry.get("name")
                    if not name:
                        continue
                    vurl = f"https://api.cloudflare.com/client/v4/accounts/{account}/storage/kv/namespaces/{ns_id}/values/{urllib.parse.quote(name, safe='')}"
                    try:
                        vreq = urllib.request.Request(vurl, headers={"Authorization": f"Bearer {token}"})
                        with urllib.request.urlopen(vreq, timeout=15) as vresp:
                            obj = json.loads(vresp.read().decode("utf-8"))
                            if isinstance(obj, dict):
                                rows.append(obj)
                    except Exception:
                        continue
                cursor = (payload.get("result_info") or {}).get("cursor") or ""
                if not cursor or not keys:
                    break
            return rows
        except Exception as exc:
            print(f"[warn] Cloudflare KV list failed for {prefix}: {exc}")
            return []

    return []


# --- AI & Notifications ---


ZAI_URL = "https://api.z.ai/api/paas/v4/chat/completions"


def generate_with_zai(prompt: str, temperature: float = 0.65, max_tokens: int = 2048) -> str | None:
    """Backup provider (z.ai GLM, OpenAI-style API) used when Gemini gives nothing."""
    key = (os.environ.get("ZAI_API_KEY") or "").strip()
    if not key:
        return None
    body = json.dumps(
        {
            "model": os.environ.get("ZAI_MODEL") or "glm-5.4",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            # these models always think; low effort keeps answers fast and leaves room for the text
            "max_tokens": max(max_tokens, 4096),
            "reasoning_effort": os.environ.get("ZAI_REASONING_EFFORT") or "low",
        }
    ).encode("utf-8")
    url = (os.environ.get("ZAI_BASE_URL") or ZAI_URL).strip()
    req = urllib.request.Request(
        url, data=body, method="POST", headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        text = str(((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        return text or None
    except urllib.error.HTTPError as exc:
        detail = " ".join(exc.read().decode("utf-8", errors="ignore").split())[:200].replace(key, "[redacted]")
        print(f"[warn] z.ai request failed: HTTP {exc.code} {detail}")
        return None
    except Exception as exc:
        print(f"[warn] z.ai request failed: {type(exc).__name__}")
        return None


def generate_with_gemini(prompt: str, temperature: float = 0.65, max_tokens: int = 2048) -> str | None:
    """Gemini first; on any failure (quota, invalid key, outage) the z.ai backup answers."""
    text = _gemini_only(prompt, temperature, max_tokens)
    if text:
        return text
    backup = generate_with_zai(prompt, temperature, max_tokens)
    if backup:
        print("[ai] Answered by the z.ai backup.")
    return backup


def _gemini_only(prompt: str, temperature: float, max_tokens: int) -> str | None:
    keys = [k for k in (os.environ.get("GEMINI_API_KEY"), os.environ.get("GEMINI_API_KEY_FALLBACK")) if k]
    if not keys:
        return None
    model = os.environ.get("GEMINI_MODEL") or "gemini-3.8-flash"
    body = json.dumps(
        {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
        }
    ).encode("utf-8")

    for api_key in keys:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{urllib.parse.quote(model)}:generateContent?key={urllib.parse.quote(api_key)}"
        req = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                text = (
                    data.get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                )
                if text and text.strip():
                    return text.strip()
        except Exception as exc:
            print(f"[warn] Gemini request failed: {exc}")
            continue
    return None


def send_telegram_message(chat_id: str, text: str, bot_token: str | None = None) -> bool:
    token = bot_token or os.environ.get("TELEGRAM_BOT_TOKEN") or ""
    if not token or not chat_id:
        return False
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps(
        {
            "chat_id": chat_id,
            "text": text,
            "disable_web_page_preview": False,
        }
    ).encode("utf-8")
    req = urllib.request.Request(url, data=payload, method="POST", headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return 200 <= resp.status < 300
    except Exception as exc:
        print(f"[warn] Telegram send failed: {exc}")
        return False


def post_webhook_json(url: str, payload: dict[str, Any]) -> bool:
    from webhook_security import post_secure_webhook
    return post_secure_webhook(url, payload)


def regenerate_feeds(catalog_data: dict[str, Any], posts_data: dict[str, Any]) -> None:
    """Write static RSS 2.0 feed and sitemap.xml into public/ for Vercel CDN."""
    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    base_url = get_site_base_url()
    site_title = os.environ.get("SITE_TITLE") or "مُختار — ترشيحات وأدوات رقمية منتقاة"
    site_desc = (
        os.environ.get("SITE_DESCRIPTION")
        or "مراجعات مختصرة وترشيحات ذكية محدثة تلقائياً لأفضل الدورات والأدوات الرقمية."
    )
    now_rfc = format_datetime(datetime.now(timezone.utc))
    today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    active_items = sorted(
        [x for x in catalog_data.get("items", []) if x.get("active") is not False],
        key=lambda x: float(x.get("dynamic_score") or 1.0),
        reverse=True,
    )
    posts = posts_data.get("posts", [])

    rss_items: list[str] = []
    for post in posts[:25]:
        pid = str(post.get("product_id") or "")
        post_id = str(post.get("id") or "")
        link = f"{base_url}/api/r?id={urllib.parse.quote(pid)}&ch=rss&sub={urllib.parse.quote(post_id)}"
        try:
            pub_dt = datetime.fromisoformat(str(post.get("created_at") or "").replace("Z", "+00:00"))
            pub_rfc = format_datetime(pub_dt)
        except Exception:
            pub_rfc = now_rfc
        rss_items.append(
            f"""    <item>
      <title>{xml_escape(str(post.get("title") or post.get("product_name") or "ترشيح اليوم"))}</title>
      <link>{xml_escape(link)}</link>
      <guid isPermaLink="false">{xml_escape(post_id or link)}</guid>
      <pubDate>{xml_escape(pub_rfc)}</pubDate>
      <category>{xml_escape(str(post.get("category") or "affiliate"))}</category>
      <description>{xml_escape(str(post.get("text") or post.get("summary") or ""))}</description>
    </item>"""
        )

    if not rss_items:
        for item in active_items[:15]:
            link = f"{base_url}/api/r?id={urllib.parse.quote(str(item.get('id')))}&ch=rss"
            desc = (
                f"{item.get('description') or item.get('pro') or ''} — "
                f"ميزة: {item.get('pro') or '-'} | ملاحظة: {item.get('con') or '-'} | {DEFAULT_DISCLOSURE_AR}"
            )
            rss_items.append(
                f"""    <item>
      <title>{xml_escape(str(item.get("name") or ""))} ({xml_escape(str(item.get("price_display") or ""))})</title>
      <link>{xml_escape(link)}</link>
      <guid isPermaLink="false">{xml_escape(f"offer-{item.get('id')}")}</guid>
      <pubDate>{xml_escape(now_rfc)}</pubDate>
      <category>{xml_escape(str(item.get("category") or "general"))}</category>
      <description>{xml_escape(desc)}</description>
    </item>"""
            )

    rss_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{xml_escape(site_title)}</title>
    <link>{xml_escape(base_url)}</link>
    <description>{xml_escape(site_desc)}</description>
    <language>ar</language>
    <lastBuildDate>{xml_escape(now_rfc)}</lastBuildDate>
    <atom:link href="{xml_escape(base_url)}/feed.xml" rel="self" type="application/rss+xml"/>
{chr(10).join(rss_items)}
  </channel>
</rss>
"""
    FEED_PATH.write_text(rss_xml, encoding="utf-8")

    urls_xml = [
        f"""  <url>
    <loc>{xml_escape(base_url)}/</loc>
    <lastmod>{today_iso}</lastmod>
    <changefreq>daily</changefreq>
    <priority>1.0</priority>
  </url>""",
        f"""  <url>
    <loc>{xml_escape(base_url)}/feed.xml</loc>
    <lastmod>{today_iso}</lastmod>
    <changefreq>daily</changefreq>
    <priority>0.6</priority>
  </url>""",
    ]
    for article in sorted((PUBLIC_DIR / "articles").glob("*.html")):
        path = "articles" if article.stem == "index" else f"articles/{article.stem}"
        urls_xml.append(f"""  <url>
    <loc>{xml_escape(base_url)}/{path}</loc>
  </url>""")
    sitemap_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{chr(10).join(urls_xml)}
</urlset>
"""
    SITEMAP_PATH.write_text(sitemap_xml, encoding="utf-8")
    if os.environ.get("SITE_BASE_URL") or os.environ.get("VERCEL_PROJECT_URL"):
        apply_site_url(base_url)
    else:
        print("[warn] SITE_BASE_URL is not set; feed and sitemap use a placeholder domain.")


def apply_site_url(base_url: str, public_dir: Path | None = None) -> None:
    """Make the sitemap line in robots.txt and the og:image tag absolute."""
    target = public_dir or PUBLIC_DIR
    edits = (
        ("robots.txt", r"(?m)^Sitemap: .*$", f"Sitemap: {base_url}/sitemap.xml"),
        (
            "index.html",
            r'(<meta property="og:image" content=")[^"]*(")',
            rf"\g<1>{base_url}/assets/hero.jpg\g<2>",
        ),
    )
    for name, pattern, replacement in edits:
        path = target / name
        if path.exists():
            text = path.read_text(encoding="utf-8")
            path.write_text(re.sub(pattern, replacement, text), encoding="utf-8")
