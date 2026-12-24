import json
import os
import urllib.request

CF_ACCOUNT_ID = os.environ["CF_ACCOUNT_ID"]
CF_CHAT_KV_ID = os.environ["CF_CHAT_KV_ID"]
CF_API_TOKEN = os.environ["CF_API_TOKEN"]
TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]


def list_prefix(prefix: str, limit: int = 200) -> list[dict]:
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


def main() -> None:
    clicks = list_prefix("click:", limit=200)
    convs = list_prefix("conv:", limit=200)
    rev = sum(float(c.get("revenue_usd") or 0) for c in convs)

    by_prod: dict[str, int] = {}
    for c in clicks:
        pid = c.get("product_id", "unknown")
        by_prod[pid] = by_prod.get(pid, 0) + 1

    top = "\n".join(f"• {k}: {v} نقرة" for k, v in sorted(by_prod.items(), key=lambda x: -x[1])[:5]) or "لا توجد نقرات"
    msg = f"📊 التقرير الأسبوعي\nإجمالي النقرات: {len(clicks)}\nالتحويلات المسجلة: {len(convs)}\nالإيرادات: ${rev:.2f}\n\n{top}"

    tg_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = json.dumps({"chat_id": TELEGRAM_CHAT_ID, "text": msg}).encode("utf-8")
    req = urllib.request.Request(tg_url, data=payload, headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=15).read()
    print("Report sent.")


if __name__ == "__main__":
    main()
