#!/usr/bin/env python3
"""Fail-closed review of recurring surface anomalies; never infer underground targets."""
import argparse
import json
import sys

REVIEWABLE = "surface_anomaly_reviewable_not_subsurface_detection"
BLOCKED = "blocked_insufficient_or_confounded_surface_evidence"
EXPECTED_CONFOUNDERS = {"building_geometry", "layover", "radar_shadow", "double_bounce", "vegetation_or_phenology", "surface_moisture_or_water", "construction_or_demolition", "road_or_traffic_activity", "atmospheric_or_radiometric_effect", "co_registration_error", "illumination_or_view_geometry", "topographic_effect"}
LEDGER_FAMILY_BY_TEMPORAL_FAMILY = {"optical": "sentinel-2", "radar": "sentinel-1"}


def review_candidates(evidence_report, temporal_report, candidates):
    if not isinstance(evidence_report, dict) or evidence_report.get("status") != "multisensor_metadata_alignment_only":
        raise ValueError("A valid multisensor metadata-alignment report is required.")
    if not isinstance(temporal_report, dict) or temporal_report.get("status") not in {
        "descriptive_multi_temporal_surface_screen", "not_observable"
    }:
        raise ValueError("A valid temporal surface-screen report is required.")
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("At least one explicitly supplied surface-anomaly candidate is required.")

    evidence = evidence_report.get("evidence")
    if not isinstance(evidence, list):
        raise ValueError("Evidence report must contain an evidence list.")
    by_id = {item.get("evidence_id"): item for item in evidence if isinstance(item, dict)}
    if len(by_id) != len(evidence) or None in by_id:
        raise ValueError("Evidence IDs must be present and unique.")

    indicator_rows = temporal_report.get("indicator_assessments")
    if not isinstance(indicator_rows, list):
        raise ValueError("Temporal report must contain indicator_assessments.")
    indicators = {(row.get("sensor_family"), row.get("indicator")): row
                  for row in indicator_rows if isinstance(row, dict)}
    if len(indicators) != len(indicator_rows):
        raise ValueError("Temporal indicator identities must be valid and unique.")

    seen = set()
    results = []
    for candidate in candidates:
        if not isinstance(candidate, dict):
            raise ValueError("Each candidate must be an object.")
        candidate_id = candidate.get("candidate_id")
        if not isinstance(candidate_id, str) or not candidate_id.strip() or candidate_id in seen:
            raise ValueError("Each candidate requires a unique non-empty candidate_id.")
        seen.add(candidate_id)
        family, indicator = candidate.get("sensor_family"), candidate.get("indicator")
        if not isinstance(family, str) or not isinstance(indicator, str):
            raise ValueError(f"{candidate_id}: sensor_family and indicator are required.")
        row = indicators.get((family, indicator))
        reasons = []
        expected_ledger_family = LEDGER_FAMILY_BY_TEMPORAL_FAMILY.get(family)
        if expected_ledger_family is None:
            reasons.append("unsupported_temporal_sensor_family:" + family)
        if row is None:
            reasons.append("indicator_not_present_in_temporal_report")
        elif row.get("assessment_status") != "assessable":
            reasons.append("indicator_not_observable_or_not_assessable")
        elif row.get("recurrent_surface_contrast") is not True:
            reasons.append("recurring_surface_contrast_not_established")

        ids = candidate.get("evidence_ids")
        if not isinstance(ids, list) or not ids or any(not isinstance(x, str) or not x.strip() for x in ids):
            raise ValueError(f"{candidate_id}: evidence_ids must be a non-empty list of strings.")
        if len(set(ids)) != len(ids):
            raise ValueError(f"{candidate_id}: evidence_ids must be unique.")
        linked = []
        for evidence_id in ids:
            item = by_id.get(evidence_id)
            if item is None:
                reasons.append("unknown_evidence_id:" + evidence_id)
                continue
            linked.append(item)
            if expected_ledger_family and item.get("sensor_family") != expected_ledger_family:
                reasons.append("candidate_sensor_family_mismatch:" + evidence_id)
            if item.get("target_observability_screen") != "geometric_support_only_not_detection":
                reasons.append("target_sampling_or_effective_resolution_gate_failed:" + evidence_id)
            audit = item.get("surface_confounders")
            if not isinstance(audit, dict):
                reasons.append("surface_confounder_audit_missing:" + evidence_id)
                continue
            factors = audit.get("factors")
            if not isinstance(factors, dict):
                reasons.append("surface_confounder_factors_missing:" + evidence_id)
                continue
            if set(factors) != EXPECTED_CONFOUNDERS:
                reasons.append("surface_confounder_factor_set_incomplete_or_invalid:" + evidence_id)
                continue
            if not isinstance(audit.get("assessment_id"), str) or not audit["assessment_id"].strip():
                reasons.append("surface_confounder_assessment_id_missing:" + evidence_id)
            for factor, detail in factors.items():
                status = detail.get("status") if isinstance(detail, dict) else None
                if status != "ruled_out_with_evidence":
                    reasons.append(f"unresolved_surface_confounder:{evidence_id}:{factor}:{status or 'missing'}")
                else:
                    primary = set(detail.get("evidence_ids", []))
                    validation = set(detail.get("validation_evidence_ids", []))
                    if not primary or not validation or primary & validation:
                        reasons.append(f"invalid_confounder_validation_links:{evidence_id}:{factor}")
                    if any(ref not in by_id for ref in primary | validation):
                        reasons.append(f"unresolved_confounder_evidence_reference:{evidence_id}:{factor}")

        dependency_groups = sorted({item.get("dependency_group") for item in linked if item.get("dependency_group")})
        status = REVIEWABLE if not reasons else BLOCKED
        results.append({
            "candidate_id": candidate_id,
            "sensor_family": family,
            "indicator": indicator,
            "evidence_ids": ids,
            "dependency_groups": dependency_groups,
            "status": status,
            "blocking_reasons": sorted(set(reasons)),
            "interpretation": (
                "A recurring surface contrast passed the configured metadata, sampling and confounder-review gates. "
                "This is not evidence of a cavity or metal, does not establish a subsurface cause, and provides no depth or size estimate."
                if status == REVIEWABLE else
                "Insufficient or confounded surface evidence. Do not promote or interpret this item as a subsurface target."
            ),
        })

    return {
        "method_version": "surface-anomaly-review-gates-v1",
        "status": "surface_review_completed",
        "candidate_count": len(results),
        "reviewable_surface_anomaly_count": sum(x["status"] == REVIEWABLE for x in results),
        "blocked_candidate_count": sum(x["status"] == BLOCKED for x in results),
        "results": results,
        "scientific_guardrails": [
            "This layer reviews only explicitly supplied recurring surface contrasts.",
            "Native/effective resolution and target sampling gates are not weakened by resampling or pixel spacing.",
            "All unresolved or unassessed confounders block reviewability.",
            "Dependency groups expose possible evidence dependence; they are not an independence test.",
            "No sensor fusion, anomaly score, cavity/metal probability, depth, size or underground geometry is calculated.",
            "A reviewable surface anomaly is a research lead only and requires independent, geographically held-out ground truth for subsurface validation.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="JSON containing evidence_report, temporal_report and candidates.")
    parser.add_argument("--output", default="-")
    args = parser.parse_args()
    try:
        with open(args.input, encoding="utf-8") as handle:
            payload = json.load(handle)
        result = review_candidates(payload["evidence_report"], payload["temporal_report"], payload["candidates"])
        rendered = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        if args.output == "-":
            print(rendered)
        else:
            with open(args.output, "w", encoding="utf-8") as handle:
                handle.write(rendered + "\\n")
        return 0
    except Exception as exc:
        print(json.dumps({"status": "invalid_surface_anomaly_review", "error_type": type(exc).__name__,
                          "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
