#!/usr/bin/env python3
"""Physics screening model for plane-wave propagation through lossy soil.

This is NOT a satellite radar equation or a cavity detector. It computes
homogeneous-layer dielectric attenuation and ideal normal-incidence interface
reflection as a deliberately optimistic reference case. It omits finite-target
scattering, roughness, antenna/system losses, speckle, clutter, noise and SAR
processing. Synthetic results are not measured ground truth.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Iterable

C_M_S = 299_792_458.0
EPSILON_0_F_M = 8.854_187_8128e-12

BANDS = {
    "NISAR_L": {"frequency_hz": 1.2575e9, "reference": "NISAR L-SAR Frequency A; mission documentation"},
    "BIOMASS_P": {"frequency_hz": 435e6, "reference": "ESA BIOMASS P-band centre frequency"},
}

# Literature measurements are reference points, not universal soil classes.
LITERATURE_PRESETS = {
    "dry_sand_p_0p5ghz": {
        "frequency_hz": 0.5e9, "epsilon_real": 2.11, "loss_tangent": 0.0103,
        "reported_attenuation_db_m": 0.68,
        "source": "Measurements summarized in Measurements of dielectric loss factors due to a Martian dust analog, JGR Planets, DOI 10.1029/2002JE001957; #60 Silver Sand, not Egyptian field soil."
    },
    "dry_sand_l_1p24ghz": {
        "frequency_hz": 1.24e9, "epsilon_real": 2.11, "loss_tangent": 0.0038,
        "reported_attenuation_db_m": 0.63,
        "source": "Same paper and sample family; laboratory dry silver sand, not a universal desert value."
    },
    "safsaf_egypt_l_1p5ghz_low_loss": {
        "frequency_hz": 1.5e9, "epsilon_real": 3.62, "loss_tangent": 0.007,
        "reported_attenuation_db_m": 1.5,
        "source": "Safsaf Oasis, Egypt samples as summarized in JGR Planets DOI 10.1029/2002JE001957; lower reported attenuation bound."
    },
    "safsaf_egypt_l_1p5ghz_high_loss": {
        "frequency_hz": 1.5e9, "epsilon_real": 3.62, "loss_tangent": 0.010,
        "reported_attenuation_db_m": 2.2,
        "source": "Safsaf Oasis, Egypt samples as summarized in JGR Planets DOI 10.1029/2002JE001957; upper reported attenuation bound."
    },
}

def _positive_finite(name: str, value: float, allow_zero: bool = False) -> float:
    value = float(value)
    if not math.isfinite(value) or (value < 0 if allow_zero else value <= 0):
        raise ValueError(f"{name} must be {'non-negative' if allow_zero else 'positive'} and finite")
    return value

def complex_permittivity(epsilon_real: float, loss_tangent: float,
                         conductivity_s_m: float, frequency_hz: float) -> complex:
    """Relative permittivity using exp(+jwt) convention: eps* = eps' - j eps''."""
    er = _positive_finite("epsilon_real", epsilon_real)
    tand = _positive_finite("loss_tangent", loss_tangent, allow_zero=True)
    sigma = _positive_finite("conductivity_s_m", conductivity_s_m, allow_zero=True)
    freq = _positive_finite("frequency_hz", frequency_hz)
    omega_eps = 2.0 * math.pi * freq * EPSILON_0_F_M
    eps_imag = er * tand + sigma / omega_eps
    return complex(er, -eps_imag)

def attenuation_db_per_m(frequency_hz: float, epsilon_real: float,
                          loss_tangent: float, conductivity_s_m: float = 0.0) -> float:
    """One-way power attenuation in dB/m for a homogeneous non-magnetic medium."""
    freq = _positive_finite("frequency_hz", frequency_hz)
    eps = complex_permittivity(epsilon_real, loss_tangent, conductivity_s_m, freq)
    refractive_index = (eps ** 0.5)
    alpha_np_m = (2.0 * math.pi * freq / C_M_S) * abs(refractive_index.imag)
    return 8.685889638 * alpha_np_m

def power_reflectivity(epsilon_a: complex, epsilon_b: complex) -> float:
    """Normal-incidence power reflectivity at a planar, non-magnetic interface."""
    na, nb = epsilon_a ** 0.5, epsilon_b ** 0.5
    denominator = na + nb
    if abs(denominator) == 0:
        raise ValueError("Invalid interface impedance")
    gamma = (na - nb) / denominator
    return min(1.0, max(0.0, abs(gamma) ** 2))

