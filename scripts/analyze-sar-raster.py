#!/usr/bin/env python3
"""Summarize Sentinel-1 VV/VH backscatter in a context window and target AOI."""
import argparse
import json
import math
import sys

import numpy as np
import rasterio
from rasterio.mask import mask
from rasterio.warp import transform_geom

MIN_SUMMARY_PIXELS = 9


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


def parse_bbox(value):
    values = [float(x) for x in value.split(",")]
    if len(values) != 4:
        raise ValueError("bbox must be west,south,east,north.")
    west, south, east, north = values
    if not all(map(math.isfinite, values)) or west >= east or south >= north:
        raise ValueError("Invalid bbox coordinates.")
    return values


def read_pair(src, bbox):
    west, south, east, north = bbox
    geom = {"type": "Polygon", "coordinates": [[[west,south],[east,south],[east,north],[west,north],[west,south]]]}
    geom = transform_geom("EPSG:4326", src.crs, geom)
    data, transform = mask(src, [geom], crop=True, filled=False)
    if data.shape[0] < 2:
        raise ValueError("Sentinel-1 raster must contain VV and VH bands.")
    vv = data[0].astype(np.float32).filled(np.nan)
    vh = data[1].astype(np.float32).filled(np.nan)
    if src.nodata is not None:
        vv[data[0].data == src.nodata] = np.nan
        vh[data[1].data == src.nodata] = np.nan
    valid = np.isfinite(vv) & np.isfinite(vh) & (vv > 0) & (vh > 0)
    return vv, vh, valid, transform, data.shape[1] * data.shape[2]


def stats(values):
    values = values[np.isfinite(values)]
    if not values.size:
        return {"valid_pixels": 0, "median": None, "mean": None}
    return {"valid_pixels": int(values.size), "median": float(np.median(values)), "mean": float(np.mean(values))}


def compare(target, context):
    target = target[np.isfinite(target)]
    context = context[np.isfinite(context)]
    if not target.size or not context.size:
        return {"target_median": None, "context_median": None, "robust_z": None}
    med = float(np.median(context))
    mad = float(np.median(np.abs(context - med)))
    return {
        "target_median": float(np.median(target)),
        "context_median": med,
        "robust_z": None if mad <= 1e-12 else float((np.median(target) - med) / (1.4826 * mad)),
        "context_mad": mad,
    }


def analyze(path, context_bbox, target_bbox, min_pixels=9):
    with rasterio.open(path) as src:
        if src.crs is None:
            raise ValueError("Input raster has no CRS.")
        cvv, cvh, cvalid, _, total = read_pair(src, context_bbox)
        tvv, tvh, tvalid, _, ttotal = read_pair(src, target_bbox)
        context = {
            "VV_linear": cvv[cvalid], "VH_linear": cvh[cvalid],
            "VV_dB": 10 * np.log10(cvv[cvalid]), "VH_dB": 10 * np.log10(cvh[cvalid]),
            "VH_VV_ratio": cvh[cvalid] / cvv[cvalid],
        }
        target = {
            "VV_linear": tvv[tvalid], "VH_linear": tvh[tvalid],
            "VV_dB": 10 * np.log10(tvv[tvalid]), "VH_dB": 10 * np.log10(tvh[tvalid]),
            "VH_VV_ratio": tvh[tvalid] / tvv[tvalid],
        }
        n_context, n_target = int(cvalid.sum()), int(tvalid.sum())
        target_status = classify_target_sampling(n_target)
        return {
            "sensor": "Sentinel-1 IW GRD",
            "backscatter": "Gamma0 ellipsoid, linear power",
            "context_bbox_wgs84": context_bbox,
            "target_bbox_wgs84": target_bbox,
            "context_pixels_total": int(total),
            "target_pixels_total": int(ttotal),
            "valid_context_pixels": n_context,
            "valid_target_pixels": n_target,
            "context_sampling_status": "adequate_for_summary" if n_context >= min_pixels else "insufficient_spatial_sampling",
            "target_sampling_status": target_status,
            "context_stats": {key: stats(value) for key, value in context.items()} if n_context >= min_pixels else {},
            "target_stats": {key: stats(value) for key, value in target.items()} if n_target >= min_pixels else {},
            "target_vs_context": {key: compare(target[key], context[key]) for key in context} if n_context >= min_pixels and n_target >= min_pixels else {},
            "target_interpretation": (
                "At least nine valid raster samples permit an internal surface summary only; effective native resolution and geolocation must still be checked."
                if n_target >= MIN_SUMMARY_PIXELS else
                (f"Only {n_target} valid target sample(s) are retained as limited context evidence; no reliable within-target statistic or detection claim is made."
                 if n_target else "No valid raster sample intersects the target.")
            ),
            "interpretation": "Exploratory surface backscatter differences only; not a cavity detection or depth measurement.",
            "native_resolution_warning": "A 10 m output grid is resampling, not native Sentinel-1 resolution. A 100 m² target may be sub-pixel.",
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--context-bbox", required=True)
    parser.add_argument("--target-bbox", required=True)
    parser.add_argument("--min-pixels", type=int, default=9)
    parser.add_argument("--output")
    args = parser.parse_args()
    try:
        if args.min_pixels < 1:
            raise ValueError("min-pixels must be positive.")
        result = analyze(args.input, parse_bbox(args.context_bbox), parse_bbox(args.target_bbox), args.min_pixels)
        rendered = json.dumps(result, ensure_ascii=False, indent=2)
        if args.output:
            with open(args.output, "w", encoding="utf-8") as handle:
                handle.write(rendered + "\n")
        print(rendered)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
