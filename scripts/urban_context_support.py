#!/usr/bin/env python3
"""Summarize aligned urban-context masks around a target AOI without resampling.

All inputs are binary GeoTIFF masks on one exact, affine-georeferenced grid.
Optional thematic masks preserve NoData separately from observed negative pixels.
This module reports surface context only, never subsurface targets or depth.
"""
import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np
import rasterio
from affine import Affine

LAYER_NAMES = ("building", "road", "impervious", "vegetation", "water", "construction_change")
GEOTIFF_AFFINE_TAGS = {"ModelTiepointTag", "ModelPixelScaleTag", "ModelTransformationTag"}


def _read_mask(path, band=1):
    with rasterio.open(path) as src:
        if src.crs is None:
            raise ValueError(f"Mask has no CRS: {path}")
        if band < 1 or band > src.count:
            raise ValueError(f"Band {band} outside raster band count for {path}")
        transform = src.transform
        tiff_tags = src.tags(ns="TIFF")
        has_affine = not transform.almost_equals(Affine.identity()) or bool(GEOTIFF_AFFINE_TAGS.intersection(tiff_tags))
        if not has_affine:
            raise ValueError(f"Mask has no explicit affine georeferencing: {path}")
        arr = src.read(band, masked=True)
        valid = ~np.ma.getmaskarray(arr)
        values = np.asarray(arr.data)
        membership = (values != 0) & valid
        return membership, valid, {
            "path": str(path), "crs": str(src.crs), "transform": tuple(transform),
            "width": src.width, "height": src.height, "band": band,
            "dtype": str(src.dtypes[band - 1]), "valid_pixels": int(valid.sum()),
            "total_pixels": int(valid.size)
        }


def _assert_same_grid(reference, candidate, name):
    keys = ("crs", "transform", "width", "height")
    mismatches = [key for key in keys if reference[key] != candidate[key]]
    if mismatches:
        raise ValueError(f"{name} mask must exactly match target/context grid; mismatch: {', '.join(mismatches)}")


def _fraction(layer, layer_valid, region):
    valid_region = region & layer_valid
    observed = int(valid_region.sum())
    positive = int((valid_region & layer).sum())
    return {
        "region_pixels": int(region.sum()),
        "valid_pixels": observed,
        "positive_pixels": positive,
        "fraction": float(positive / observed) if observed else None,
        "coverage_fraction": float(observed / region.sum()) if region.any() else None
    }


def summarize(target, context, layers, grid_metadata, layer_validity=None):
    if target.shape != context.shape:
        raise ValueError("Target and context masks must have identical shapes.")
    if np.any(target & context):
        raise ValueError("Target and context masks must not overlap.")
    if not target.any():
        raise ValueError("Target mask contains no pixels.")
    if not context.any():
        raise ValueError("Context mask contains no pixels.")
    layer_validity = layer_validity or {name: np.ones_like(layer, dtype=bool) for name, layer in layers.items()}
    results = {}
    for name, layer in layers.items():
        if name not in LAYER_NAMES:
            raise ValueError(f"Unsupported urban context layer: {name}")
        if layer.shape != target.shape or layer_validity[name].shape != target.shape:
            raise ValueError(f"{name} layer shape/validity does not match target/context masks.")
        t = _fraction(layer, layer_validity[name], target)
        c = _fraction(layer, layer_validity[name], context)
        enough = t["fraction"] is not None and c["fraction"] is not None
        results[name] = {
            "target": t,
            "context": c,
            "target_minus_context_fraction": t["fraction"] - c["fraction"] if enough else None,
            "contrast_status": "computed_from_observed_pixels" if enough else "insufficient_valid_observations",
            "interpretation": "Descriptive surface-context contrast only; not evidence of a subsurface target."
        }
    return {
        "schema_version": "1.1",
        "module": "urban-context-support-metrics-v1",
        "status": "surface_context_summary",
        "grid": grid_metadata,
        "target_pixels": int(target.sum()),
        "context_pixels": int(context.sum()),
        "layers": results,
        "limitations": [
            "All masks must be exactly co-registered and affine-georeferenced; no reprojection or resampling is performed.",
            "NoData is excluded from thematic-layer denominators and reported as observation coverage.",
            "Target and context geometry masks must be fully observed; missing AOI geometry is rejected.",
            "Fractions describe supplied surface masks and depend on source accuracy and native spatial support.",
            "A building/road/impervious mask does not identify underground utilities or foundations.",
            "Construction-change masks do not establish excavation depth or subsurface causation.",
            "A small target with few native pixels is not made more observable by a surrounding context window.",
            "No cavity/metal probability, depth, geometry, or causal attribution is estimated."
        ],
        "required_provenance": "Record source product, acquisition date, native resolution, classification method, license and accuracy for every supplied mask."
    }


def run(target_path, context_path, layer_paths):
    target, target_valid, target_meta = _read_mask(target_path)
    context, context_valid, context_meta = _read_mask(context_path)
    if not target_valid.all() or not context_valid.all():
        raise ValueError("Target and context geometry masks must not contain NoData pixels.")
    _assert_same_grid(target_meta, context_meta, "Context")
    layers, validity, sources = {}, {}, {"target": target_meta, "context": context_meta}
    for name, path in layer_paths.items():
        if name not in LAYER_NAMES:
            raise ValueError(f"Unsupported urban context layer: {name}")
        layer, layer_valid, meta = _read_mask(path)
        _assert_same_grid(target_meta, meta, name)
        layers[name], validity[name], sources[name] = layer, layer_valid, meta
    grid = {
        "crs": target_meta["crs"],
        "width": target_meta["width"],
        "height": target_meta["height"],
        "transform": list(target_meta["transform"]),
        "pixel_spacing_crs_units": [abs(target_meta["transform"][0]), abs(target_meta["transform"][4])],
        "sources": sources
    }
    return summarize(target, context, layers, grid, validity)


def _same_file_or_path(source, destination):
    source_path, destination_path = Path(source), Path(destination)
    try:
        if source_path.exists() and destination_path.exists() and os.path.samefile(source_path, destination_path):
            return True
    except OSError:
        pass
    return source_path.resolve() == destination_path.resolve()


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
        input_paths = [args.target_mask, args.context_mask, *paths.values()]
        if any(_same_file_or_path(source, args.output) for source in input_paths):
            raise ValueError("Output path must not identify or alias any input mask.")
        result = run(args.target_mask, args.context_mask, paths)
        Path(args.output).write_text(json.dumps(result, indent=2, allow_nan=False) + "\\n", encoding="utf-8")
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "invalid_input", "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
