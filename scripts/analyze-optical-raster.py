#!/usr/bin/env python3
"""Compute surface indices and compare a small target AOI with its surrounding context.

This is a surface-indicator baseline, not a cavity detector or depth estimator.
"""
import argparse
import json
import math
import sys

import numpy as np
import rasterio
from rasterio.mask import mask
from rasterio.warp import transform_geom


def classify_target_sampling(valid_pixels):
    count = int(valid_pixels)
    if count < 0:
        raise ValueError("valid target pixel count cannot be negative.")
    if count == 0:
        return "not_observable"
    if count == 1:
        return "single_native_pixel_context_only"
    if count < 9:
        return "sparse_native_sampling_context_only"
    return "adequate_for_internal_summary_only"


def parse_bbox(value):
    values = [float(part) for part in value.split(",")]
    if len(values) != 4:
        raise ValueError("bbox must be west,south,east,north in WGS84.")
    west, south, east, north = values
    if not all(map(math.isfinite, values)) or west >= east or south >= north:
        raise ValueError("bbox coordinates are invalid.")
    if west < -180 or east > 180 or south < -90 or north > 90:
        raise ValueError("bbox must use valid WGS84 coordinates.")
    return west, south, east, north


def parse_band_map(value):
    result = {}
    for pair in value.split(","):
        name, index = pair.split("=", 1)
        result[name.strip().upper()] = int(index)
    required = {"B02", "B03", "B04", "B08", "B11"}
    missing = required - result.keys()
    if missing:
        raise ValueError("Missing required band mappings: " + ", ".join(sorted(missing)))
    if any(index < 1 for index in result.values()):
        raise ValueError("Band indexes are 1-based positive integers.")
    return result


def polygon_for_bbox(bbox):
    west, south, east, north = bbox
    return {
        "type": "Polygon",
        "coordinates": [[[west, south], [east, south], [east, north],
                         [west, north], [west, south]]],
    }


def read_bands(src, bbox, band_map):
    geom = transform_geom("EPSG:4326", src.crs, polygon_for_bbox(bbox))
    data, transform = mask(src, [geom], crop=True, filled=False)
    bands = {}
    for name, index in band_map.items():
        layer = data[index - 1].astype(np.float32).filled(np.nan)
        if src.nodata is not None:
            layer[data[index - 1].data == src.nodata] = np.nan
        bands[name] = layer
    common = np.ones(data.shape[1:], dtype=bool)
    for name in ("B02", "B03", "B04", "B08", "B11"):
        common &= np.isfinite(bands[name])
    common, mask_stats = apply_scl_mask(common, bands.get("SCL"))
    return bands, common, transform, data.shape[1] * data.shape[2], mask_stats


def apply_scl_mask(common, scl):
    before = int(common.sum())
    if scl is None:
        return common, {"applied": False, "valid_pixels_before_mask": before,
                        "valid_pixels_after_mask": before, "rejected_pixels": 0}
    keep = np.isin(scl, [2, 4, 5, 6])
    rejected = common & ~keep
    masked = common & keep
    return masked, {
        "applied": True,
        "source": "Sentinel-2 Scene Classification Layer",
        "excluded_classes": [0, 1, 3, 7, 8, 9, 10, 11],
        "retained_classes": [2, 4, 5, 6],
        "valid_pixels_before_mask": before,
        "valid_pixels_after_mask": int(masked.sum()),
        "rejected_pixels": int(rejected.sum()),
        "mask_fraction": float(rejected.sum() / max(1, before))
    }


def safe_ratio(a, b):
    denominator = a + b
    valid = np.isfinite(a) & np.isfinite(b) & (np.abs(denominator) > 1e-12)
    output = np.full(a.shape, np.nan, dtype=np.float32)
    output[valid] = (a[valid] - b[valid]) / denominator[valid]
    return output


def make_indices(bands, common):
    red, nir = bands["B04"], bands["B08"]
    green, swir, blue = bands["B03"], bands["B11"], bands["B02"]
    arrays = {
        "NDVI": safe_ratio(nir, red),
        "NDWI": safe_ratio(green, nir),
        "NDBI": safe_ratio(swir, nir),
        "BSI": safe_ratio((swir + red), (nir + blue)),
    }
    return {name: np.where(common, values, np.nan) for name, values in arrays.items()}


def summarize(values):
    valid = values[np.isfinite(values)]
    if valid.size == 0:
        return {"valid_pixels": 0, "mean": None, "median": None, "p10": None, "p90": None}
    return {
        "valid_pixels": int(valid.size),
        "mean": float(np.mean(valid)),
        "median": float(np.median(valid)),
        "p10": float(np.percentile(valid, 10)),
        "p90": float(np.percentile(valid, 90)),
    }


