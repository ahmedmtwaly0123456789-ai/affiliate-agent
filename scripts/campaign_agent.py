"""Campaign monitoring agent using the protected campaign API."""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_PATH = ROOT / "data" / "campaign_report.json"


def main() -> int:
    base_url = (os.environ.get("SITE_BASE_URL") or "").strip().rstrip("/")
    secret = (os.environ.get("CRM_ADMIN_SECRET") or "").strip()
    if not base_url or not secret:
        report = {"generated_at": datetime.now(timezone.utc).isoformat(), "status": "skipped", "reason": "Missing SITE_BASE_URL or CRM_ADMIN_SECRET"}
        OUTPUT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False))
        return 0
    url = f"{base_url}/api/campaigns"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {secret}"})
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as error:
        report = {"generated_at": datetime.now(timezone.utc).isoformat(), "status": "failed", "error": str(error)}
        OUTPUT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False))
        return 1
    report = {"generated_at": datetime.now(timezone.utc).isoformat(), "status": "passed", "campaigns": payload.get("items", [])}
    OUTPUT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
