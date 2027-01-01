#!/usr/bin/env python3
"""Summarize aligned urban-context masks around a target AOI without resampling.

Inputs are binary GeoTIFF masks on the exact same native grid:
  target mask: nonzero pixels belong to the target AOI
  context mask: nonzero pixels belong to the surrounding comparison area
  optional layers: building, road, impervious, vegetation, water, construction_change

The module reports surface-context proportions only. It does not infer buried
utilities, cavities, metals, depth, causation, or building interiors.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import rasterio

LAYER_NAMES = ("building", "road", "impervious", "vegetation", "water", "construction_change")


def _read_mask(path, band=1):
    with rasterio.open(path) as src:
        if src.crs is None:
            raise ValueError(f"Mask has no CRS: {path}")
        if band < 1 or band > src.count:
            raise ValueError(f"Band {band} outside raster band count for {path}")
        arr = src.read(band, masked=True)
        values = np.asarray(arr.filled(0))
        return values != 0, {
            "path": str(path), "crs": str(src.crs), "transform": tuple(src.transform),
            "width": src.width, "height": src.height, "band": band,
            "dtype": str(src.dtypes[band - 1])
        }


def _assert_same_grid(reference, candidate, name):
    keys = ("crs", "transform", "width", "height")
    mismatches = [key for key in keys if reference[key] != candidate[key]]
    if mismatches:
        raise ValueError(f"{name} mask must exactly match target/context grid; mismatch: {', '.join(mismatches)}")


def _fraction(layer, region):
    n = int(region.sum())
    valid = region & np.isfinite(layer)
    count = int((valid & layer).sum())
    return {
        "region_pixels": n,
        "valid_pixels": int(valid.sum()),
        "positive_pixels": count,
        "fraction": float(count / valid.sum()) if valid.any() else None
    }


def summarize(target, context, layers, grid_metadata):
    if target.shape != context.shape:
        raise ValueError("Target and context masks must have identical shapes.")
    if np.any(target & context):
        raise ValueError("Target and context masks must not overlap.")
    if not target.any():
        raise ValueError("Target mask contains no pixels.")
    if not context.any():
        raise ValueError("Context mask contains no pixels.")
    results = {}
    for name, layer in layers.items():
        if name not in LAYER_NAMES:
            raise ValueError(f"Unsupported urban context layer: {name}")
        if layer.shape != target.shape:
            raise ValueError(f"{name} layer shape does not match target/context masks.")
        t = _fraction(layer, target)
        c = _fraction(layer, context)
        results[name] = {
            "target": t,
            "context": c,
            "target_minus_context_fraction": (
                t["fraction"] - c["fraction"]
                if t["fraction"] is not None and c["fraction"] is not None else None
            ),
            "interpretation": "Descriptive surface-context contrast only; not evidence of a subsurface target."
        }
    return {
        "schema_version": "1.0",
        "module": "urban-context-support-metrics-v1",
        "status": "surface_context_summary",
        "grid": grid_metadata,
        "target_pixels": int(target.sum()),
        "context_pixels": int(context.sum()),
        "layers": results,
        "limitations": [
            "All masks must be exactly co-registered; no reprojection or resampling is performed.",
            "Fractions describe supplied surface masks and depend on their source accuracy and native spatial support.",
            "A building/road/impervious mask does not identify underground utilities or foundations.",
            "Construction-change masks do not establish excavation depth or subsurface causation.",
            "A small target with few native pixels is not made more observable by a surrounding context window.",
            "No cavity/metal probability, depth, geometry, or causal attribution is estimated."
        ],
        "required_provenance": "Record source product, acquisition date, native resolution, classification method, license and accuracy for every supplied mask."
    }


def run(target_path, context_path, layer_paths):
    target, target_meta = _read_mask(target_path)
    context, context_meta = _read_mask(context_path)
    _assert_same_grid(target_meta, context_meta, "Context")
    layers, sources = {}, {"target": target_meta, "context": context_meta}
    for name, path in layer_paths.items():
        layer, meta = _read_mask(path)
        _assert_same_grid(target_meta, meta, name)
        layers[name] = layer
        sources[name] = meta
    grid = {
        "crs": target_meta["crs"],
        "width": target_meta["width"],
        "height": target_meta["height"],
        "transform": list(target_meta["transform"]),
        "coordinate_units": "metres" if "metre" in target_meta["crs"].lower() or "meter" in target_meta["crs"].lower() else "crs_units_unspecified",
        "pixel_spacing_crs_units": [abs(target_meta["transform"][0]), abs(target_meta["transform"][4])],
        "sources": sources
    }
    return summarize(target, context, layers, grid)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--target-mask", required=True)
    p.add_argument("--context-mask", required=True)
    p.add_argument("--building-mask")
    p.add_argument("--road-mask")
    p.add_argument("--impervious-mask")
    p.add_argument("--vegetation-mask")
    p.add_argument("--water-mask")
    p.add_argument("--construction-change-mask")
    p.add_argument("--output", default="urban-context-support.json")
    args = p.parse_args()
    try:
        paths = {name: getattr(args, f"{name}_mask") for name in LAYER_NAMES}
        paths = {name: path for name, path in paths.items() if path}
        result = run(args.target_mask, args.context_mask, paths)
        Path(args.output).write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "invalid_input", "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
