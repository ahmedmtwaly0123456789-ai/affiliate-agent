"""Signed webhook delivery with SSRF protection and retries."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


def validate_target(url: str) -> tuple[bool, str]:
    try:
        parsed = urllib.parse.urlparse(url)
    except ValueError:
        return False, "Invalid URL"
    if parsed.scheme != "https":
        return False, "HTTPS required"
    if not parsed.hostname:
        return False, "Hostname required"
    try:
        addresses = socket.getaddrinfo(parsed.hostname, parsed.port or 443)
    except socket.gaierror:
        return False, "Hostname does not resolve"
    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False, "Private or reserved address blocked"
    return True, ""


def sign_payload(payload: str, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()


def post_secure_webhook(url: str, payload: dict[str, Any], *, secret: str = "") -> bool:
    ok, reason = validate_target(url)
    if not ok:
        print(f"[warn] Webhook blocked: {reason}")
        return False
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    secret = secret or os.environ.get("WEBHOOK_SIGNING_SECRET") or ""
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "AffiliateAgentBot/2.0",
    }
    if secret:
        headers["X-Affiliate-Agent-Signature"] = f"sha256={sign_payload(body, secret)}"
    max_attempts = int(os.environ.get("WEBHOOK_MAX_ATTEMPTS", "4"))
    for attempt in range(max_attempts):
        request = urllib.request.Request(url, data=body.encode("utf-8"), method="POST", headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                if 200 <= response.status < 300:
                    return True
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            print(f"[warn] Webhook attempt {attempt + 1} failed: {error}")
        if attempt + 1 < max_attempts:
            time.sleep(min(60, 2 ** attempt))
    return False