def simulate_depth(frequency_hz: float, depth_m: float, epsilon_real: float,
                   loss_tangent: float, conductivity_s_m: float = 0.0,
                   cavity_epsilon_real: float = 1.0,
                   cavity_loss_tangent: float = 0.0) -> dict:
    """Ideal planar-interface return relative to incident power at soil surface.

    Ignores finite cavity geometry and satellite radar equation. Reported dB is
    a propagation/interface reference only, never a predicted satellite SNR.
    """
    freq = _positive_finite("frequency_hz", frequency_hz)
    depth = _positive_finite("depth_m", depth_m, allow_zero=True)
    soil_eps = complex_permittivity(epsilon_real, loss_tangent, conductivity_s_m, freq)
    air_eps = complex_permittivity(cavity_epsilon_real, cavity_loss_tangent, 0.0, freq)
    alpha_db_m = attenuation_db_per_m(freq, epsilon_real, loss_tangent, conductivity_s_m)
    surface_r = power_reflectivity(1 + 0j, soil_eps)
    target_r = power_reflectivity(soil_eps, air_eps)
    one_way_loss_db = alpha_db_m * depth
    round_trip_loss_db = 2.0 * one_way_loss_db
    surface_transmission = max(0.0, 1.0 - surface_r)
    if target_r <= 0 or surface_transmission <= 0:
        ideal_return_db = None
    else:
        ideal_return_db = 10.0 * math.log10(
            (surface_transmission ** 2) * target_r
        ) - round_trip_loss_db
    return {
        "depth_m": depth,
        "frequency_hz": freq,
        "soil_epsilon_real": epsilon_real,
        "soil_loss_tangent": loss_tangent,
        "conductivity_s_m": conductivity_s_m,
        "one_way_power_attenuation_db_m": alpha_db_m,
        "one_way_path_loss_db": one_way_loss_db,
        "round_trip_path_loss_db": round_trip_loss_db,
        "surface_power_reflectivity": surface_r,
        "ideal_planar_soil_to_air_interface_reflectivity": target_r,
        "idealized_interface_return_relative_to_incident_power_db": ideal_return_db,
        "interpretation": "ideal_planar_interface_reference_only_not_satellite_echo_or_snr"
    }

def run_sensitivity(band: str, depths_m: Iterable[float] = (1, 5, 10, 15, 20, 25)) -> dict:
    if band not in BANDS:
        raise ValueError(f"Unknown band: {band}")
    scenarios = []
    if band == "BIOMASS_P":
        preset_names = ["dry_sand_p_0p5ghz"]
    else:
        preset_names = ["dry_sand_l_1p24ghz", "safsaf_egypt_l_1p5ghz_low_loss",
                        "safsaf_egypt_l_1p5ghz_high_loss"]
    for name in preset_names:
        preset = LITERATURE_PRESETS[name]
        rows = [simulate_depth(preset["frequency_hz"], d, preset["epsilon_real"],
                               preset["loss_tangent"]) for d in depths_m]
        modelled_attenuation = rows[0]["one_way_power_attenuation_db_m"] if rows else None
        scenario_frequency = preset["frequency_hz"]
        mission_frequency = BANDS[band]["frequency_hz"]
        scenarios.append({
            "scenario_id": name,
            "source": preset["source"],
            "source_doi": "10.1029/2002JE001957",
            "scenario_frequency_hz": scenario_frequency,
            "mission_center_frequency_hz": mission_frequency,
            "frequency_difference_from_mission_percent": (
                100.0 * (scenario_frequency - mission_frequency) / mission_frequency
            ),
            "frequency_note": "This is the published literature-analogue frequency. It is not silently replaced with the mission centre frequency; the material parameters are not validated at other frequencies.",
            "reported_literature_attenuation_db_m": preset["reported_attenuation_db_m"],
            "modelled_attenuation_db_m": modelled_attenuation,
            "model_minus_reported_attenuation_db_m": (
                modelled_attenuation - preset["reported_attenuation_db_m"]
                if modelled_attenuation is not None else None
            ),
            "attenuation_comparison_note": "The difference is a transparent model-versus-published-value check, not a calibration or proof that the analogue represents local Egyptian soil.",
            "depth_results": rows
        })
    return {
        "model": "homogeneous_lossy_half_space_plus_ideal_planar_interface",
        "band": band,
        "mission_frequency_reference": BANDS[band],
        "scenario_results": scenarios,
        "not_modelled": [
            "finite cavity size, shape, orientation and 3-D scattering",
            "surface and subsurface roughness, layering and lateral heterogeneity",
            "antenna pattern, incidence angle, polarization, range spreading and radar equation",
            "system noise, thermal noise, speckle, clutter, calibration and SAR processing",
            "actual satellite product sensitivity or detection probability"
        ],
        "scientific_status": "physics_sensitivity_experiment_not_detection_model",
        "depth_claim": "No depth estimate or satellite detectability conclusion is supported by this model."
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--band", choices=sorted(BANDS), required=True)
    parser.add_argument("--depths-m", default="1,5,10,15,20,25")
    parser.add_argument("--output", default="-")
    args = parser.parse_args()
    try:
        depths = [_positive_finite("depth_m", v, allow_zero=True)
                  for v in args.depths_m.split(",") if v.strip()]
        if not depths:
            raise ValueError("At least one depth is required")
        result = run_sensitivity(args.band, depths)
        encoded = json.dumps(result, indent=2, ensure_ascii=False)
        if args.output == "-":
            print(encoded)
        else:
            with open(args.output, "w", encoding="utf-8") as handle:
                handle.write(encoded + "\n")
        return 0
    except Exception as exc:
        print(json.dumps({"status": "invalid_input", "error": str(exc)}), file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
