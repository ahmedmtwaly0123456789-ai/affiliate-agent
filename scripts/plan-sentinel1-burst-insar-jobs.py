#!/usr/bin/env python3
"""Create a non-submitting HyP3 Burst InSAR dry-run plan from ASF burst pairs."""
import argparse
import json
import math
import re
import sys

BURST_ID_RE = re.compile(r"^S1_\d+_IW[1-3]_\d{8}T\d{6}_(VV|HH)_[0-9A-F]{4}-BURST$", re.IGNORECASE)
LOOKS = {
    "20x4": {"effective_resolution_m": 160, "pixel_spacing_m": 80},
    "10x2": {"effective_resolution_m": 80, "pixel_spacing_m": 40},
    "5x1": {"effective_resolution_m": 40, "pixel_spacing_m": 20},
}


def plan(payload, target_side_m=None, max_jobs=1, looks="5x1"):
    if not isinstance(payload, dict) or not isinstance(payload.get("pairs"), list):
        raise ValueError("Input must contain a pairs array.")
    if isinstance(max_jobs, bool) or not isinstance(max_jobs, int) or not 1 <= max_jobs <= 10:
        raise ValueError("max_jobs must be an integer between 1 and 10.")
    if looks not in LOOKS:
        raise ValueError("looks must be one of 20x4, 10x2 or 5x1.")
    if target_side_m is not None:
        target_side_m = float(target_side_m)
        if not math.isfinite(target_side_m) or target_side_m <= 0:
            raise ValueError("target_side_m must be positive and finite.")
    valid, rejected = [], []
    for index, pair in enumerate(payload["pairs"]):
        if not isinstance(pair, dict):
            rejected.append({"index": index, "reason": "pair_not_object"})
            continue
        ref, sec = pair.get("reference_granule"), pair.get("secondary_granule")
        if not isinstance(ref, str) or not BURST_ID_RE.fullmatch(ref):
            rejected.append({"index": index, "reason": "invalid_reference_burst_id"})
            continue
        if not isinstance(sec, str) or not BURST_ID_RE.fullmatch(sec):
            rejected.append({"index": index, "reason": "invalid_secondary_burst_id"})
            continue
        ref_match, sec_match = BURST_ID_RE.fullmatch(ref), BURST_ID_RE.fullmatch(sec)
        if ref == sec or ref_match.group(1).upper() != sec_match.group(1).upper():
            rejected.append({"index": index, "reason": "identical_burst_or_polarization_mismatch"})
            continue
        if pair.get("full_burst_id") is None or not isinstance(pair.get("full_burst_id"), str):
            rejected.append({"index": index, "reason": "full_burst_id_missing"})
            continue
        if pair.get("polarization") not in ("VV", "HH"):
            rejected.append({"index": index, "reason": "co_polarization_missing"})
            continue
        if pair.get("flight_direction") not in ("ASCENDING", "DESCENDING"):
            rejected.append({"index": index, "reason": "orbit_direction_missing"})
            continue
        try:
            temporal_days = float(pair.get("temporal_baseline_days"))
        except (TypeError, ValueError):
            temporal_days = math.nan
        if not math.isfinite(temporal_days) or temporal_days <= 0:
            rejected.append({"index": index, "reason": "temporal_baseline_missing_or_invalid"})
            continue
        if pair["polarization"] != ref_match.group(1).upper():
            rejected.append({"index": index, "reason": "polarization_does_not_match_burst_ids"})
            continue
        valid.append(pair)
    valid.sort(key=lambda x: (float(x.get("temporal_baseline_days", 1e9)), x.get("reference_datetime", ""), x.get("pair_id", "")))
    selected = []
    for pair in valid[:max_jobs]:
        pair_id = pair.get("pair_id") or "burst-pair"
        selected.append({
            "pair_id": pair_id,
            "job_type": "INSAR_ISCE_BURST",
            "job_parameters": {
                "granules": [pair["reference_granule"], pair["secondary_granule"]],
                "looks": looks,
                "apply_water_mask": False
            },
            "name": "satellite-research-" + re.sub(r"[^A-Za-z0-9-]", "-", pair_id)[:40],
            "temporal_baseline_days": pair.get("temporal_baseline_days"),
            "full_burst_id": pair["full_burst_id"],
            "polarization": pair["polarization"],
            "flight_direction": pair["flight_direction"],
            "parent_slc_baseline_status": pair.get("parent_slc_baseline_status", "not_checked"),
            "parent_slc_baseline": pair.get("parent_slc_baseline"),
            "baseline_scope_note": "Parent-SLC baseline is screening metadata only; it is not burst-specific verification.",
            "perpendicular_baseline_verified": False,
            "submission_performed": False
        })
    effective = LOOKS[looks]["effective_resolution_m"]
    if target_side_m is None:
        observability = "target_scale_not_assessed"
    elif target_side_m < effective:
        observability = "not_observable_at_target_scale"
    else:
        observability = "context_scale_only_requires_independent_review"
    return {
        "method_version": "hyp3-burst-insar-dry-run-plan-v1",
        "status": "dry_run_plan_ready" if selected else "no_valid_burst_jobs",
        "provider": "ASF HyP3",
        "selected_job_count": len(selected),
        "valid_candidate_count": len(valid),
        "rejected_count": len(rejected),
        "jobs": selected,
        "submission_performed": False,
        "authentication_performed": False,
        "credits_spent": 0,
        "target_observability": {
            "target_side_m": target_side_m,
            "looks": looks,
            **LOOKS[looks],
            "status": observability,
            "note": "The 5x1 option has 20 m pixel spacing but 40 m effective resolution. Pixel spacing is not resolving power."
        },
        "submission_requirements": [
            "No job is submitted by this planner.",
            "HyP3 submission requires Earthdata authentication and explicit user approval.",
            "HyP3 Basic job metadata and names may be publicly visible; do not place sensitive AOI coordinates in job names.",
            "Check current credit availability and product retention before submission."
        ],
        "scientific_guardrails": [
            "A dry-run request is not a processed interferogram or deformation measurement.",
            "A 1-10 m target remains below the best documented 40 m effective resolution.",
            "InSAR measures line-of-sight surface displacement; it does not detect underground cavities, identify metals or estimate depth."
        ],
        "rejected_pairs": rejected
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--target-side-m", type=float)
    parser.add_argument("--max-jobs", type=int, default=1)
    parser.add_argument("--looks", choices=sorted(LOOKS), default="5x1")
    parser.add_argument("--output", default="sentinel1-burst-insar-job-plan.json")
    args = parser.parse_args()
    try:
        with open(args.input, encoding="utf-8") as handle:
            result = plan(json.load(handle), args.target_side_m, args.max_jobs, args.looks)
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
        print(json.dumps({"status": result["status"], "selected_job_count": result["selected_job_count"], "submission_performed": False, "output": args.output}))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "invalid_input", "error": str(exc)}, file=sys.stderr))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
