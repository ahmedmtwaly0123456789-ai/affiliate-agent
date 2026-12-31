#!/usr/bin/env python3
"""Summarize Copernicus DEM terrain context without claiming subsurface detection."""
import argparse
import json
import math
import sys

import numpy as np
import rasterio
from rasterio.mask import mask
from rasterio.warp import transform_geom

MIN_SUMMARY_PIXELS = 9


def parse_bbox(value):
    values = [float(x) for x in value.split(",")]
    if len(values) != 4:
        raise ValueError("bbox must be west,south,east,north.")
    w, s, e, n = values
    if not all(math.isfinite(x) for x in values) or w >= e or s >= n:
        raise ValueError("Invalid bbox coordinates.")
    return values


def polygon(b):
    w, s, e, n = b
    return {"type": "Polygon", "coordinates": [[[w,s],[e,s],[e,n],[w,n],[w,s]]]}


def classify_target_sampling(valid_pixels):
    count = int(valid_pixels)
    if count < 0:
        raise ValueError("valid target pixel count cannot be negative.")
    if count == 0:
        return "not_observable"
    if count == 1:
        return "single_native_pixel_context_only"
    if count < MIN_SUMMARY_PIXELS:
        return "sparse_native_sampling_context_only"
    return "adequate_for_internal_summary_only"


def summarize(a):
    v = a[np.isfinite(a)]
    if not v.size:
        return {"valid_pixels": 0}
    return {"valid_pixels": int(v.size), "min_m": float(v.min()),
            "median_m": float(np.median(v)), "max_m": float(v.max()),
            "std_m": float(v.std())}


def read_elevation(src, bbox):
    geom = transform_geom("EPSG:4326", src.crs, polygon(bbox))
    data, transform = mask(src, [geom], crop=True, filled=False)
    elev = data[0].astype("float32").filled(np.nan)
    if data.shape[0] > 1:
        elev[data[1].filled(0) <= 0] = np.nan
    if src.nodata is not None:
        elev[data[0].data == src.nodata] = np.nan
    return elev, transform


def terrain_summary(elev, src, bbox, transform):
    valid = np.isfinite(elev)
    count = int(valid.sum())
    if count < MIN_SUMMARY_PIXELS:
        return {"status": "insufficient_spatial_sampling", "valid_pixels": count,
                "elevation": summarize(elev)}
    if src.crs.is_geographic:
        lat = (bbox[1] + bbox[3]) / 2
        dx = abs(transform.a) * 111320 * math.cos(math.radians(lat))
        dy = abs(transform.e) * 111320
    else:
        dx, dy = abs(transform.a), abs(transform.e)
    filled = np.where(valid, elev, np.nanmedian(elev))
    gy, gx = np.gradient(filled, dy, dx)
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    rough = np.abs(np.gradient(gx, axis=1)) + np.abs(np.gradient(gy, axis=0))
    return {"status": "regional_terrain_context", "elevation": summarize(elev),
            "slope_degrees": summarize(np.where(valid, slope, np.nan)),
            "roughness_gradient": summarize(np.where(valid, rough, np.nan)),
            "pixel_spacing_approx_m": {"x": dx, "y": dy}}


def analyze(path, context_bbox, target_bbox):
    with rasterio.open(path) as src:
        if src.crs is None:
            raise ValueError("DEM raster has no CRS.")
        context, context_transform = read_elevation(src, context_bbox)
        target, target_transform = read_elevation(src, target_bbox)
        target_count = int(np.isfinite(target).sum())
        target_status = classify_target_sampling(target_count)
        return {
            "source": "Copernicus DEM GLO-90",
            "context_bbox_wgs84": context_bbox,
            "target_bbox_wgs84": target_bbox,
            "context_terrain": terrain_summary(context, src, context_bbox, context_transform),
            "target_valid_pixels": target_count,
            "target_sampling_status": target_status,
            "target_elevation_summary": (summarize(target) if target_count >= MIN_SUMMARY_PIXELS else {"valid_pixels": target_count, "status": "limited_context_only"}),
            "target_interpretation": (
                "At least nine valid DEM samples permit an internal surface-elevation summary only; no subsurface feature or depth is inferred."
                if target_count >= MIN_SUMMARY_PIXELS else
                (f"Only {target_count} valid DEM sample(s) intersect the target; retained as limited surface context, not a target terrain statistic."
                 if target_count else "No valid DEM sample intersects the target.")
            ),
            "interpretation": "Regional surface topography only; not a cavity detector or depth estimator.",
            "resolution_warning": "DEM pixel spacing and effective terrain resolution must be distinguished; resampling does not improve native detail."
        }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", required=True)
    p.add_argument("--context-bbox", required=True)
    p.add_argument("--target-bbox", required=True)
    p.add_argument("--output", default="dem-terrain.json")
    a = p.parse_args()
    try:
        result = analyze(a.input, parse_bbox(a.context_bbox), parse_bbox(a.target_bbox))
        with open(a.output, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
        print(json.dumps(result, indent=2))
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