def compare_target_to_context(target_values, context_values):
    target = target_values[np.isfinite(target_values)]
    context = context_values[np.isfinite(context_values)]
    if target.size == 0 or context.size == 0:
        return {"target_median": None, "context_median": None, "robust_z": None}
    target_median = float(np.median(target))
    context_median = float(np.median(context))
    mad = float(np.median(np.abs(context - context_median)))
    robust_z = None if mad <= 1e-9 else float((target_median - context_median) / (1.4826 * mad))
    return {
        "target_median": target_median,
        "context_median": context_median,
        "robust_z": robust_z,
        "context_mad": mad,
    }


def analyze(path, bbox, band_map, min_pixels, target_bbox=None):
    with rasterio.open(path) as src:
        band_map = dict(band_map)
        if "SCL" not in band_map and src.count >= 6:
            band_map["SCL"] = 6
        if src.crs is None:
            raise ValueError("Input raster has no CRS.")
        if max(band_map.values()) > src.count:
            raise ValueError("A requested band index exceeds the raster band count.")
        context_bands, context_common, transform, raster_pixels, context_mask_stats = read_bands(src, bbox, band_map)
        context_count = int(context_common.sum())
        context_indices = make_indices(context_bands, context_common)
        result = {
            "input": path,
            "source_crs": str(src.crs),
            "context_bbox_wgs84": list(bbox),
            "raster_pixel_count_in_context": int(raster_pixels),
            "valid_context_pixels": context_count,
            "cloud_shadow_mask": context_mask_stats,
            "pixel_area_in_source_units_squared": float(abs(transform.a * transform.e - transform.b * transform.d)),
            "minimum_context_pixels_required": min_pixels,
            "context_sampling_status": "adequate_for_summary" if context_count >= min_pixels else "insufficient_spatial_sampling",
            "context_indices": {name: summarize(values) for name, values in context_indices.items()} if context_count >= min_pixels and target_count >= min_pixels else {},
            "scientific_limitations": [
                "Indices describe optical surface reflectance only.",
                "No underground object or depth is measured.",
                "SCL cloud/shadow masking is applied when the input includes the SCL band; legacy five-band rasters are explicitly unmasked.",
                "Context comparisons are exploratory surface anomalies, not cavity detections.",
                "A 10 m target in a 10 m raster may contain only one pixel and cannot reveal internal shape.",
            ],
        }
        if target_bbox is not None:
            target_bands, target_common, _, target_raster_pixels, target_mask_stats = read_bands(src, target_bbox, band_map)
            target_count = int(target_common.sum())
            target_indices = make_indices(target_bands, target_common)
            result["target_bbox_wgs84"] = list(target_bbox)
            result["target_raster_pixel_count"] = int(target_raster_pixels)
            result["valid_target_pixels"] = target_count
            result["target_sampling_status"] = classify_target_sampling(target_count)
            result["target_indices"] = {name: summarize(values) for name, values in target_indices.items()} if target_count else {}
            result["target_vs_context"] = {
                name: compare_target_to_context(target_indices[name], context_indices[name])
                for name in context_indices
            } if context_count >= min_pixels and target_count >= min_pixels else {}
            result["interpretation_status"] = (
                "exploratory_surface_comparison_only"
                if target_count >= min_pixels and context_count >= min_pixels
                else ("limited_context_only" if target_count > 0 else "insufficient_data")
            )
            result["target_interpretation"] = (
                "At least nine valid raster samples permit an internal surface summary only; this does not establish underground observability."
                if target_count >= 9 else
                (f"Only {target_count} valid native raster sample(s) are retained as limited context evidence; insufficient for a multi-pixel target summary or a detection claim."
                 if target_count else "No valid raster sample intersects the target.")
            )
            if target_count < min_pixels:
                result["warning"] = "The target has fewer than the configured samples for an internal multi-pixel summary. A single pixel cannot resolve internal target structure."
        else:
            result["indices"] = result["context_indices"]
            result["spatial_sampling_status"] = result["context_sampling_status"]
            if context_count < min_pixels:
                result["warning"] = "Too few valid pixels for a defensible spatial summary."
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Multiband GeoTIFF.")
    parser.add_argument("--bbox", required=True, help="Context bbox west,south,east,north in WGS84.")
    parser.add_argument("--target-bbox", help="Optional target bbox west,south,east,north in WGS84.")
    parser.add_argument("--band-map", default="B02=1,B03=2,B04=3,B08=4,B11=5",
                        help="Comma-separated band=index mapping (1-based).")
    parser.add_argument("--min-pixels", type=int, default=9)
    parser.add_argument("--output", help="Optional JSON output path.")
    args = parser.parse_args()
    if args.min_pixels < 1:
        parser.error("--min-pixels must be at least 1.")
    try:
        result = analyze(
            args.input, parse_bbox(args.bbox), parse_band_map(args.band_map), args.min_pixels,
            parse_bbox(args.target_bbox) if args.target_bbox else None,
        )
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 2
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            handle.write(rendered + "\n")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
