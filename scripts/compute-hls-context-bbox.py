#!/usr/bin/env python3
"""Compute a conservative WGS84 bbox for the 224x224x30m Prithvi context patch."""
import argparse
import json
import math
import sys

WGS84_A = 6378137.0
WGS84_F = 1 / 298.257223563
WGS84_E2 = WGS84_F * (2 - WGS84_F)
PATCH_PIXELS = 224
PIXEL_SIZE_M = 30.0
PATCH_SIDE_M = PATCH_PIXELS * PIXEL_SIZE_M


def context_bbox(latitude, longitude, side_m=PATCH_SIDE_M):
    latitude, longitude, side_m = float(latitude), float(longitude), float(side_m)
    if not math.isfinite(latitude) or not -90 <= latitude <= 90:
        raise ValueError("Invalid WGS84 latitude.")
    if not math.isfinite(longitude) or not -180 <= longitude <= 180:
        raise ValueError("Invalid WGS84 longitude.")
    if not math.isfinite(side_m) or side_m <= 0:
        raise ValueError("side_m must be positive and finite.")
    phi = math.radians(latitude)
    sin_phi = math.sin(phi)
    denom = 1 - WGS84_E2 * sin_phi * sin_phi
    meridional = WGS84_A * (1 - WGS84_E2) / (denom ** 1.5)
    prime_vertical = WGS84_A / math.sqrt(denom)
    half = side_m / 2
    lat_delta = math.degrees(half / meridional)
    cos_phi = math.cos(phi)
    if abs(cos_phi) < 1e-8:
        raise ValueError("A longitude bbox is undefined at the poles.")
    lon_delta = math.degrees(half / (prime_vertical * cos_phi))
    west, east = longitude - lon_delta, longitude + lon_delta
    south, north = latitude - lat_delta, latitude + lat_delta
    if west < -180 or east > 180 or south < -90 or north > 90:
        raise ValueError("The context bbox crosses a WGS84 coordinate boundary.")
    return [west, south, east, north]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--center-lat", type=float, required=True)
    parser.add_argument("--center-lon", type=float, required=True)
    parser.add_argument("--side-m", type=float, default=PATCH_SIDE_M)
    parser.add_argument("--output", default="hls-context-bbox.json")
    args = parser.parse_args()
    try:
        bbox = context_bbox(args.center_lat, args.center_lon, args.side_m)
        result = {
            "status": "context_bbox_ready",
            "center_wgs84": {"latitude": args.center_lat, "longitude": args.center_lon},
            "side_m": args.side_m,
            "patch_pixels": [PATCH_PIXELS, PATCH_PIXELS],
            "pixel_size_m": PIXEL_SIZE_M,
            "bbox_wgs84": bbox,
            "note": "WGS84 search envelope for the context patch; HLS pixel-grid coverage is checked again by the stack preparer."
        }
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "not_run", "error_type": type(exc).__name__,
                          "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
