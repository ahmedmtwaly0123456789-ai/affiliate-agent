#!/usr/bin/env python3
"""Build a non-submitting HyP3 InSAR job plan from Sentinel-1 SLC pair candidates.

This script never authenticates, submits jobs, downloads products or spends credits.
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import re
import sys

GRANULE_RE = re.compile(
    r"^S1[ABCD]_IW_SLC__1S(?:DV|DH|SV|SH)_"
    r"\d{8}T\d{6}_\d{8}T\d{6}_\d{6}_[0-9A-F]{6}_[0-9A-F]{4}$",
    re.IGNORECASE,
)
PIXEL_SPACING_M = 40.0
EFFECTIVE_RESOLUTION_M = 80.0


def parse_time(value):
    if not isinstance(value, str):
        raise ValueError("pair acquisition timestamp is missing")
    parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("pair acquisition timestamps must include a timezone")
    return parsed.astimezone(dt.timezone.utc)


def validate_pair(pair):
    if not isinstance(pair, dict):
        return False, "pair_not_object"
    first, second = pair.get("master_id"), pair.get("slave_id")
    if not isinstance(first, str) or not GRANULE_RE.fullmatch(first):
        return False, "invalid_reference_iw_slc_granule_id"
    if not isinstance(second, str) or not GRANULE_RE.fullmatch(second):
        return False, "invalid_secondary_iw_slc_granule_id"
    if first == second:
        return False, "reference_and_secondary_granules_are_identical"
    if pair.get("relative_orbit") is None or not isinstance(pair.get("relative_orbit"), int):
        return False, "relative_orbit_missing"
    if pair.get("orbit_state") not in ("ascending", "descending"):
        return False, "orbit_direction_missing_or_invalid"
    pols = pair.get("polarizations")
    if not isinstance(pols, list) or not pols or any(p not in ("VV", "HH", "VH", "HV") for p in pols):
        return False, "polarization_metadata_missing_or_invalid"
    if "VV" not in pols and "HH" not in pols:
        return False, "no_supported_co_polarization"
    try:
        t1, t2 = parse_time(pair.get("master_datetime")), parse_time(pair.get("slave_datetime"))
    except (ValueError, TypeError):
        return False, "invalid_pair_acquisition_times"
    if t1 >= t2:
        return False, "reference_must_be_older_than_secondary"
    if first.split("_")[0] not in ("S1A", "S1B", "S1C", "S1D") or second.split("_")[0] not in ("S1A", "S1B", "S1C", "S1D"):
        return False, "unsupported_platform"
    if first.split("_")[3] != second.split("_")[3]:
        return False, "product_mode_or_polarization_code_mismatch"
    return True, None


def plan(payload, target_side_m=None, max_jobs=5):
    if not isinstance(payload, dict):
        raise ValueError("Input must be a JSON object.")
    if not isinstance(payload.get("pairs"), list):
        raise ValueError("pairs must be an array.")
    if not isinstance(max_jobs, int) or isinstance(max_jobs, bool) or max_jobs < 1 or max_jobs > 25:
        raise ValueError("max_jobs must be an integer between 1 and 25.")
    if target_side_m is not None:
        target_side_m = float(target_side_m)
        if not math.isfinite(target_side_m) or target_side_m <= 0:
            raise ValueError("target_side_m must be positive and finite.")
    candidates, rejected = [], []
    for index, pair in enumerate(payload["pairs"]):
        ok, reason = validate_pair(pair)
        if not ok:
            rejected.append({"index": index, "reason": reason})
            continue
        digest = hashlib.sha256((pair["master_id"] + "|" + pair["slave_id"]).encode()).hexdigest()[:12]
        target_status = (
            "not_observable_at_target_scale"
            if target_side_m is not None and target_side_m < EFFECTIVE_RESOLUTION_M
            else "context_scale_only"
            if target_side_m is not None
            else "target_scale_not_assessed"
        )
        candidates.append({
            "pair_id": "hyp3-" + digest,
            "reference_granule": pair["master_id"],
            "secondary_granule": pair["slave_id"],
            "reference_datetime": pair["master_datetime"],
            "secondary_datetime": pair["slave_datetime"],
            "relative_orbit": pair["relative_orbit"],
            "orbit_state": pair["orbit_state"],
            "polarizations": pair["polarizations"],
            "target_side_m": target_side_m,
            "target_observability": target_status,
            "product": {
                "provider": "ASF HyP3 Basic",
                "job_type": "INSAR_GAMMA",
                "pixel_spacing_m": PIXEL_SPACING_M,
                "effective_resolution_m": EFFECTIVE_RESOLUTION_M,
                "looks": "10x2"
            },
            "job": {
                "job_type": "INSAR_GAMMA",
                "name": "satellite-research-" + digest,
                "job_parameters": {
                    "granule1": pair["master_id"],
                    "granule2": pair["slave_id"],
                    "include_look_vectors": True,
                    "include_inc_map": True,
                    "include_wrapped_phase": True,
                    "include_displacement_maps": True,
                    "apply_water_mask": True,
                    "looks": "10x2",
                    "phase_filter_parameter": 0.6
                }
            },
            "interpretation": "Line-of-sight surface deformation context only; not underground imaging, cavity detection or depth."
        })
    candidates.sort(key=lambda x: (x["reference_datetime"], x["pair_id"]))
    selected = candidates[:max_jobs]
    for item in candidates[max_jobs:]:
        rejected.append({"pair_id": item["pair_id"], "reason": "max_jobs_limit"})
    return {
        "method_version": "hyp3-insar-job-planner-v1",
        "status": "dry_run_plan_ready" if selected else "no_valid_hyp3_pairs",
        "provider": "ASF HyP3 Basic",
        "submission_performed": False,
        "authentication_performed": False,
        "credits_spent": 0,
        "selected_job_count": len(selected),
        "valid_candidate_count": len(candidates),
        "rejected_count": len(rejected),
        "target_observability": {
            "target_side_m": target_side_m,
            "hyP3_full_scene_pixel_spacing_m": PIXEL_SPACING_M,
            "hyP3_full_scene_effective_resolution_m": EFFECTIVE_RESOLUTION_M,
            "status": (
                "not_observable_at_target_scale"
                if target_side_m is not None and target_side_m < EFFECTIVE_RESOLUTION_M
                else "context_scale_only"
                if target_side_m is not None
                else "target_scale_not_assessed"
            ),
            "note": "HyP3 full-scene InSAR with 10x2 looks uses 40 m pixel spacing and 80 m output resolution. The output is not suitable for isolating a 1-10 m target."
        },
        "jobs": selected,
        "rejected_pairs": rejected,
        "submission_requirements": [
            "Explicit user approval is required before any HyP3 job is submitted.",
            "HyP3 requires NASA Earthdata Login authentication.",
            "HyP3 Basic jobs and their metadata are publicly visible to other HyP3 users; never include sensitive AOI information in job names.",
            "Check current monthly credit availability before submitting; no credits are reserved by this plan.",
            "Download and archive outputs promptly because most HyP3 Basic products expire after 14 days."
        ],
        "scientific_guardrails": [
            "A planned job is not an interferogram or a deformation measurement.",
            "InSAR measures line-of-sight surface displacement, not cavity geometry or depth.",
            "The 80 m effective resolution cannot resolve the project's 1-10 m target.",
            "A single pair cannot establish a reliable deformation time series; network redundancy and independent validation remain necessary."
        ]
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--target-side-m", type=float)
    parser.add_argument("--max-jobs", type=int, default=5)
    parser.add_argument("--output", default="hyp3-insar-job-plan.json")
    args = parser.parse_args()
    try:
        with open(args.input, encoding="utf-8") as handle:
            result = plan(json.load(handle), args.target_side_m, args.max_jobs)
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
        print(json.dumps({
            "status": result["status"],
            "selected_job_count": result["selected_job_count"],
            "submission_performed": False,
            "output": args.output
        }, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "invalid_input", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
