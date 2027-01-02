#!/usr/bin/env python3
"""Fetch Sentinel-1 IW dual-polarization GRD backscatter from Copernicus Sentinel Hub."""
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
IW_GRD_HR_NATIVE_RESOLUTION_RANGE_AZIMUTH_M = {"range": [20.3, 20.5], "azimuth": [22.5, 22.6]}
EVALSCRIPT = """//VERSION=3
function setup() {
  return {
    input: ["VV", "VH"],
    output: { id: "default", bands: 2, sampleType: SampleType.FLOAT32 }
  };
}
function evaluatePixel(samples) {
  return [samples.VV, samples.VH];
}
"""


def bbox_from_center(lat, lon, side):
    lat, lon, side = float(lat), float(lon), float(side)
    if not math.isfinite(lat) or not -90 <= lat <= 90 or abs(lat) >= 89.9:
        raise ValueError("CENTER_LAT is invalid.")
    if not math.isfinite(lon) or not -180 <= lon <= 180:
        raise ValueError("CENTER_LON is invalid.")
    if not math.isfinite(side) or side < 1 or side > 2100:
        raise ValueError("AOI side must be between 1 and 2100 metres.")
    half = side / 2
    dy = half / 111320
    dx = half / (111320 * math.cos(math.radians(lat)))
    return [lon - dx, lat - dy, lon + dx, lat + dy]


def validate_target_and_buffer(side_meters, buffer_meters):
    side, buffer = float(side_meters), float(buffer_meters)
    if not math.isfinite(side) or not 1 <= side <= 30:
        raise ValueError("SIDE_METERS must be between 1 and 30 metres (maximum target area 900 m²).")
    if not math.isfinite(buffer) or not 0 <= buffer <= 1000:
        raise ValueError("BUFFER_METERS must be between 0 and 1000.")
    return side, buffer


def get_token():
    client_id, secret = os.getenv("CDSE_CLIENT_ID"), os.getenv("CDSE_CLIENT_SECRET")
    if not client_id or not secret:
        raise ValueError("CDSE_CLIENT_ID and CDSE_CLIENT_SECRET GitHub secrets are required.")
    data = urllib.parse.urlencode({
        "grant_type": "client_credentials", "client_id": client_id, "client_secret": secret
    }).encode()
    req = urllib.request.Request(TOKEN_URL, data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=45) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Copernicus OAuth failed with HTTP {exc.code}.") from None
    if not payload.get("access_token"):
        raise RuntimeError("Copernicus OAuth response did not contain an access token.")
    return payload["access_token"]


def fetch(token, bbox, start, end, output_path, side, buffer):
    width = max(1, math.ceil((side + 2 * buffer) / 10))
    body = {
        "input": {
            "bounds": {"bbox": bbox, "properties": {"crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"}},
            "data": [{
                "type": "sentinel-1-grd",
                "dataFilter": {
                    "timeRange": {"from": f"{start}T00:00:00Z", "to": f"{end}T23:59:59Z"},
                    "acquisitionMode": "IW",
                    "polarization": "DV",
                    "resolution": "HIGH",
                    "orbitDirection": "DESCENDING",
                },
                "processing": {
                    "backCoeff": "GAMMA0_ELLIPSOID",
                    "orthorectify": True,
                    "speckleFilter": {"type": "LEE", "windowSizeX": 5, "windowSizeY": 5},
                },
            }],
        },
        "output": {
            "width": width, "height": width,
            "responses": [{"identifier": "default", "format": {"type": "image/tiff"}}],
        },
        "evalscript": EVALSCRIPT,
    }
    req = urllib.request.Request(PROCESS_URL, data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "image/tiff"},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=180) as response:
            content_type, payload = response.headers.get("Content-Type", ""), response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read(1000).decode("utf-8", errors="replace")
        raise RuntimeError(f"Sentinel-1 Process API failed with HTTP {exc.code}: {detail}") from None
    if not (payload.startswith(b"II*\x00") or payload.startswith(b"MM\x00*")):
        raise RuntimeError(f"Expected GeoTIFF but received Content-Type {content_type or 'unknown'}.")
    with open(output_path, "wb") as handle:
        handle.write(payload)
    return {"width": width, "height": width, "bytes": len(payload), "content_type": content_type}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--center-lat", type=float, required=True)
    parser.add_argument("--center-lon", type=float, required=True)
    parser.add_argument("--side-meters", type=float, default=10)
    parser.add_argument("--buffer-meters", type=float, default=100)
    parser.add_argument("--start-date", required=True)
    parser.add_argument("--end-date", required=True)
    parser.add_argument("--output", default="sentinel1-context.tif")
    args = parser.parse_args()
    try:
        start, end = date.fromisoformat(args.start_date), date.fromisoformat(args.end_date)
        if start > end:
            raise ValueError("START_DATE must be on or before END_DATE.")
        args.side_meters, args.buffer_meters = validate_target_and_buffer(args.side_meters, args.buffer_meters)
        target = bbox_from_center(args.center_lat, args.center_lon, args.side_meters)
        context = bbox_from_center(args.center_lat, args.center_lon, args.side_meters + 2 * args.buffer_meters)
        result = fetch(get_token(), context, args.start_date, args.end_date, args.output,
                       args.side_meters, args.buffer_meters)
        metadata = {
            "sensor": "Sentinel-1 IW GRD",
            "polarizations": ["VV", "VH"],
            "backscatter": "Gamma0 ellipsoid, linear power",
            "orbit_direction": "DESCENDING",
            "target_bbox_wgs84": target,
            "context_bbox_wgs84": context,
            "target_side_meters": args.side_meters,
            "context_buffer_meters": args.buffer_meters,
            "acquisition_window": [args.start_date, args.end_date],
            "requested_output_spacing_m": 10,
            "native_resolution_range_azimuth_m": {**IW_GRD_HR_NATIVE_RESOLUTION_RANGE_AZIMUTH_M, "beam_dependent": True},
            "native_resolution_source": "Copernicus Sentinel-1 IW GRD High Resolution product specification; beam-specific values vary.",
            "native_resolution_warning": "The 10 m output grid is pixel spacing, not effective ground resolution. IW GRD High Resolution is approximately 20.3–20.5 m range by 22.5–22.6 m azimuth, depending on beam.",
            "raster": result,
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
