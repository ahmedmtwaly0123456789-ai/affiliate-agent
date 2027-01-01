#!/usr/bin/env python3
"""Descriptive multi-date urban surface change with strict provenance gates.

Inputs must be calibrated surface-reflectance rasters on exactly the same grid.
Metadata is required for both acquisitions. This does not identify construction
causes or subsurface targets.
"""
import argparse
import datetime as dt
import json
import math
import sys
from pathlib import Path

import numpy as np
import rasterio
from urban_context_builder import classify


REQUIRED_BANDS = {"B02", "B03", "B04", "B08", "B11"}


def validate_acquisition_metadata(value, label):
    if not isinstance(value, dict):
        raise ValueError(label + "_metadata_must_be_object")
    required = ("source_id", "product_id", "acquisition_date",
                "processing_baseline", "reflectance_provenance")
    for key in required:
        if not isinstance(value.get(key), str) or not value[key].strip():
            raise ValueError(label + "_metadata_missing_" + key)
    try:
        date = dt.date.fromisoformat(value["acquisition_date"].strip())
    except ValueError as exc:
        raise ValueError(label + "_acquisition_date_must_be_YYYY_MM_DD") from exc
    return {
        "source_id": value["source_id"].strip(),
        "product_id": value["product_id"].strip(),
        "acquisition_date": date.isoformat(),
        "processing_baseline": value["processing_baseline"].strip(),
        "reflectance_provenance": value["reflectance_provenance"].strip(),
    }


def derive(src, mapping):
    bands = {
        key: src.read(index, masked=True).astype("float32").filled(np.nan)
        for key, index in mapping.items() if key in REQUIRED_BANDS
    }
    if set(bands) != REQUIRED_BANDS:
        raise ValueError("Required bands B02,B03,B04,B08,B11.")
    valid = np.ones((src.height, src.width), dtype=bool)
    for array in bands.values():
        valid &= np.isfinite(array)
    if "SCL" in mapping:
        valid &= np.isin(src.read(mapping["SCL"], masked=True).filled(0), [2, 4, 5, 6])
    classes, indices, masks = classify(bands, valid)
    return classes, indices, valid


