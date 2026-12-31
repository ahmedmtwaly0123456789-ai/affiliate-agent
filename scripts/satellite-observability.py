#!/usr/bin/env python3
"""Estimate whether a satellite product can spatially represent a target footprint.

This is a sampling/geometry screen only. It does not model radar penetration,
signal-to-noise, cavity detectability, or depth. Supply effective native
resolution from the actual product metadata, not output pixel spacing.
"""
import argparse
import json
import math
import sys

SENSOR_NOTES = {
    "NISAR_L": "L-band SAR; mission resolution is mode-dependent (roughly 3–10 m). Use the actual product's effective resolution.",
    "BIOMASS_P": "P-band SAR; use the actual product's ground pixel spacing and effective resolution. Standard products are not designed to resolve 100 m² targets.",
    "ALOS_PALSAR_L": "L-band SAR; product resolution varies substantially by acquisition mode and product.",
    "SENTINEL1_C": "C-band SAR; distinguish effective resolution from pixel spacing, especially for IW GRD.",
    "SENTINEL2_OPTICAL": "Optical MSI; band resolution varies (10/20/60 m). Use the selected band's native resolution.",
    "LANDSAT_OPTICAL": "Optical products are generally 30 m multispectral; thermal spatial support is coarser.",
    "LANDSAT_THERMAL": "Thermal spatial support is coarser than the resampled output grid; use native thermal support."
}

def evaluate(target_area_m2, resolution_x_m, resolution_y_m, pixel_spacing_x_m=None,
             pixel_spacing_y_m=None, min_cells_per_axis=3):
    values = [target_area_m2, resolution_x_m, resolution_y_m, min_cells_per_axis]
    if not all(math.isfinite(float(v)) for v in values):
        raise ValueError("All required numeric inputs must be finite.")
    if target_area_m2 <= 0 or resolution_x_m <= 0 or resolution_y_m <= 0:
        raise ValueError("Target area and effective resolutions must be positive.")
    if min_cells_per_axis < 1:
        raise ValueError("Minimum cells per axis must be at least 1.")
    if (pixel_spacing_x_m is None) != (pixel_spacing_y_m is None):
        raise ValueError("Provide both pixel spacing dimensions or neither.")
    if pixel_spacing_x_m is not None:
        if not all(math.isfinite(float(v)) and v > 0 for v in (pixel_spacing_x_m, pixel_spacing_y_m)):
            raise ValueError("Pixel spacing values must be finite and positive.")

    side_m = math.sqrt(target_area_m2)
    cells_x = side_m / resolution_x_m
    cells_y = side_m / resolution_y_m
    resolution_cell_area = resolution_x_m * resolution_y_m
    target_to_resolution_cell_ratio = target_area_m2 / resolution_cell_area
    passes_axis_screen = cells_x >= min_cells_per_axis and cells_y >= min_cells_per_axis

    result = {
        "target_area_m2": target_area_m2,
        "equivalent_square_side_m": side_m,
        "effective_resolution_m": {"x": resolution_x_m, "y": resolution_y_m},
        "approx_independent_resolution_cells": target_to_resolution_cell_ratio,
        "target_width_in_resolution_cells": {"x": cells_x, "y": cells_y},
        "minimum_cells_per_axis": min_cells_per_axis,
        "spatial_sampling_screen": "passes_basic_sampling_screen" if passes_axis_screen else "below_basic_sampling_screen",
        "interpretation": (
            "The target spans at least the configured number of effective resolution lengths in both axes. "
            "This is only a geometric screening condition, not evidence of detectability."
            if passes_axis_screen else
            "The target is represented by too few effective resolution lengths in at least one axis for reliable shape separation. "
            "A signal might still affect surrounding pixels, but this calculator cannot establish that."
        ),
        "limitations": [
            "No radar propagation, penetration, scattering, signal-to-noise, speckle, point-spread, or geolocation model is applied.",
            "Effective resolution must come from the actual acquisition/product metadata; pixel spacing is not a substitute.",
            "This result says nothing about subsurface depth or whether a cavity creates a surface expression."
        ]
    }
    if pixel_spacing_x_m is not None:
        result["pixel_spacing_m"] = {"x": pixel_spacing_x_m, "y": pixel_spacing_y_m}
        result["grid_sample_count"] = {
            "x": side_m / pixel_spacing_x_m,
            "y": side_m / pixel_spacing_y_m,
            "warning": "Grid samples are not independent resolution cells."
        }
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sensor", choices=sorted(SENSOR_NOTES), required=True)
    parser.add_argument("--target-area-m2", type=float, default=100.0)
    parser.add_argument("--resolution-x-m", type=float, required=True,
                        help="Actual product effective resolution along x, metres.")
    parser.add_argument("--resolution-y-m", type=float, required=True,
                        help="Actual product effective resolution along y, metres.")
    parser.add_argument("--pixel-spacing-x-m", type=float)
    parser.add_argument("--pixel-spacing-y-m", type=float)
    parser.add_argument("--min-cells-per-axis", type=int, default=3)
    parser.add_argument("--output", default="-")
    args = parser.parse_args()
    try:
        result = evaluate(args.target_area_m2, args.resolution_x_m, args.resolution_y_m,
                          args.pixel_spacing_x_m, args.pixel_spacing_y_m, args.min_cells_per_axis)
        result["sensor"] = args.sensor
        result["sensor_note"] = SENSOR_NOTES[args.sensor]
        result["depth_detection"] = "not_evaluated"
        result["cavity_detection"] = "not_evaluated"
        encoded = json.dumps(result, indent=2, ensure_ascii=False)
        if args.output == "-":
            print(encoded)
        else:
            with open(args.output, "w", encoding="utf-8") as handle:
                handle.write(encoded + "\\n")
        return 0
    except Exception as exc:
        print(json.dumps({"status": "invalid_input", "error": str(exc)}), file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
