#!/usr/bin/env python3
"""Conservative evidence-quality and target-scale gate for satellite observations.

This is an evidence audit, not a cavity detector. It does not estimate depth,
cavity probability, or physical detectability from surface proxies.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from datetime import date

ROLES = {
    "subsurface_sensitive_radar",
    "surface_deformation",
    "optical_surface_proxy",
    "geomorphology",
    "thermal_surface_proxy",
}
EVIDENCE_CLASSES = {"measured", "modelled", "inferred"}
REQUIRED = (
    "observation_id", "sensor", "product", "acquisition_date",
    "native_effective_resolution_m", "pixel_spacing_m", "evidence_role",
    "evidence_class", "source_url",
)

def number(value, field):
    try:
        out = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{field} must be numeric") from exc
    if not math.isfinite(out) or out <= 0:
        raise ValueError(f"{field} must be finite and positive")
    return out

def validate_observation(obs):
    if not isinstance(obs, dict):
        raise ValueError("each observation must be an object")
    missing = [key for key in REQUIRED if obs.get(key) in (None, "")]
    if missing:
        raise ValueError("missing required fields: " + ", ".join(missing))
    try:
        date.fromisoformat(str(obs["acquisition_date"]))
    except ValueError as exc:
        raise ValueError("acquisition_date must be ISO YYYY-MM-DD") from exc
    role = obs["evidence_role"]
    evidence_class = obs["evidence_class"]
    if role not in ROLES:
        raise ValueError(f"unsupported evidence_role: {role}")
    if evidence_class not in EVIDENCE_CLASSES:
        raise ValueError(f"unsupported evidence_class: {evidence_class}")
    native = number(obs["native_effective_resolution_m"], "native_effective_resolution_m")
    spacing = number(obs["pixel_spacing_m"], "pixel_spacing_m")
    # Oversampled pixel grids are possible; retain the ratio but never use
    # pixel spacing as a substitute for the native effective resolution.
    url = str(obs["source_url"])
    if not (url.startswith("https://") or url.startswith("http://") or url.startswith("doi:")):
        raise ValueError("source_url must be http(s) or doi:")
    return native, spacing

def evaluate(payload):
    if not isinstance(payload, dict):
        raise ValueError("input root must be an object")
    target = payload.get("target") or {}
    area = number(target.get("area_m2"), "target.area_m2")
    depth = number(target.get("depth_m"), "target.depth_m")
    side = math.sqrt(area)
    scale_limit = side / 3.0
    observations = payload.get("observations", [])
    if not isinstance(observations, list):
        raise ValueError("observations must be a list")
    audited = []
    for obs in observations:
        native, spacing = validate_observation(obs)
        scale_ok = native <= scale_limit
        audited.append({
            "observation_id": obs["observation_id"],
            "sensor": obs["sensor"],
            "product": obs["product"],
            "evidence_role": obs["evidence_role"],
            "evidence_class": obs["evidence_class"],
            "native_effective_resolution_m": native,
            "pixel_spacing_m": spacing,
            "pixel_spacing_to_native_resolution_ratio": spacing / native,
            "target_scale_screen": "passes_heuristic_scale_screen" if scale_ok else "fails_heuristic_scale_screen",
            "can_establish_cavity_or_depth": False,
        })
    relevant = [x for x in audited if x["target_scale_screen"] == "passes_heuristic_scale_screen"]
    roles = {x["evidence_role"] for x in relevant}
    alternatives = payload.get("alternative_hypotheses", [])
    if not isinstance(alternatives, list):
        raise ValueError("alternative_hypotheses must be a list")
    if not relevant:
        status = "not_observable_at_target_scale_with_supplied_observations"
    elif roles <= {"optical_surface_proxy", "geomorphology", "thermal_surface_proxy"}:
        status = "surface_proxy_evidence_only"
    elif "subsurface_sensitive_radar" not in roles and "surface_deformation" in roles:
        status = "surface_deformation_evidence_only"
    else:
        status = "candidate_anomaly_requires_competing_explanation_review"
    return {
        "schema_version": "1.0",
        "scientific_status": "evidence_gate_not_cavity_detection",
        "status": status,
        "target": {
            "area_m2": area,
            "assumed_square_equivalent_side_m": side,
            "requested_depth_m_not_verified": depth,
            "heuristic_native_resolution_limit_m": scale_limit,
        },
        "observation_count": len(audited),
        "scale_eligible_observation_count": len(relevant),
        "observations": audited,
        "alternative_hypotheses": alternatives,
        "required_interpretation": [
            "Passing the scale screen does not prove subsurface sensitivity or detection.",
            "Pixel spacing is not native effective resolution and cannot create information by resampling.",
            "Surface deformation indicates motion at the surface, not a direct image of a cavity.",
            "Optical, vegetation, thermal and geomorphic indicators are surface proxies.",
            "No numeric depth or cavity probability is inferred from these observations.",
            "A candidate requires review of competing explanations and source provenance.",
        ],
        "next_required_checks": [
            "verify acquisition-specific product mode, polarization and native effective resolution",
            "verify calibration, noise floor, incidence angle, geolocation and temporal coherence where applicable",
            "review surface sediment, paleochannel, dune-motion, moisture, anthropogenic and topographic alternatives",
            "require independently sourced local dielectric parameters before material-loss calculations",
        ],
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="JSON evidence package")
    parser.add_argument("--output", default="-")
    args = parser.parse_args()
    try:
        payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
        result = evaluate(payload)
        encoded = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        if args.output == "-":
            print(encoded)
        else:
            Path(args.output).write_text(encoded + "\n", encoding="utf-8")
        return 0
    except (OSError, json.JSONDecodeError, ValueError, OverflowError, ArithmeticError) as exc:
        print(json.dumps({"status": "invalid_input", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
