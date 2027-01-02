#!/usr/bin/env python3
"""Discover distinct Sentinel-2 L2A acquisitions and build a co-registered time stack.

Catalog discovery is separate from Process API retrieval. Each output is requested
around one catalog acquisition timestamp; this is not a multi-date mosaic.
"""
import argparse
import json
import math
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import rasterio

from urban_context_builder import classify
from historical_urban_change import analyze

TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
CATALOG_URL = "https://sh.dataspace.copernicus.eu/catalog/v1/search"
PROCESS_URL = "https://sh.dataspace.copernicus.eu/process/v1"
EVALSCRIPT = """//VERSION=3
function setup() {
  return { input: [{ bands: ["B02","B03","B04","B08","B11","SCL"], units: "DN" }],
           output: { bands: 6, sampleType: "FLOAT32" } };
}
function evaluatePixel(s) { return [s.B02,s.B03,s.B04,s.B08,s.B11,s.SCL]; }
"""
BAND_MAP = {"B02": 1, "B03": 2, "B04": 3, "B08": 4, "B11": 5, "SCL": 6}



def get_token(client_id, client_secret):
    body = urllib.parse.urlencode({"grant_type": "client_credentials",
        "client_id": client_id, "client_secret": client_secret}).encode()
    request = urllib.request.Request(TOKEN_URL, data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Copernicus OAuth failed with HTTP {exc.code}. Check the OAuth client secrets.") from None
    if not payload.get("access_token"):
        raise RuntimeError("Copernicus OAuth response did not contain an access token.")
    return payload["access_token"]

def parse_datetime(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def tile_from_item(item):
    props = item.get("properties") or {}
    tile = props.get("s2:mgrs_tile") or props.get("mgrs:tile")
    if tile:
        return str(tile)
    match = re.search(r"_T(\d{2}[A-Z]{3})_", item.get("id", ""))
    return match.group(1) if match else None


def select_temporal_items(features, start_date, end_date, max_scenes=4, max_cloud=80.0):
    """Choose at most one low-cloud scene per equal temporal bin on a common tile."""
    start, end = date.fromisoformat(start_date), date.fromisoformat(end_date)
    if start > end:
        raise ValueError("START_DATE must not be after END_DATE.")
    candidates = []
    for item in features:
        props = item.get("properties") or {}
        stamp = props.get("datetime")
        if not stamp:
            continue
        acquired = parse_datetime(stamp)
        if not start <= acquired.date() <= end:
            continue
        cloud = props.get("eo:cloud_cover", props.get("cloudCover", 100.0))
        try:
            cloud = float(cloud)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(cloud) or cloud > max_cloud:
            continue
        tile = tile_from_item(item)
        if not tile:
            continue
        candidates.append({"item": item, "date": acquired.date(), "datetime": acquired,
                           "cloud": cloud, "tile": tile})
    if not candidates:
        raise ValueError("Catalog returned no usable Sentinel-2 scenes within the cloud threshold and with a parseable MGRS tile.")

    days = max(1, (end - start).days + 1)
    bin_count = min(max_scenes, days)
    tile_options = {}
    for candidate in candidates:
        offset = (candidate["date"] - start).days
        bucket = min(bin_count - 1, (offset * bin_count) // days)
        tile_options.setdefault(candidate["tile"], {}).setdefault(bucket, []).append(candidate)

    ranked = []
    for tile, buckets in tile_options.items():
        chosen = []
        used_dates = set()
        for bucket in sorted(buckets):
            options = sorted(buckets[bucket], key=lambda x: (x["cloud"], x["datetime"]))
            option = next((x for x in options if x["date"] not in used_dates), None)
            if option:
                chosen.append(option)
                used_dates.add(option["date"])
        ranked.append((len(chosen), -sum(x["cloud"] for x in chosen), tile, chosen))
    _, _, tile, chosen = max(ranked, key=lambda x: (x[0], x[1], x[2]))
    if len(chosen) < 2:
        raise ValueError("Fewer than two distinct acquisition dates on one common MGRS tile; multi-date comparison is not scientifically supportable for this AOI/window.")
    return sorted(chosen, key=lambda x: x["datetime"])


def http_json(url, token, body):
    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/geo+json, application/json"},
        method="POST")
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read(1200).decode("utf-8", errors="replace")
        raise RuntimeError(f"Copernicus API failed with HTTP {exc.code}: {detail}") from None


def catalog_items(token, bbox, start_date, end_date):
    body = {"bbox": bbox, "datetime": f"{start_date}T00:00:00Z/{end_date}T23:59:59Z",
            "collections": ["sentinel-2-l2a"], "limit": 100}
    items, seen = [], set()
    for _ in range(20):
        result = http_json(CATALOG_URL, token, body)
        items.extend(result.get("features", []))
        context = result.get("context") or {}
        next_value = context.get("next")
        if next_value is None or next_value in seen:
            break
        seen.add(next_value)
        body["next"] = next_value
    else:
        raise RuntimeError("Catalog pagination exceeded the 20-page safety limit.")
    return items


def request_scene(token, bbox, acquired, output_path, side_m, buffer_m):
    context_side = side_m + 2 * buffer_m
    width = max(1, math.ceil(context_side / 10))
    stamp_from = (acquired - timedelta(seconds=1)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    stamp_to = (acquired + timedelta(seconds=1)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    body = {"input": {"bounds": {"bbox": bbox, "properties": {"crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"}},
        "data": [{"type": "S2L2A", "dataFilter": {"timeRange": {"from": stamp_from, "to": stamp_to},
                    "mosaickingOrder": "mostRecent"}}]},
        "output": {"width": width, "height": width, "responses": [{"identifier": "default", "format": {"type": "image/tiff"}}]},
        "evalscript": EVALSCRIPT}
    request = urllib.request.Request(PROCESS_URL, data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "image/tiff"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            payload, content_type = response.read(), response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        detail = exc.read(1000).decode("utf-8", errors="replace")
        raise RuntimeError(f"Process API failed for {acquired.isoformat()} with HTTP {exc.code}: {detail}") from None
    if not (payload.startswith(b"II*\x00") or payload.startswith(b"MM\x00*")):
        raise RuntimeError(f"Expected GeoTIFF for {acquired.isoformat()}, received {content_type or 'unknown'}.")
    Path(output_path).write_bytes(payload)
    return {"bytes": len(payload), "content_type": content_type, "width": width, "height": width,
            "nominal_output_spacing_m": context_side / width}


def summarize_scene(path):
    with rasterio.open(path) as src:
        bands = {name: src.read(index, masked=True).astype("float32").filled(np.nan)
                 for name, index in BAND_MAP.items() if name != "SCL"}
        valid = np.ones((src.height, src.width), dtype=bool)
        for values in bands.values():
            valid &= np.isfinite(values)
        scl = src.read(BAND_MAP["SCL"], masked=True).filled(0)
        valid &= np.isin(scl, [2, 4, 5, 6])
        classes, indices, _ = classify(bands, valid)
        counts = {str(code): int(((classes == code) & valid).sum()) for code in range(6)}
        n = int(valid.sum())
        return {"valid_pixels": n, "total_pixels": int(src.width * src.height),
                "valid_fraction": float(n / (src.width * src.height)) if src.width * src.height else None,
                "class_counts": counts,
                "median_indices": {key: float(np.nanmedian(value[valid])) if n else None
                                   for key, value in indices.items()},
                "quality_note": "Rule-based surface context only; thresholds are provisional and not validated geological labels."}


def verify_common_grid(paths):
    with rasterio.open(paths[0]) as first:
        reference = (first.crs, first.transform, first.width, first.height)
    for path in paths[1:]:
        with rasterio.open(path) as src:
            if (src.crs, src.transform, src.width, src.height) != reference:
                raise ValueError("Downloaded acquisitions are not exactly co-registered on the requested output grid; refusing time-series comparison.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--center-lat", type=float, required=True)
    parser.add_argument("--center-lon", type=float, required=True)
    parser.add_argument("--side-meters", type=float, default=10)
    parser.add_argument("--buffer-meters", type=float, default=100)
    parser.add_argument("--start-date", required=True)
    parser.add_argument("--end-date", required=True)
    parser.add_argument("--max-scenes", type=int, default=4, choices=range(2, 9))
    parser.add_argument("--max-cloud-cover", type=float, default=80.0)
    parser.add_argument("--output-dir", default="sentinel2-timeseries")
    args = parser.parse_args()
    try:
        if not (-90 <= args.center_lat <= 90 and -180 <= args.center_lon <= 180) or abs(args.center_lat) >= 89.9:
            raise ValueError("Invalid WGS84 AOI centre.")
        if not (1 <= args.side_meters <= 30 and 0 <= args.buffer_meters <= 1000):
            raise ValueError("Target side must be 1–30 m (maximum 900 m²) and context buffer 0–1000 m.")
        if not (0 <= args.max_cloud_cover <= 100):
            raise ValueError("Maximum cloud cover must be between 0 and 100.")
        start, end = date.fromisoformat(args.start_date), date.fromisoformat(args.end_date)
        if start > end:
            raise ValueError("START_DATE must be on or before END_DATE.")
        lat, lon = args.center_lat, args.center_lon
        half = (args.side_meters + 2 * args.buffer_meters) / 2
        bbox = [lon-half/(111320*math.cos(math.radians(lat))), lat-half/111320,
                lon+half/(111320*math.cos(math.radians(lat))), lat+half/111320]
        client_id, client_secret = os.getenv("CDSE_CLIENT_ID"), os.getenv("CDSE_CLIENT_SECRET")
        if not client_id or not client_secret:
            raise ValueError("CDSE_CLIENT_ID and CDSE_CLIENT_SECRET GitHub secrets are required.")
        token = get_token(client_id, client_secret)
        features = catalog_items(token, bbox, args.start_date, args.end_date)
        selected = select_temporal_items(features, args.start_date, args.end_date, args.max_scenes, args.max_cloud_cover)
        outdir = Path(args.output_dir); outdir.mkdir(parents=True, exist_ok=True)
        manifest_scenes, paths = [], []
        for index, scene in enumerate(selected, 1):
            stamp = scene["datetime"]
            date_tag = stamp.strftime("%Y%m%dT%H%M%S")
            raster_path = outdir / f"sentinel2-{date_tag}.tif"
            metadata_path = outdir / f"sentinel2-{date_tag}.json"
            raster_meta = request_scene(token, bbox, stamp, str(raster_path), args.side_meters, args.buffer_meters)
            summary = summarize_scene(str(raster_path))
            item = scene["item"]
            metadata = {"sensor": "Sentinel-2 MSI L2A", "collection": "sentinel-2-l2a",
                "catalog_item_id": item.get("id"), "acquisition_datetime_utc": stamp.isoformat(),
                "mgrs_tile": scene["tile"], "scene_cloud_cover_percent": scene["cloud"],
                "target_side_meters": args.side_meters, "context_buffer_meters": args.buffer_meters,
                "context_bbox_wgs84": bbox, "bands": list(BAND_MAP), "band_map": BAND_MAP,
                "native_resolution_by_band_m": {"B02":10,"B03":10,"B04":10,"B08":10,"B11":20,"SCL":20},
                "raster": raster_meta, "surface_summary": summary,
                "selection_method": "Catalog scene metadata; lowest cloud-cover candidate in each equal temporal bin on a common MGRS tile.",
                "time_filter": "Process API request constrained to catalog acquisition datetime ±1 second; verify product provenance in returned metadata where available.",
                "limitations": ["Output grid spacing is not native resolution.", "B11 and SCL are native 20 m resampled to output grid.",
                    "Surface classes are provisional context, not geological labels.", "No subsurface target or depth inference."]}
            metadata_path.write_text(json.dumps(metadata, indent=2, allow_nan=False)+"\n", encoding="utf-8")
            manifest_scenes.append({"date": stamp.date().isoformat(), "datetime": stamp.isoformat(),
                "catalog_item_id": item.get("id"), "mgrs_tile": scene["tile"], "cloud_cover_percent": scene["cloud"],
                "raster": str(raster_path), "metadata": str(metadata_path), "summary": summary})
            paths.append(str(raster_path))
        verify_common_grid(paths)
        comparisons = []
        for before, after in zip(paths, paths[1:]):
            result = analyze(before, after, BAND_MAP)
            comparisons.append(result)
        manifest = {"schema_version":"1.0", "sensor":"Sentinel-2 L2A", "requested_window":[args.start_date,args.end_date],
            "target_side_meters":args.side_meters, "context_buffer_meters":args.buffer_meters, "context_bbox_wgs84":bbox,
            "selection_count":len(manifest_scenes), "scenes":manifest_scenes,
            "grid_validation":"all acquisitions have identical CRS, transform, width and height"}
        (outdir/"manifest.json").write_text(json.dumps(manifest,indent=2,allow_nan=False)+"\n",encoding="utf-8")
        summary = {"schema_version":"1.0","module":"sentinel2-multitemporal-urban-change-v1",
            "scene_count":len(manifest_scenes),"dates":[x["date"] for x in manifest_scenes],
            "comparisons":comparisons,
            "interpretation":"Adjacent-date optical surface change only. It does not establish subsurface causes or targets.",
            "limitations":["Catalog cloud cover is scene-level, not AOI pixel-level QA.", "Acquisition-time filtering is constrained to ±1 second and must be checked against product metadata.",
                "No resampling is performed for comparison; grid mismatch aborts.", "No change does not exclude buried targets.",
                "No cavity/metal identity, probability or depth is inferred."]}
        (outdir/"historical-urban-timeseries.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n",encoding="utf-8")
        print(json.dumps({"ok":True,"manifest":str(outdir/"manifest.json"),"summary":str(outdir/"historical-urban-timeseries.json"),
            "scene_count":len(manifest_scenes),"dates":manifest["scenes"] and [x["date"] for x in manifest_scenes],
            "grid_validation":manifest["grid_validation"]},indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"ok":False,"error":str(exc)},ensure_ascii=False),file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
