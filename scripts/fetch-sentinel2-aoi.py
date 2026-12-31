#!/usr/bin/env python3
"""Fetch a small Sentinel-2 L2A GeoTIFF window from Copernicus Sentinel Hub Process API."""
import argparse
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
PROCESS_URL = "https://sh.dataspace.copernicus.eu/process/v1"
NATIVE_BAND_RESOLUTION_M = {"B02": 10, "B03": 10, "B04": 10, "B08": 10, "B11": 20, "SCL": 20}
EVALSCRIPT = """//VERSION=3
function setup() {
  return {
    input: [{ bands: ["B02", "B03", "B04", "B08", "B11", "SCL"], units: "DN" }],
    output: { bands: 6, sampleType: "FLOAT32" }
  };
}
function evaluatePixel(sample) {
  return [sample.B02, sample.B03, sample.B04, sample.B08, sample.B11, sample.SCL];
}
"""


def square_bbox(latitude, longitude, side_m):
    lat, lon, side = float(latitude), float(longitude), float(side_m)
    if not math.isfinite(lat) or not -90 <= lat <= 90:
        raise ValueError("CENTER_LAT must be between -90 and 90.")
    if not math.isfinite(lon) or not -180 <= lon <= 180:
        raise ValueError("CENTER_LON must be between -180 and 180.")
    if not math.isfinite(side) or not 1 <= side <= 100:
        raise ValueError("SIDE_METERS must be between 1 and 10 metres (maximum target area 100 m²).")
    if abs(lat) >= 89.9:
        raise ValueError("AOI is too close to the poles.")
    half = side / 2
    dy = half / 111320
    dx = half / (111320 * math.cos(math.radians(lat)))
    return [lon - dx, lat - dy, lon + dx, lat + dy]


def buffered_bbox(latitude, longitude, side_m, buffer_m):
    if not math.isfinite(buffer_m) or buffer_m < 0 or buffer_m > 1000:
        raise ValueError("BUFFER_METERS must be between 0 and 1000.")
    lat, lon = float(latitude), float(longitude)
    total_side = float(side_m) + 2 * buffer_m
    if not math.isfinite(lat) or not -90 <= lat <= 90 or abs(lat) >= 89.9:
        raise ValueError("CENTER_LAT is invalid for a buffered AOI.")
    if not math.isfinite(lon) or not -180 <= lon <= 180:
        raise ValueError("CENTER_LON must be between -180 and 180.")
    if not math.isfinite(total_side) or total_side > 2100:
        raise ValueError("Buffered AOI cannot exceed 2100 metres per side.")
    half = total_side / 2
    dy = half / 111320
    dx = half / (111320 * math.cos(math.radians(lat)))
    return [lon - dx, lat - dy, lon + dx, lat + dy]


