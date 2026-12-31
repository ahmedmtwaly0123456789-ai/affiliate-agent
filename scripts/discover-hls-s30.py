#!/usr/bin/env python3
"""Discover four temporally distributed HLS V2 S30 scenes and emit an asset manifest.

This performs metadata discovery only. It does not download protected COG assets,
run Fmask, prepare model tensors, or invoke Prithvi.
"""
import argparse
import datetime as dt
import json
import math
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict

STAC_SEARCH = "https://cmr.earthdata.nasa.gov/stac/LPCLOUD/search"
STAC_HOST = "cmr.earthdata.nasa.gov"
COLLECTION = "HLSS30.v2.0"
REQUIRED_ASSETS = ["B02", "B03", "B04", "B05", "B06", "B07", "Fmask"]
TILE_RE = re.compile(r"HLS\.S30\.(T\d{2}[A-Z]{3})\.", re.IGNORECASE)


def validate_bbox(values):
    if len(values) != 4:
        raise ValueError("bbox must contain west,south,east,north.")
    west, south, east, north = [float(x) for x in values]
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("Invalid ordered WGS84 bbox.")
    return [west, south, east, north]


def validate_dates(start, end):
    first = dt.date.fromisoformat(start)
    last = dt.date.fromisoformat(end)
    if first > last:
        raise ValueError("start-date must be on or before end-date.")
    return first, last


