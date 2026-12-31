#!/usr/bin/env python3
"""Compute transparent optical surface indices for a WGS84 AOI.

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

INDEX_FORMULAS = {
    "NDVI": ("B08", "B04"),
    "NDWI": ("B03", "B08"),
    "NDBI": ("B11", "B08"),
    "BSI": ("B11", "B04", "B08", "B02"),
}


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


def safe_ratio(a, b):
    denominator = a + b
    valid = np.isfinite(a) & np.isfinite(b) & (np.abs(denominator) > 1e-12)
    output = np.full(a.shape, np.nan, dtype=np.float32)
    output[valid] = (a[valid] - b[valid]) / denominator[valid]
    return output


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


def analyze(path, bbox, band_map, min_pixels):
    west, south, east, north = bbox
    polygon = {
        "type": "Polygon",
        "coordinates": [[[west, south], [east, south], [east, north],
                         [west, north], [west, south]]],
    }
    with rasterio.open(path) as src:
        if src.crs is None:
            raise ValueError("Input raster has no CRS.")
        if max(band_map.values()) > src.count:
            raise ValueError("A requested band index exceeds the raster band count.")
        geom = transform_geom("EPSG:4326", src.crs, polygon)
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
        pixel_count = int(common.sum())
        pixel_area = abs(transform.a * transform.e - transform.b * transform.d)
        result = {
            "input": path,
            "source_crs": str(src.crs),
            "aoi_wgs84_bbox": list(bbox),
            "aoi_area_m2_approx": None,
            "raster_pixel_count_in_aoi": int(data.shape[1] * data.shape[2]),
            "valid_common_pixels": pixel_count,
            "pixel_area_in_source_units_squared": float(pixel_area),
            "minimum_pixels_required": min_pixels,
            "spatial_sampling_status": "adequate_for_summary" if pixel_count >= min_pixels else "insufficient_spatial_sampling",
            "indices": {},
            "scientific_limitations": [
                "Indices describe optical surface reflectance only.",
                "No underground object or depth is measured.",
                "No cloud/shadow mask is applied by this baseline.",
                "A small AOI with too few valid pixels is rejected for interpretation.",
            ],
        }
        if pixel_count < min_pixels:
            result["warning"] = "Too few valid pixels for a defensible within-site spatial summary."
            return result
        red, nir = bands["B04"], bands["B08"]
        green, swir, blue = bands["B03"], bands["B11"], bands["B02"]
        expressions = {
            "NDVI": safe_ratio(nir, red),
            "NDWI": safe_ratio(green, nir),
            "NDBI": safe_ratio(swir, nir),
            "BSI": safe_ratio((swir + red), (nir + blue)),
        }
        for name, values in expressions.items():
            values = np.where(common, values, np.nan)
            result["indices"][name] = summarize(values)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Multiband GeoTIFF with Sentinel-2 reflectance bands.")
    parser.add_argument("--bbox", required=True, help="west,south,east,north in WGS84.")
    parser.add_argument("--band-map", default="B02=2,B03=3,B04=4,B08=8,B11=11",
                        help="Comma-separated band=index mapping (1-based).")
    parser.add_argument("--min-pixels", type=int, default=9)
    parser.add_argument("--output", help="Optional JSON output path.")
    args = parser.parse_args()
    if args.min_pixels < 1:
        parser.error("--min-pixels must be at least 1.")
    try:
        result = analyze(args.input, parse_bbox(args.bbox), parse_band_map(args.band_map), args.min_pixels)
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
