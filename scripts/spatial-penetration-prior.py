#!/usr/bin/env python3
"""Create an uncertainty-aware, per-cell radar material-loss prior.

This is deliberately NOT a cavity detector and does not infer dielectric
properties from backscatter, optical indices, DEM offsets, or mineral proxies.
Those remote-sensing covariates are retained as contextual features only.
A numerical path-loss envelope is produced only when externally sourced
dielectric-property bounds are supplied for the cell.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

C_M_S = 299_792_458.0
EPSILON_0_F_M = 8.854_187_8128e-12

NUMERIC_CONTEXT_FIELDS = (
    "backscatter_db", "insar_cband_dem_offset_m", "ndvi",
    "bare_soil_fraction", "roughness_proxy", "hematite_proxy",
)
DIELECTRIC_FIELDS = (
    "epsilon_real_min", "epsilon_real_max",
    "loss_tangent_min", "loss_tangent_max",
    "conductivity_s_m_min", "conductivity_s_m_max",
)

def finite_number(value, field):
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{field} must be numeric") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field} must be finite")
    return number

def attenuation_db_m(frequency_hz, epsilon_real, loss_tangent, conductivity_s_m):
    freq = finite_number(frequency_hz, "frequency_hz")
    er = finite_number(epsilon_real, "epsilon_real")
    tand = finite_number(loss_tangent, "loss_tangent")
    sigma = finite_number(conductivity_s_m, "conductivity_s_m")
    if freq <= 0 or er <= 0 or tand < 0 or sigma < 0:
        raise ValueError("frequency and epsilon_real must be positive; losses must be non-negative")
    eps_imag = er * tand + sigma / (2.0 * math.pi * freq * EPSILON_0_F_M)
    refractive_index = complex(er, -eps_imag) ** 0.5
    alpha_np_m = (2.0 * math.pi * freq / C_M_S) * abs(refractive_index.imag)
    result = 8.685889638 * alpha_np_m
    if not math.isfinite(result):
        raise ValueError("attenuation calculation produced a non-finite value")
    return result

def context_value(row, field):
    raw = row.get(field, "")
    if raw in (None, ""):
        return None
    return finite_number(raw, field)

def evaluate_cell(row):
    cell_id = (row.get("cell_id") or "").strip()
    if not cell_id:
        raise ValueError("cell_id is required")
    result = {
        "cell_id": cell_id,
        "feature_observations": {},
        "dielectric_parameter_provenance": {
            "property_status": (row.get("property_status") or "unknown").strip(),
            "property_source": (row.get("property_source") or "").strip() or None,
        },
        "material_path_loss": None,
        "status": "insufficient_dielectric_evidence",
        "interpretation": (
            "No numerical penetration or path-loss prior is emitted because "
            "cell-specific dielectric bounds were not supplied."
        ),
    }
    for field in NUMERIC_CONTEXT_FIELDS:
        result["feature_observations"][field] = context_value(row, field)

    values = {}
    for field in DIELECTRIC_FIELDS:
        raw = row.get(field, "")
        values[field] = None if raw in (None, "") else finite_number(raw, field)

    if all(value is None for value in values.values()):
        return result
    if any(value is None for value in values.values()):
        raise ValueError(f"{cell_id}: provide all six dielectric bound fields or none")

    if values["epsilon_real_min"] <= 0 or values["epsilon_real_max"] < values["epsilon_real_min"]:
        raise ValueError(f"{cell_id}: invalid epsilon_real interval")
    if values["loss_tangent_min"] < 0 or values["loss_tangent_max"] < values["loss_tangent_min"]:
        raise ValueError(f"{cell_id}: invalid loss_tangent interval")
    if values["conductivity_s_m_min"] < 0 or values["conductivity_s_m_max"] < values["conductivity_s_m_min"]:
        raise ValueError(f"{cell_id}: invalid conductivity interval")

    freq = finite_number(row.get("frequency_hz"), "frequency_hz")
    depth = finite_number(row.get("path_depth_m"), "path_depth_m")
    if freq <= 0 or depth <= 0:
        raise ValueError("frequency_hz and path_depth_m must be positive")

    # Provenance is mandatory whenever a numeric material envelope is requested.
    raw_status = (row.get("property_status") or "").strip()
    raw_source = (row.get("property_source") or "").strip()
    if not raw_status or not raw_source:
        raise ValueError(f"{cell_id}: numeric dielectric bounds require property_status and property_source")

    # For fixed loss tangent and conductivity, attenuation as a function of
    # epsilon_real can have an interior minimum. Corner-only sampling misses it.
    # The stationary point follows from d(alpha^2)/d(epsilon_real)=0:
    # er* = c*(1-tan^2)/(tan*(1+tan^2)), c=sigma/(2*pi*f*epsilon0).
    # The maximum over this one-dimensional interval is at an endpoint.
    er_min = values["epsilon_real_min"]
    er_max = values["epsilon_real_max"]
    attenuations = []
    for tand in (values["loss_tangent_min"], values["loss_tangent_max"]):
        for sigma in (values["conductivity_s_m_min"], values["conductivity_s_m_max"]):
            candidates = [er_min, er_max]
            c_term = sigma / (2.0 * math.pi * freq * EPSILON_0_F_M)
            if 0.0 < tand < 1.0 and c_term > 0.0:
                stationary = c_term * (1.0 - tand * tand) / (tand * (1.0 + tand * tand))
                if er_min < stationary < er_max:
                    candidates.append(stationary)
            attenuations.extend(
                attenuation_db_m(freq, er, tand, sigma) for er in candidates
            )
    low = min(attenuations)
    high = max(attenuations)
    status = raw_status
    source = raw_source
    result["material_path_loss"] = {
        "frequency_hz": freq,
        "assumed_homogeneous_path_depth_m": depth,
        "one_way_material_loss_db_range": [low * depth, high * depth],
        "round_trip_material_loss_db_range": [2.0 * low * depth, 2.0 * high * depth],
        "one_way_attenuation_db_m_range": [low, high],
        "parameter_envelope_type": "deterministic_interval_corner_envelope_not_statistical_confidence_interval",
        "source_status": status,
        "source_reference": source,
    }
    if status not in ("measured_local", "independently_calibrated_local"):
        result["status"] = "provisional_material_screen_only"
        result["interpretation"] = (
            "A material-loss envelope was calculated from supplied dielectric bounds, "
            "but the parameter source is not independently calibrated local evidence."
        )
    else:
        result["status"] = "locally_parameterized_material_screen_only"
        result["interpretation"] = (
            "A locally sourced material-loss envelope was calculated. It is still not "
            "a satellite echo, cavity detectability, or depth-detection result."
        )
    return result

def run(input_csv):
    rows = []
    with open(input_csv, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or "cell_id" not in reader.fieldnames:
            raise ValueError("CSV must include a cell_id header")
        for line_number, row in enumerate(reader, start=2):
            try:
                rows.append(evaluate_cell(row))
            except Exception as exc:
                raise ValueError(f"CSV line {line_number}: {exc}") from exc
    return {
        "schema_version": "1.0",
        "scientific_status": "spatial_material_prior_not_satellite_detection",
        "cell_count": len(rows),
        "cells": rows,
        "global_limitations": [
            "Backscatter, polarization, InSAR offsets, optical indices, roughness and mineral proxies are not converted into dielectric properties by this tool.",
            "No cavity geometry, coherent scattering, SAR point-spread function, satellite link budget, noise, clutter or detection probability is modelled.",
            "The path-loss interval is a deterministic envelope over supplied parameter bounds, not a statistical confidence interval.",
            "A homogeneous path is assumed; use the separate layered-medium model for explicitly specified layer stacks.",
            "Literature analogues and remote-sensing-derived parameters must not be labelled local ground truth.",
            "No numeric cavity depth is inferred. The tool may return insufficient_dielectric_evidence."
        ],
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="CSV of per-cell features and optional dielectric bounds")
    parser.add_argument("--output", default="-")
    args = parser.parse_args()
    try:
        result = run(args.input)
        encoded = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        if args.output == "-":
            print(encoded)
        else:
            Path(args.output).write_text(encoded + "\n", encoding="utf-8")
        return 0
    except (OSError, ValueError, OverflowError, ZeroDivisionError, ArithmeticError) as exc:
        print(json.dumps({"status": "invalid_input", "error": str(exc)}), file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