def get_token(client_id, client_secret):
    body = urllib.parse.urlencode({
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
    }).encode()
    request = urllib.request.Request(
        TOKEN_URL, data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Copernicus OAuth failed with HTTP {exc.code}. Check the OAuth client secrets.") from None
    token = payload.get("access_token")
    if not token:
        raise RuntimeError("Copernicus OAuth response did not contain an access token.")
    return token


def output_grid_dimensions(side_meters, buffer_meters, nominal_spacing_m=10):
    side = float(side_meters)
    buffer = float(buffer_meters)
    spacing_target = float(nominal_spacing_m)
    if not math.isfinite(side) or not 1 <= side <= 100:
        raise ValueError("SIDE_METERS must be between 1 and 10 metres (maximum target area 100 m²).")
    if not math.isfinite(buffer) or not 0 <= buffer <= 1000:
        raise ValueError("BUFFER_METERS must be between 0 and 1000.")
    if not math.isfinite(spacing_target) or spacing_target <= 0:
        raise ValueError("Nominal output spacing must be positive and finite.")
    context_side = side + 2 * buffer
    width = max(1, math.ceil(context_side / spacing_target))
    return width, context_side / width


def request_image(token, bbox, start_date, end_date, output_path, side_meters, buffer_meters):
    width, approximate_pixel_spacing_m = output_grid_dimensions(side_meters, buffer_meters)
    height = width
    body = {
        "input": {
            "bounds": {
                "bbox": bbox,
                "properties": {"crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"},
            },
            "data": [{
                "type": "S2L2A",
                "dataFilter": {
                    "timeRange": {
                        "from": f"{start_date}T00:00:00Z",
                        "to": f"{end_date}T23:59:59Z",
                    },
                    "mosaickingOrder": "leastCC",
                },
            }],
        },
        "output": {
            "width": width,
            "height": height,
            "responses": [{
                "identifier": "default",
                "format": {"type": "image/tiff"},
            }],
        },
        "evalscript": EVALSCRIPT,
    }
    request = urllib.request.Request(
        PROCESS_URL, data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "image/tiff"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            content_type = response.headers.get("Content-Type", "")
            payload = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read(1000).decode("utf-8", errors="replace")
        raise RuntimeError(f"Sentinel Hub Process API failed with HTTP {exc.code}: {detail}") from None
    if not (payload.startswith(b"II*\x00") or payload.startswith(b"MM\x00*")):
        raise RuntimeError(f"Expected GeoTIFF but received Content-Type {content_type or 'unknown'}.")
    with open(output_path, "wb") as handle:
        handle.write(payload)
    return {"width": width, "height": height, "approximate_pixel_spacing_m": approximate_pixel_spacing_m, "bytes": len(payload), "content_type": content_type}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--center-lat", type=float, required=True)
    parser.add_argument("--center-lon", type=float, required=True)
    parser.add_argument("--side-meters", type=float, default=10)
    parser.add_argument("--buffer-meters", type=float, default=100)
    parser.add_argument("--start-date", required=True)
    parser.add_argument("--end-date", required=True)
    parser.add_argument("--output", default="sentinel2-context.tif")
    args = parser.parse_args()
    try:
        start, end = date.fromisoformat(args.start_date), date.fromisoformat(args.end_date)
        if start > end:
            raise ValueError("START_DATE must be on or before END_DATE.")
        target_bbox = square_bbox(args.center_lat, args.center_lon, args.side_meters)
        context_bbox = buffered_bbox(args.center_lat, args.center_lon, args.side_meters, args.buffer_meters)
        client_id, client_secret = os.getenv("CDSE_CLIENT_ID"), os.getenv("CDSE_CLIENT_SECRET")
        if not client_id or not client_secret:
            raise ValueError("CDSE_CLIENT_ID and CDSE_CLIENT_SECRET GitHub secrets are required for image processing.")
        token = get_token(client_id, client_secret)
        result = request_image(token, context_bbox, args.start_date, args.end_date, args.output, args.side_meters, args.buffer_meters)
        metadata = {
            "sensor": "Sentinel-2 L2A",
            "target_bbox_wgs84": target_bbox,
            "context_bbox_wgs84": context_bbox,
            "target_side_meters": args.side_meters,
            "context_buffer_meters": args.buffer_meters,
            "acquisition_window": [args.start_date, args.end_date],
            "nominal_output_spacing_target_m": 10,
            "approximate_output_pixel_spacing_m": result["approximate_pixel_spacing_m"],
            "native_resolution_by_band_m": NATIVE_BAND_RESOLUTION_M,
            "resolution_note": "10 m is the nominal output-spacing target. The requested pixel spacing is estimated from the actual CLI target and buffer dimensions and may differ because the raster dimensions are integer-valued. B11 and SCL are native 20 m inputs resampled onto this output grid; resampling does not improve native resolution.",
            "raster": result,
            "bands": ["B02", "B03", "B04", "B08", "B11", "SCL"],
            "band_map": {"B02": 1, "B03": 2, "B04": 3, "B08": 4, "B11": 5, "SCL": 6},
            "band_units": "DN",
            "cloud_shadow_mask": {"source": "Sentinel-2 Scene Classification Layer", "excluded_classes": [0, 1, 3, 7, 8, 9, 10, 11], "retained_classes": [2, 4, 5, 6]},
            "note": "The context window provides neighbourhood context; it does not improve the native spatial resolution or reveal subsurface depth.",
        }
        with open(args.output + ".json", "w", encoding="utf-8") as handle:
            json.dump(metadata, handle, ensure_ascii=False, indent=2)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