def analyze(before, after, mapping, before_metadata, after_metadata,
            threshold=0.15, max_day_of_year_difference=45):
    before_info = validate_acquisition_metadata(before_metadata, "before")
    after_info = validate_acquisition_metadata(after_metadata, "after")
    if before_info["product_id"] == after_info["product_id"]:
        raise ValueError("before_and_after_product_ids_must_differ")
    before_date = dt.date.fromisoformat(before_info["acquisition_date"])
    after_date = dt.date.fromisoformat(after_info["acquisition_date"])
    if before_date >= after_date:
        raise ValueError("before_acquisition_must_precede_after_acquisition")
    try:
        threshold = float(threshold)
        max_day_of_year_difference = int(max_day_of_year_difference)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("change_threshold_and_season_window_must_be_valid_numbers") from exc
    if not math.isfinite(threshold) or threshold <= 0:
        raise ValueError("change_threshold_must_be_finite_and_positive")
    if not 0 <= max_day_of_year_difference <= 183:
        raise ValueError("max_day_of_year_difference_must_be_between_0_and_183")

    doy_a, doy_b = before_date.timetuple().tm_yday, after_date.timetuple().tm_yday
    season_delta = min(abs(doy_b - doy_a), 366 - abs(doy_b - doy_a))
    season_comparable = season_delta <= max_day_of_year_difference

    with rasterio.open(before) as a, rasterio.open(after) as b:
        if a.crs != b.crs or a.transform != b.transform or a.width != b.width or a.height != b.height:
            raise ValueError("Images must be exactly co-registered with identical CRS, transform and dimensions.")
        ca, ia, va = derive(a, mapping)
        cb, ib, vb = derive(b, mapping)
        common = va & vb
        changed = common & (ca != cb)
        index_change = {}
        for key in ("NDVI", "NDWI", "NDBI", "BSI"):
            delta = ib[key] - ia[key]
            valid = common & np.isfinite(delta)
            index_change[key] = {
                "valid_pixels": int(valid.sum()),
                "median_delta": float(np.median(delta[valid])) if valid.any() else None,
                "changed_pixels_abs_delta_gt_screening_threshold": int(
                    (valid & (np.abs(delta) > threshold)).sum()
                ),
            }
        transitions = {}
        for old_class, new_class in zip(ca[changed].tolist(), cb[changed].tolist()):
            key = f"{int(old_class)}->{int(new_class)}"
            transitions[key] = transitions.get(key, 0) + 1
        count = int(common.sum())
        return {
            "schema_version": "1.1",
            "module": "historical-urban-change-v1",
            "before": {"raster": str(before), **before_info},
            "after": {"raster": str(after), **after_info},
            "temporal_comparability": {
                "day_of_year_difference_circular": season_delta,
                "maximum_day_of_year_difference": max_day_of_year_difference,
                "seasonally_comparable_under_configured_screen": season_comparable,
                "window_is_heuristic_not_a_validated_universal_season_boundary": True,
            },
            "radiometric_comparability": {
                "both_inputs_asserted_surface_reflectance": True,
                "calibration_provenance_required_for_both": True,
                "processing_baselines": [before_info["processing_baseline"], after_info["processing_baseline"]],
                "cross_baseline_equivalence_independently_verified": False,
                "warning": "Different processing baselines require review of calibration equivalence; provenance strings are assertions, not independent verification.",
            },
            "common_valid_pixels": count,
            "class_changed_pixels": int(changed.sum()),
            "class_change_fraction": float(changed.sum() / count) if count else None,
            "class_transitions": transitions,
            "index_change": index_change,
            "index_delta_screening_threshold": threshold,
            "change_results_usable_for_screening": bool(season_comparable and count > 0),
            "interpretation": (
                "Observed optical surface-class/index change only; seasonally comparable under a heuristic date window."
                if season_comparable else
                "Observed optical surface differences only; seasonal mismatch makes change attribution unreliable and results must not be used as a change-screening signal."
            ),
            "limitations": [
                "No change is not evidence of no buried target.",
                "Class transitions are rule-based and may reflect season, moisture or mixed pixels.",
                "Season-window screening is heuristic and requires local validation.",
                "Different processing baselines require independent radiometric harmonization review.",
                "Construction, demolition, moisture, phenology, illumination and residual registration errors are competing explanations.",
                "This module requires exact grid alignment; it does not silently resample.",
                "Historical imagery is surface context, not subsurface imaging.",
                "No cavity identity, metal identity or depth is inferred.",
            ],
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", required=True)
    parser.add_argument("--after", required=True)
    parser.add_argument("--before-metadata", required=True, help="JSON acquisition/provenance manifest.")
    parser.add_argument("--after-metadata", required=True, help="JSON acquisition/provenance manifest.")
    parser.add_argument("--band-map", default="B02=1,B03=2,B04=3,B08=4,B11=5")
    parser.add_argument("--threshold", type=float, default=0.15)
    parser.add_argument("--max-day-of-year-difference", type=int, default=45)
    parser.add_argument("--output", default="historical-urban-change.json")
    args = parser.parse_args()
    try:
        mapping = {key: int(value) for key, value in
                   (part.split("=", 1) for part in args.band_map.split(","))}
        before_metadata = json.loads(Path(args.before_metadata).read_text(encoding="utf-8"))
        after_metadata = json.loads(Path(args.after_metadata).read_text(encoding="utf-8"))
        result = analyze(args.before, args.after, mapping, before_metadata, after_metadata,
                         args.threshold, args.max_day_of_year_difference)
        rendered = json.dumps(result, indent=2, allow_nan=False)
        Path(args.output).write_text(rendered + "\\n", encoding="utf-8")
        print(rendered)
        return 0
    except Exception as exc:
        print(json.dumps({"status": "invalid_input", "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
