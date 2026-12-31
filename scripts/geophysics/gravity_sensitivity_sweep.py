#!/usr/bin/env python3
"""Parameter sweep for idealized gravity responses of small buried density deficits.

This is a synthetic sensitivity study, NOT a cavity detector, survey-design guarantee,
or depth estimator. Thresholds are user-supplied illustrative comparison levels only.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
from typing import Any

from gravity_void_forward import simulate_spherical_density_deficit


def _parse_numbers(raw: str, name: str) -> list[float]:
    try:
        values = [float(part.strip()) for part in raw.split(",") if part.strip()]
    except ValueError as exc:
        raise ValueError(f"{name} must be a comma-separated list of numbers.") from exc
    if not values or not all(math.isfinite(value) for value in values):
        raise ValueError(f"{name} must contain finite numbers.")
    if any(value <= 0 for value in values):
        raise ValueError(f"{name} values must be greater than zero.")
    return sorted(set(values))


def run_sensitivity_sweep(
    *,
    radii_m: list[float],
    depths_to_top_m: list[float],
    host_densities_kg_m3: list[float],
    fill_densities_kg_m3: list[float],
    illustrative_noise_floors_mgal: list[float],
) -> dict[str, Any]:
    """Evaluate central idealized anomaly across geometry, density and noise scenarios."""
    groups = {
        "radii_m": radii_m,
        "depths_to_top_m": depths_to_top_m,
        "host_densities_kg_m3": host_densities_kg_m3,
        "fill_densities_kg_m3": fill_densities_kg_m3,
        "illustrative_noise_floors_mgal": illustrative_noise_floors_mgal,
    }
    for name, values in groups.items():
        if not values or any(not math.isfinite(v) or v <= 0 for v in values):
            raise ValueError(f"{name} must contain positive finite values.")
    if any(fill >= host for fill in fill_densities_kg_m3 for host in host_densities_kg_m3):
        raise ValueError("Every fill density must be lower than every host density.")

    scenarios: list[dict[str, Any]] = []
    for radius in sorted(set(radii_m)):
        for top_depth in sorted(set(depths_to_top_m)):
            center_depth = top_depth + radius
            for host in sorted(set(host_densities_kg_m3)):
                for fill in sorted(set(fill_densities_kg_m3)):
                    model = simulate_spherical_density_deficit(
                        radius_m=radius,
                        depth_to_center_m=center_depth,
                        host_density_kg_m3=host,
                        fill_density_kg_m3=fill,
                        profile_half_width_m=1.0,
                        station_spacing_m=1.0,
                    )
                    anomaly = abs(model["derived"]["central_anomaly_mgal"])
                    comparisons = []
                    for floor in sorted(set(illustrative_noise_floors_mgal), reverse=True):
                        comparisons.append({
                            "illustrative_noise_floor_mgal": floor,
                            "signal_to_floor_ratio": anomaly / floor,
                            "above_floor_in_ideal_model": anomaly >= floor,
                        })
                    scenarios.append({
                        "radius_m": radius,
                        "diameter_m": 2.0 * radius,
                        "depth_to_top_m": top_depth,
                        "depth_to_center_m": center_depth,
                        "host_density_kg_m3": host,
                        "fill_density_kg_m3": fill,
                        "density_deficit_kg_m3": host - fill,
                        "absolute_central_anomaly_mgal": anomaly,
                        "threshold_comparisons": comparisons,
                        "status": "synthetic_scenario_not_field_detection",
                    })

    return {
        "model": "spherical_density_deficit_gravity_sensitivity_sweep_v1",
        "status": "synthetic_sensitivity_analysis_only",
        "scenario_count": len(scenarios),
        "input_ranges": groups,
        "assumptions": [
            "isolated uniform sphere in a homogeneous infinite host",
            "flat surface and depth_to_top measured vertically from surface",
            "fill is less dense than host; no terrain, regional field, drift, tides or noise model",
            "central anomaly is the ideal analytic response at x=0",
        ],
        "threshold_policy": (
            "Noise floors are illustrative user-supplied comparison values, not claims about "
            "instrument performance, achievable field precision, or detection probability."
        ),
        "interpretation_policy": (
            "Above/below-floor flags compare a noiseless synthetic signal with a chosen number "
            "only. They do not establish detectability, cavity existence, location accuracy, "
            "or depth recovery in real geology."
        ),
        "scenarios": scenarios,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--radii-m", default="0.5,1,2,3,5")
    parser.add_argument("--depths-to-top-m", default="5,10,15,20,25")
    parser.add_argument("--host-densities-kg-m3", default="1800,2200,2600")
    parser.add_argument("--fill-densities-kg-m3", default="1.2,1000")
    parser.add_argument("--noise-floors-mgal", default="0.001,0.005,0.01")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--csv-output", type=Path)
    args = parser.parse_args()
    try:
        result = run_sensitivity_sweep(
            radii_m=_parse_numbers(args.radii_m, "radii-m"),
            depths_to_top_m=_parse_numbers(args.depths_to_top_m, "depths-to-top-m"),
            host_densities_kg_m3=_parse_numbers(args.host_densities_kg_m3, "host-densities-kg-m3"),
            fill_densities_kg_m3=_parse_numbers(args.fill_densities_kg_m3, "fill-densities-kg-m3"),
            illustrative_noise_floors_mgal=_parse_numbers(args.noise_floors_mgal, "noise-floors-mgal"),
        )
    except ValueError as exc:
        parser.error(str(exc))

    rendered = json.dumps(result, indent=2)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    if args.csv_output:
        with args.csv_output.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=[
                "radius_m", "diameter_m", "depth_to_top_m", "depth_to_center_m",
                "host_density_kg_m3", "fill_density_kg_m3", "density_deficit_kg_m3",
                "absolute_central_anomaly_mgal", "status",
            ])
            writer.writeheader()
            writer.writerows({key: row[key] for key in writer.fieldnames} for row in result["scenarios"])
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
