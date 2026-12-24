import csv
import json
import os
import shutil
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CATALOG_PATH = ROOT / "catalog.json"
CONVERSIONS_PATH = ROOT / "data" / "conversions.csv"
HISTORY_DIR = ROOT / "weights_history"

CF_ACCOUNT_ID = os.environ["CF_ACCOUNT_ID"]
CF_CHAT_KV_ID = os.environ["CF_CHAT_KV_ID"]
CF_CATALOG_KV_ID = os.environ["CF_CATALOG_KV_ID"]
CF_API_TOKEN = os.environ["CF_API_TOKEN"]


def list_kv_values(prefix: str, limit: int = 200) -> list[dict]:
    url = (
        f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}"
        f"/storage/kv/namespaces/{CF_CHAT_KV_ID}/keys?prefix={prefix}&limit={limit}"
    )
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {CF_API_TOKEN}"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        keys = json.loads(resp.read().decode("utf-8")).get("result", [])

    rows = []
    for k in keys:
        val_url = (
            f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}"
            f"/storage/kv/namespaces/{CF_CHAT_KV_ID}/values/{k['name']}"
        )
        try:
            vreq = urllib.request.Request(val_url, headers={"Authorization": f"Bearer {CF_API_TOKEN}"})
            with urllib.request.urlopen(vreq, timeout=15) as vresp:
                rows.append(json.loads(vresp.read().decode("utf-8")))
        except Exception:
            continue
    return rows


def load_conversions() -> dict[str, float]:
    conv: dict[str, float] = {}
    if CONVERSIONS_PATH.exists():
        with CONVERSIONS_PATH.open("r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                pid = (row.get("product_id") or "").strip()
                if not pid:
                    continue
                c = float(row.get("conversions") or 0)
                r = float(row.get("revenue_usd") or 0)
                conv[pid] = conv.get(pid, 0.0) + c + (r * 0.02)

    for rec in list_kv_values("conv:", limit=200):
        pid = str(rec.get("product_id") or "").strip()
        if not pid:
            continue
        c = float(rec.get("conversions") or 0)
        r = float(rec.get("revenue_usd") or 0)
        conv[pid] = conv.get(pid, 0.0) + c + (r * 0.02)
    return conv


def main() -> None:
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    shutil.copy2(CATALOG_PATH, HISTORY_DIR / f"catalog_{stamp}.json")

    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    clicks = list_kv_values("click:", limit=200)
    conv_scores = load_conversions()

    click_counts: dict[str, int] = {}
    for c in clicks:
        pid = str(c.get("product_id") or "").strip()
        if pid:
            click_counts[pid] = click_counts.get(pid, 0) + 1

    for item in catalog.get("items", []):
        pid = item.get("id", "")
        base = float(item.get("priority") or 1.0)
        signal = (click_counts.get(pid, 0) * 0.05) + (conv_scores.get(pid, 0.0) * 0.25)
        new_score = round(max(0.2, min(base * 2.5, base + signal)), 4)
        item["dynamic_score"] = new_score

    CATALOG_PATH.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    kv_url = (
        f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}"
        f"/storage/kv/namespaces/{CF_CATALOG_KV_ID}/values/ACTIVE_CATALOG"
    )
    req = urllib.request.Request(
        kv_url,
        data=json.dumps(catalog, ensure_ascii=False).encode("utf-8"),
        method="PUT",
        headers={
            "Authorization": f"Bearer {CF_API_TOKEN}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        if resp.status not in (200, 201):
            raise RuntimeError(f"KV upload failed: {resp.status}")
    print("Weights updated and synced.")


if __name__ == "__main__":
    main()
