"""Calculate affiliate performance metrics and recommendations."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import kv_list_json, load_catalog, storage_mode

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_PATH = ROOT / "data" / "performance_reports.json"


def main() -> int:
    mode = storage_mode()
    clicks = kv_list_json("click:", scope="events", limit=20000) if mode != "none" else []
    conversions = kv_list_json("conv:", scope="events", limit=5000) if mode != "none" else []
    valid = [item for item in conversions if not item.get("refunded")]
    revenue = sum(float(item.get("revenue_usd") or 0) for item in valid)
    cost = float(os.environ.get("AFFILIATE_CAMPAIGN_COST") or 0)
    profit = revenue - cost
    roi = ((profit / cost) * 100) if cost > 0 else 0
    epc = revenue / len(clicks) if clicks else 0
    conversion_rate = (len(valid) / len(clicks) * 100) if clicks else 0
    by_product: dict[str, int] = {}
    for click in clicks:
        pid = str(click.get("product_id") or "unknown")
        by_product[pid] = by_product.get(pid, 0) + 1
    top = sorted(by_product.items(), key=lambda item: item[1], reverse=True)[:10]
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "storage": mode,
        "totals": {
            "clicks": len(clicks),
            "conversions": len(valid),
            "revenue_usd": round(revenue, 2),
            "conversion_rate_pct": round(conversion_rate, 2),
            "epc_usd": round(epc, 3),
            "cost_usd": round(cost, 2),
            "profit_usd": round(profit, 2),
            "roi_pct": round(roi, 2),
        },
        "top_products": [{"product_id": pid, "clicks": count} for pid, count in top],
        "recommendations": [
            "Focus on the highest-EPC products only after enough data exists.",
            "Keep honest pros and cons in every high-performing post.",
        ] if clicks else ["Collect at least 30 clicks before optimizing."],
        "catalog_count": len(load_catalog().get("items", [])),
    }
    OUTPUT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