def parse_datetime(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(dt.timezone.utc)
    except ValueError:
        return None


def item_tile(item):
    match = TILE_RE.search(str(item.get("id", "")))
    return match.group(1).upper() if match else None


def item_date(item):
    props = item.get("properties") or {}
    value = props.get("datetime") or props.get("start_datetime")
    parsed = parse_datetime(value)
    return parsed.date() if parsed else None


def item_cloud_cover(item):
    props = item.get("properties") or {}
    value = props.get("eo:cloud_cover")
    try:
        number = float(value)
        return number if math.isfinite(number) and 0 <= number <= 100 else None
    except (TypeError, ValueError):
        return None


def item_bbox_contains(item, query_bbox):
    value = item.get("bbox")
    if not isinstance(value, list) or len(value) < 4:
        return False
    west, south, east, north = [float(x) for x in value[:4]]
    qwest, qsouth, qeast, qnorth = query_bbox
    return west <= qwest and south <= qsouth and east >= qeast and north >= qnorth


def asset_map(item):
    assets = item.get("assets") or {}
    by_key = {str(key).lower(): value for key, value in assets.items()}
    result = {}
    missing = []
    for name in REQUIRED_ASSETS:
        asset = by_key.get(name.lower())
        href = asset.get("href") if isinstance(asset, dict) else None
        if not href:
            missing.append(name)
            continue
        parsed = urllib.parse.urlparse(href)
        if parsed.scheme != "https" or parsed.hostname != "data.lpdaac.earthdatacloud.nasa.gov":
            missing.append(name)
            continue
        if not parsed.path.lower().endswith(f".{name.lower()}.tif"):
            missing.append(name)
            continue
        result[name] = href
    return result, missing


def summarize_item(item, query_bbox):
    date = item_date(item)
    tile = item_tile(item)
    assets, missing = asset_map(item)
    covers = item_bbox_contains(item, query_bbox)
    reason = None
    if not date:
        reason = "missing_or_invalid_acquisition_datetime"
    elif not tile:
        reason = "not_a_recognized_hls_s30_granule"
    elif not covers:
        reason = "granule_bbox_does_not_cover_full_context_bbox"
    elif missing:
        reason = "missing_required_cog_assets"
    return {
        "id": item.get("id"),
        "date": date.isoformat() if date else None,
        "tile": tile,
        "cloud_cover_percent": item_cloud_cover(item),
        "assets": assets,
        "missing_assets": missing,
        "bbox_covers_context": covers,
        "eligible": reason is None,
        "rejection_reason": reason,
    }


def time_bins(start, end, count=4):
    total = (end - start).days + 1
    bins = []
    for index in range(count):
        begin_offset = (total * index) // count
        end_offset = (total * (index + 1)) // count - 1
        if end_offset < begin_offset:
            bins.append(None)
        else:
            bins.append((start + dt.timedelta(days=begin_offset),
                         start + dt.timedelta(days=end_offset)))
    return bins


def select_four_scenes(summaries, start, end):
    bins = time_bins(start, end, 4)
    if any(x is None for x in bins):
        return [], {"reason": "date_range_too_short_for_four_distinct_temporal_bins"}
    by_tile = defaultdict(list)
    for scene in summaries:
        if scene["eligible"]:
            by_tile[scene["tile"]].append(scene)
    choices = []
    for tile, scenes in by_tile.items():
        selected = []
        for bin_range in bins:
            bin_start, bin_end = bin_range
            candidates = [s for s in scenes if bin_start <= dt.date.fromisoformat(s["date"]) <= bin_end]
            if not candidates:
                selected = []
                break
            midpoint = bin_start + (bin_end - bin_start) / 2
            candidates.sort(key=lambda s: (
                s["cloud_cover_percent"] if s["cloud_cover_percent"] is not None else 101,
                abs((dt.date.fromisoformat(s["date"]) - midpoint).days),
                s["date"], s["id"]
            ))
            selected.append(candidates[0])
        if len(selected) == 4 and len({s["date"] for s in selected}) == 4:
            mean_cloud = sum((s["cloud_cover_percent"] if s["cloud_cover_percent"] is not None else 100)
                             for s in selected) / 4
            choices.append((mean_cloud, tile, selected))
    if not choices:
        return [], {"reason": "no_single_s30_tile_has_one_eligible_scene_in_each_temporal_bin",
                    "temporal_bins": [[a.isoformat(), b.isoformat()] for a, b in bins]}
    choices.sort(key=lambda x: (x[0], x[1]))
    mean_cloud, tile, selected = choices[0]
    return selected, {"selected_tile": tile, "mean_scene_cloud_cover_percent": mean_cloud,
                      "temporal_bins": [[a.isoformat(), b.isoformat()] for a, b in bins]}


def fetch_json(url, payload=None, timeout=90):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != STAC_HOST or not parsed.path.startswith("/stac/LPCLOUD/"):
        raise ValueError("Refusing to follow a CMR-STAC pagination link outside the official NASA LPCLOUD endpoint.")
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Accept": "application/geo+json, application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers,
                                     method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read(1200).decode("utf-8", errors="replace")
        raise RuntimeError(f"NASA CMR-STAC returned HTTP {exc.code}: {detail}") from None
    except urllib.error.URLError as exc:
        raise RuntimeError(f"NASA CMR-STAC network error: {exc.reason}") from None


def search_items(bbox, start, end, fetcher=fetch_json):
    payload = {
        "collections": [COLLECTION],
        "bbox": bbox,
        "datetime": f"{start.isoformat()}T00:00:00Z/{end.isoformat()}T23:59:59Z",
        "limit": 500
    }
    url, body = STAC_SEARCH, payload
    items, seen = [], set()
    pages = 0
    while url and pages < 20:
        response = fetcher(url, body)
        pages += 1
        features = response.get("features") or response.get("items") or []
        for item in features:
            item_id = item.get("id")
            if item_id and item_id not in seen:
                seen.add(item_id)
                items.append(item)
        next_link = next((link for link in response.get("links", []) if link.get("rel") == "next"), None)
        if not next_link:
            url = None
            break
        href = next_link.get("href")
        if href and not urllib.parse.urlparse(href).scheme:
            href = urllib.parse.urljoin(STAC_SEARCH, href)
        url = href
        body = next_link.get("body") if str(next_link.get("method", "GET")).upper() == "POST" else None
    return items, pages, bool(url and pages >= 20)


def discover(bbox, start, end, latitude, longitude, fetcher=fetch_json):
    try:
        items, pages, truncated = search_items(bbox, start, end, fetcher)
        summaries = [summarize_item(item, bbox) for item in items]
        selected, selection = select_four_scenes(summaries, start, end)
        if len(selected) != 4:
            return {
                "status": "insufficient_hls_s30_temporal_coverage",
                "provider": "NASA CMR-STAC / LP DAAC",
                "collection": COLLECTION,
                "query_bbox_wgs84": bbox,
                "date_range": [start.isoformat(), end.isoformat()],
                "item_count": len(items),
                "eligible_item_count": sum(1 for s in summaries if s["eligible"]),
                "selected_scene_count": 0,
                "pages_read": pages,
                "pagination_truncated": truncated,
                "selection": selection,
                "rejected_items": [s for s in summaries if not s["eligible"]][:100],
                "earthdata_login_required_for_assets": True,
                "assets_downloaded": False,
                "prithvi_run": False,
                "note": "No four-date same-tile asset manifest was produced. This is not evidence that HLS observations do not exist outside the search window or current catalogue response."
            }
        scenes = []
        for scene in selected:
            scenes.append({
                "date": scene["date"],
                "bands": {band: scene["assets"][band] for band in REQUIRED_ASSETS if band != "Fmask"},
                "fmask": scene["assets"]["Fmask"],
                "item_id": scene["id"],
                "tile": scene["tile"],
                "cloud_cover_percent": scene["cloud_cover_percent"]
            })
        manifest = {
            "status": "hls_s30_manifest_ready",
            "source": "NASA HLS V2 S30",
            "collection": COLLECTION,
            "center_wgs84": {"latitude": latitude, "longitude": longitude},
            "query_bbox_wgs84": bbox,
            "date_range": [start.isoformat(), end.isoformat()],
            "scenes": scenes,
            "earthdata_login_required_for_assets": True,
            "assets_downloaded": False
        }
        return {
            "status": "hls_s30_manifest_ready",
            "provider": "NASA CMR-STAC / LP DAAC",
            "collection": COLLECTION,
            "query_bbox_wgs84": bbox,
            "date_range": [start.isoformat(), end.isoformat()],
            "item_count": len(items),
            "eligible_item_count": sum(1 for s in summaries if s["eligible"]),
            "selected_scene_count": 4,
            "selected_dates": [s["date"] for s in selected],
            "selected_tile": selection["selected_tile"],
            "selection": selection,
            "pages_read": pages,
            "pagination_truncated": truncated,
            "earthdata_login_required_for_assets": True,
            "assets_downloaded": False,
            "prithvi_run": False,
            "manifest": manifest,
            "rejected_items": [s for s in summaries if not s["eligible"]][:100]
        }
    except Exception as exc:
        return {
            "status": "provider_unavailable_or_search_failed",
            "provider_error": str(exc),
            "assets_downloaded": False,
            "prithvi_run": False,
            "note": "Provider failure or incomplete STAC metadata is not evidence that no HLS observations exist."
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bbox", required=True, help="WGS84 west,south,east,north for the 6.72 km context patch.")
    parser.add_argument("--start-date", required=True)
    parser.add_argument("--end-date", required=True)
    parser.add_argument("--center-lat", type=float, required=True)
    parser.add_argument("--center-lon", type=float, required=True)
    parser.add_argument("--output", default="hls-s30-discovery.json")
    parser.add_argument("--manifest-output", default="hls-s30-manifest.json")
    args = parser.parse_args()
    try:
        bbox = validate_bbox(args.bbox.split(","))
        start, end = validate_dates(args.start_date, args.end_date)
        if not math.isfinite(args.center_lat) or not -90 <= args.center_lat <= 90:
            raise ValueError("Invalid WGS84 latitude.")
        if not math.isfinite(args.center_lon) or not -180 <= args.center_lon <= 180:
            raise ValueError("Invalid WGS84 longitude.")
        result = discover(bbox, start, end, args.center_lat, args.center_lon)
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        if result.get("manifest"):
            with open(args.manifest_output, "w", encoding="utf-8") as handle:
                json.dump(result["manifest"], handle, ensure_ascii=False, indent=2)
                handle.write("\n")
        print(json.dumps({"status": result["status"], "selected_scene_count": result.get("selected_scene_count", 0),
                          "manifest": args.manifest_output if result.get("manifest") else None,
                          "assets_downloaded": False}, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "not_run", "error_type": type(exc).__name__,
                          "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
