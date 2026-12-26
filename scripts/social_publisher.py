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


def main() -> int:
    posts = json.loads(POSTS_PATH.read_text(encoding="utf-8")).get("posts", []) if POSTS_PATH.exists() else []
    post = posts[0] if posts else None
    if not post:
        print("[social] No posts available.")
        return 0
    text = str(post.get("text") or "")
    link = str(post.get("track_url") or "")
    allowed, guard_key, reason = claim_publish(text, "social", str(post.get("product_id") or ""))
    if not allowed:
        print(f"[social] Publish guard blocked: {reason}")
        return 0
    media_url = (os.environ.get("META_MEDIA_URL") or "").strip()
    results = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "post_id": post.get("id"),
        "tiktok": post_tiktok(text),
        "facebook": post_facebook(text, link),
        "instagram": post_instagram(text, media_url),
    }
    LOG_PATH.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    finish_publish(guard_key, "published", str(post.get("id") or ""))
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
