#!/usr/bin/env python3
"""Analytical gravity-response simulator for an idealized buried density deficit.

This is a forward-modeling aid, not a cavity detector or depth estimator. It assumes
a homogeneous host and an isolated spherical body in an infinite medium. Real surveys
require terrain, regional-field, geology and instrument-noise corrections.
"""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path
from typing import Any

G_M3_KG_S2 = 6.67430e-11
M_S2_TO_MGAL = 1.0e5

def simulate_spherical_density_deficit(*, radius_m: float, depth_to_center_m: float,
        host_density_kg_m3: float, fill_density_kg_m3: float = 1.2,
        profile_half_width_m: float = 30.0, station_spacing_m: float = 1.0) -> dict[str, Any]:
    """Return the vertical gravity anomaly profile in mGal for a uniform sphere."""
    values = (radius_m, depth_to_center_m, host_density_kg_m3, fill_density_kg_m3,
              profile_half_width_m, station_spacing_m)
    if not all(math.isfinite(v) for v in values):
        raise ValueError("All model parameters must be finite numbers.")
    if radius_m <= 0:
        raise ValueError("radius_m must be greater than zero.")
    if depth_to_center_m <= radius_m:
        raise ValueError("The sphere must be fully below the surface (depth > radius).")
    if host_density_kg_m3 <= 0 or fill_density_kg_m3 < 0:
        raise ValueError("Densities must be positive (fill density may be zero).")
    if fill_density_kg_m3 >= host_density_kg_m3:
        raise ValueError("This simulator requires a density deficit (fill < host).")
    if profile_half_width_m <= 0 or station_spacing_m <= 0:
        raise ValueError("Profile width and station spacing must be positive.")
    count = int(math.floor((2.0 * profile_half_width_m) / station_spacing_m)) + 1
    if count > 20001:
        raise ValueError("Profile would exceed 20,001 stations; increase station spacing.")
    x_values = [-profile_half_width_m + i * station_spacing_m for i in range(count)]
    contrast = fill_density_kg_m3 - host_density_kg_m3
    volume = (4.0 / 3.0) * math.pi * radius_m ** 3
    mass_contrast = contrast * volume
    profile = []
    for x in x_values:
        r2 = x * x + depth_to_center_m ** 2
        anomaly = G_M3_KG_S2 * mass_contrast * depth_to_center_m / (r2 ** 1.5)
        profile.append({"offset_x_m": round(x, 6), "delta_g_mgal": anomaly * M_S2_TO_MGAL})
    peak = min(profile, key=lambda item: abs(item["offset_x_m"]))
    return {
        "model": "isolated_uniform_sphere_gravity_forward_v1",
        "status": "synthetic_forward_model_only",
        "assumptions": ["homogeneous infinite host medium", "isolated uniform sphere",
            "flat surface datum", "no terrain, regional-field, drift, tides or noise correction",
            "depth is measured to sphere centre"],
        "parameters": {"radius_m": radius_m, "diameter_m": 2 * radius_m,
            "depth_to_center_m": depth_to_center_m, "depth_to_top_m": depth_to_center_m-radius_m,
            "host_density_kg_m3": host_density_kg_m3, "fill_density_kg_m3": fill_density_kg_m3,
            "density_contrast_kg_m3": contrast, "profile_half_width_m": profile_half_width_m,
            "station_spacing_m": station_spacing_m},
        "derived": {"volume_m3": volume, "mass_contrast_kg": mass_contrast,
            "central_anomaly_mgal": peak["delta_g_mgal"]},
        "profile": profile,
        "interpretation": "Predicted response for this idealized density model only; not proof of a cavity, detection probability or field-calibrated depth estimate.",
        "required_before_field_interpretation": ["measured host and infill density constraints",
            "survey geometry and elevation data", "instrument repeatability/noise and drift assessment",
            "terrain and regional gravity corrections", "independent geological or geophysical validation"]
    }

def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--radius-m", type=float, required=True)
    p.add_argument("--depth-to-center-m", type=float, required=True)
    p.add_argument("--host-density-kg-m3", type=float, required=True)
    p.add_argument("--fill-density-kg-m3", type=float, default=1.2)
    p.add_argument("--profile-half-width-m", type=float, default=30.0)
    p.add_argument("--station-spacing-m", type=float, default=1.0)
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    try:
        result = simulate_spherical_density_deficit(radius_m=a.radius_m,
            depth_to_center_m=a.depth_to_center_m, host_density_kg_m3=a.host_density_kg_m3,
            fill_density_kg_m3=a.fill_density_kg_m3, profile_half_width_m=a.profile_half_width_m,
            station_spacing_m=a.station_spacing_m)
    except ValueError as exc:
        p.error(str(exc))
    rendered = json.dumps(result, indent=2)
    if a.output:
        a.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
