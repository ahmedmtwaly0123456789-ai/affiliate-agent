#!/usr/bin/env python3
"""Discover NASA HLS v2 scenes covering a Prithvi-sized native 30 m context.

This step searches public CMR-STAC metadata only. HLS COG assets may require
NASA Earthdata authentication; this script never downloads or embeds credentials.
"""
import argparse
import json
import math
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

STAC_SEARCH = "https://cmr.earthdata.nasa.gov/stac/LPCLOUD/search"
COLLECTIONS = ["HLSL30.v2.0", "HLSS30.v2.0"]
BANDS = ["B02", "B03", "B04", "B05", "B06", "B07"]
TILE_RE = re.compile(r"\.T(\d{2}[A-Z]{3})\.")

def context_bbox(lat, lon, side_m=8000):
    if not math.isfinite(lat) or not -90 <= lat <= 90 or abs(lat) >= 89.9:
        raise ValueError("Latitude must be finite and between -89.9 and 89.9.")
    if not math.isfinite(lon) or not -180 <= lon <= 180:
        raise ValueError("Longitude must be finite and between -180 and 180.")
    if not math.isfinite(side_m) or side_m < 6720 or side_m > 50000:
        raise ValueError("Context side must be 6,720–50,000 m to cover the 224x224 Prithvi patch.")
    half = side_m / 2
    dy = half / 111320
    dx = half / (111320 * math.cos(math.radians(lat)))
    return [lon-dx, lat-dy, lon+dx, lat+dy]

def request_json(url, payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={
        "Accept": "application/geo+json, application/json",
        **({"Content-Type": "application/json"} if data is not None else {})
    }, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read(1000).decode("utf-8", errors="replace")
        raise RuntimeError(f"NASA CMR-STAC returned HTTP {exc.code}: {detail}") from None

def collect_items(payload, max_pages=20):
    page = request_json(STAC_SEARCH, payload)
    features = list(page.get("features", []))
    pages = 1
    while pages < max_pages:
        next_link = next((x.get("href") for x in page.get("links", []) if x.get("rel") == "next"), None)
        if not next_link:
            break
        page = request_json(next_link)
        features.extend(page.get("features", []))
        pages += 1
    return features, pages

def normalize_item(item):
    props = item.get("properties") or {}
    item_id = item.get("id", "")
    tile_match = TILE_RE.search(item_id)
    assets = item.get("assets") or {}
    asset_map = {}
    for band in BANDS:
        asset = assets.get(band)
        if isinstance(asset, dict) and asset.get("href"):
            asset_map[band] = asset["href"]
    return {
        "id": item_id,
        "collection": item.get("collection"),
        "datetime": props.get("datetime") or props.get("start_datetime"),
        "tile": tile_match.group(1) if tile_match else None,
        "cloud_cover": props.get("eo:cloud_cover", props.get("cloud_cover")),
        "bands_available": sorted(asset_map),
        "band_assets": asset_map,
        "qa_assets": {k: v.get("href") for k, v in assets.items()
                      if "fmask" in k.lower() or k.lower() in ("qa", "qa_pixel")},
        "license": item.get("collection") or props.get("license"),
    }

def select_candidate_stack(items):
    by_tile = {}
    for item in items:
        if len(item["band_assets"]) != len(BANDS) or not item["datetime"] or not item["tile"]:
            continue
        by_tile.setdefault(item["tile"], []).append(item)
    stacks = []
    for tile, scenes in by_tile.items():
        scenes.sort(key=lambda x: (float("inf") if x["cloud_cover"] is None else float(x["cloud_cover"]), x["datetime"]))
        chosen = sorted(scenes[:max(4, min(len(scenes), 12))], key=lambda x: x["datetime"])
        if len(chosen) >= 4:
            # Keep four distinct acquisitions, spanning the available date range.
            indexes = [round(i * (len(chosen)-1) / 3) for i in range(4)]
            stack = [chosen[i] for i in indexes]
            if len({x["datetime"] for x in stack}) == 4:
                stacks.append({"tile": tile, "scenes": stack})
    stacks.sort(key=lambda x: (sum(float(s["cloud_cover"]) for s in x["scenes"] if s["cloud_cover"] is not None), x["tile"]))
    return stacks

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--center-lat", type=float, required=True)
    p.add_argument("--center-lon", type=float, required=True)
    p.add_argument("--start-date", required=True)
    p.add_argument("--end-date", required=True)
    p.add_argument("--context-side-meters", type=float, default=8000)
    p.add_argument("--output", default="hls-catalog.json")
    a = p.parse_args()
    try:
        start, end = date.fromisoformat(a.start_date), date.fromisoformat(a.end_date)
        if start > end:
            raise ValueError("Start date must be on or before end date.")
        bbox = context_bbox(a.center_lat, a.center_lon, a.context_side_meters)
        polygon = {"type": "Polygon", "coordinates": [[[bbox[0],bbox[1]],[bbox[2],bbox[1]],[bbox[2],bbox[3]],[bbox[0],bbox[3]],[bbox[0],bbox[1]]]]}
        payload = {"collections": COLLECTIONS, "intersects": polygon,
                   "datetime": f"{start.isoformat()}T00:00:00Z/{end.isoformat()}T23:59:59Z",
                   "limit": 100}
        raw, pages = collect_items(payload)
        items = [normalize_item(x) for x in raw]
        stacks = select_candidate_stack(items)
        result = {
            "status": "catalogue_candidates_found" if stacks else "no_compatible_four_scene_stack",
            "catalogue": "NASA CMR-STAC LPCLOUD",
            "catalogue_search_url": STAC_SEARCH,
            "collections": COLLECTIONS,
            "aoi": {"center_latitude": a.center_lat, "center_longitude": a.center_lon,
                    "context_bbox_wgs84": bbox, "context_side_meters": a.context_side_meters},
            "date_range": [start.isoformat(), end.isoformat()],
            "required_input": {"source": "NASA HLS v2", "native_pixel_size_m": 30,
                "patch_pixels": [224,224], "minimum_ground_footprint_m": [6720,6720],
                "band_order": BANDS, "scene_count": 4},
            "items_returned": len(items), "pages_read": pages,
            "compatible_scene_count": sum(1 for x in items if len(x["band_assets"]) == 6 and x["tile"]),
            "candidate_stacks": stacks[:5],
            "access_note": "STAC metadata discovery is public. HLS COG download may require NASA Earthdata Login; no imagery was downloaded by this step.",
            "interpretation": "Scene discovery only. No feature extraction, cavity detection or depth estimation was performed."
        }
        with open(a.output, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(json.dumps({k: result[k] for k in ("status","items_returned","compatible_scene_count","pages_read","output")}, indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"status":"catalogue_query_failed","error_type":type(exc).__name__,"error":str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
