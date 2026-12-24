import json
import os
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CATALOG_PATH = ROOT / "catalog.json"

CF_ACCOUNT_ID = os.environ["CF_ACCOUNT_ID"]
CF_CATALOG_KV_ID = os.environ["CF_CATALOG_KV_ID"]
CF_API_TOKEN = os.environ["CF_API_TOKEN"]


def check_url(url: str) -> bool:
    if "example.com" in url:
        return True
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "CatalogSync/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return 200 <= resp.status < 400
    except Exception:
        return False


def main() -> None:
    data = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    for item in data.get("items", []):
        item["active"] = check_url(item.get("url", ""))

    CATALOG_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    kv_url = (
        f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}"
        f"/storage/kv/namespaces/{CF_CATALOG_KV_ID}/values/ACTIVE_CATALOG"
    )
    req = urllib.request.Request(
        kv_url,
        data=json.dumps(data, ensure_ascii=False).encode("utf-8"),
        method="PUT",
        headers={
            "Authorization": f"Bearer {CF_API_TOKEN}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        if resp.status not in (200, 201):
            raise RuntimeError(f"KV upload failed: {resp.status}")
    print("Synced ACTIVE_CATALOG successfully.")


if __name__ == "__main__":
    main()
