"""Optional OAuth publishing for TikTok, Facebook, and Instagram."""

from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from safety_controls import claim_publish, finish_publish

ROOT = Path(__file__).resolve().parent.parent
POSTS_PATH = ROOT / "data" / "posts.json"
LOG_PATH = ROOT / "data" / "social_publish_log.json"


def request_json(url: str, payload: dict) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def post_tiktok(text: str) -> dict:
    token = (os.environ.get("TIKTOK_ACCESS_TOKEN") or "").strip()
    video_url = (os.environ.get("TIKTOK_VIDEO_URL") or "").strip()
    if not token or not video_url:
        return {"status": "skipped", "reason": "Missing TikTok credentials or video URL"}
    url = "https://open.tiktokapis.com/v2/post/publish/video/init/"
    payload = {
        "post_info": {
            "title": text[:220],
            "privacy_level": "PUBLIC_TO_EVERYONE",
            "disable_duet": False,
            "disable_comment": False,
            "disable_stitch": False,
            "video_cover_timestamp_ms": 1000,
        },
        "source_info": {"source": "PULL_FROM_URL", "video_url": video_url},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        return {"status": "submitted", "response": json.loads(response.read().decode("utf-8"))}


def post_facebook(text: str, link: str) -> dict:
    page_id = (os.environ.get("META_PAGE_ID") or "").strip()
    token = (os.environ.get("META_ACCESS_TOKEN") or "").strip()
    if not page_id or not token:
        return {"status": "skipped", "reason": "Missing Meta Page credentials"}
    url = f"https://graph.facebook.com/v21.0/{page_id}/feed"
    payload = {"message": text, "link": link, "access_token": token}
    req = urllib.request.Request(
        url,
        data=urllib.parse.urlencode(payload).encode("utf-8"),
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        return {"status": "submitted", "response": json.loads(response.read().decode("utf-8"))}


def post_instagram(text: str, media_url: str) -> dict:
    account_id = (os.environ.get("META_INSTAGRAM_ACCOUNT_ID") or "").strip()
    token = (os.environ.get("META_ACCESS_TOKEN") or "").strip()
    if not account_id or not token or not media_url:
        return {"status": "skipped", "reason": "Missing Instagram credentials or media URL"}
    base = f"https://graph.facebook.com/v21.0/{account_id}"
    container = urllib.parse.urlencode({
        "image_url": media_url,
        "caption": text,
        "access_token": token,
    }).encode("utf-8")
    req = urllib.request.Request(f"{base}/media", data=container, method="POST")
    with urllib.request.urlopen(req, timeout=30) as response:
        container_id = json.loads(response.read().decode("utf-8")).get("id")
    publish = urllib.parse.urlencode({
        "creation_id": container_id,
        "access_token": token,
    }).encode("utf-8")
    req = urllib.request.Request(f"{base}/media_publish", data=publish, method="POST")
    with urllib.request.urlopen(req, timeout=30) as response:
        return {"status": "submitted", "response": json.loads(response.read().decode("utf-8"))}


SOCIAL_DIR = ROOT / "public" / "assets" / "social"
KEEP_IMAGES = 30


def site_base() -> str:
    return (os.environ.get("SITE_BASE_URL") or "").strip().rstrip("/")


def image_is_live(url: str) -> bool:
    """Instagram downloads the image itself, so it must already be served by the site."""
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "AffiliateAgentBot/2.0"})
        with urllib.request.urlopen(req, timeout=10) as response:
            return response.status == 200 and str(response.headers.get("Content-Type", "")).startswith("image/")
    except Exception:
        return False


def product_for(post: dict) -> dict:
    try:
        from common import load_catalog

        return next((i for i in load_catalog().get("items", []) if str(i.get("id")) == str(post.get("product_id"))), {})
    except Exception:
        return {}


def make_post_image(post: dict, product: dict) -> str:
    """Draw a share image for this post; returns the public URL it will have, or ''."""
    base = site_base()
    post_id = str(post.get("id") or "")
    if not base or not post_id.replace("-", "").replace("_", "").isalnum():
        return ""
    english = not any("\u0600" <= ch <= "\u06ff" for ch in str(post.get("product_name") or ""))
    title = " - ".join(x for x in (str(post.get("product_name") or ""), str(product.get("price_display") or "")) if x)
    try:
        from og_images import make_image

        if not make_image(title, SOCIAL_DIR / f"{post_id}.png", "en" if english else "ar"):
            return ""
    except Exception as exc:
        print(f"[social] Could not draw the image: {exc}")
        return ""
    for old in sorted(SOCIAL_DIR.glob("*.png"), key=lambda f: f.stat().st_mtime)[:-KEEP_IMAGES]:
        old.unlink()
    return f"{base}/assets/social/{post_id}.png"


def choose_image(post: dict, product: dict, live=image_is_live) -> tuple[str, str]:
    """Pick the picture for Instagram: the product's own, a drawn one once it is online, or the fixed fallback."""
    own = str(product.get("image_url") or product.get("image") or "").strip()
    if own.startswith("https://"):
        return own, "product"
    drawn = make_post_image(post, product)
    if drawn:
        return (drawn, "generated") if live(drawn) else ("", "waiting")
    fallback = (os.environ.get("META_MEDIA_URL") or "").strip()
    return (fallback, "fixed") if fallback else ("", "none")


def main() -> int:
    posts = json.loads(POSTS_PATH.read_text(encoding="utf-8")).get("posts", []) if POSTS_PATH.exists() else []
    post = posts[0] if posts else None
    if not post:
        print("[social] No posts available.")
        return 0
    text = str(post.get("text") or "")
    link = str(post.get("track_url") or "")
    previous = json.loads(LOG_PATH.read_text(encoding="utf-8")) if LOG_PATH.exists() else {}
    retry = previous.get("post_id") == post.get("id")
    if retry and not previous.get("waiting_for_image"):
        print("[social] Already published this post.")
        return 0
    guard_key = previous.get("guard_key", "")
    if not retry:
        allowed, guard_key, reason = claim_publish(text, "social", str(post.get("product_id") or ""))
        if not allowed:
            print(f"[social] Publish guard blocked: {reason}")
            return 0
        previous = {}

    def done(name: str) -> bool:
        return previous.get(name, {}).get("status") == "submitted"

    product = product_for(post)
    media_url, image_source = choose_image(post, product)
    results = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "post_id": post.get("id"),
        "guard_key": guard_key,
        "image_source": image_source,
        "tiktok": previous["tiktok"] if done("tiktok") else post_tiktok(text),
        "facebook": previous["facebook"] if done("facebook") else post_facebook(text, link),
    }
    if image_source == "waiting":
        # the drawn image is committed after this run, so Instagram is tried again in the next cycle
        results["instagram"] = {"status": "waiting", "reason": "Image is not online yet"}
        results["waiting_for_image"] = True
    else:
        results["instagram"] = previous["instagram"] if done("instagram") else post_instagram(text, media_url)
    LOG_PATH.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if not results.get("waiting_for_image"):
        finish_publish(guard_key, "published", str(post.get("id") or ""))
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
