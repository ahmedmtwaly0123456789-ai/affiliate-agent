#!/usr/bin/env python3
"""Evidence-linked review gates for surface anomalies; never a buried-target detector."""
import argparse
import json
import sys

REQUIRED_SAMPLE_PIXELS = 9
ALLOWED_OBSERVABILITY = {"geometric_support_only_not_detection"}


def _nonempty_ids(value, field):
    if not isinstance(value, list) or not value or any(
        not isinstance(item, str) or not item.strip() for item in value
    ):
        raise ValueError(field + " must be a non-empty list of evidence IDs.")
    if len(set(value)) != len(value):
        raise ValueError(field + " must contain unique evidence IDs.")
    return value


def review_candidate(candidate, evidence_by_id):
    if not isinstance(candidate, dict):
        raise ValueError("Each candidate must be an object.")
    candidate_id = candidate.get("candidate_id")
    if not isinstance(candidate_id, str) or not candidate_id.strip():
        raise ValueError("candidate_id is required.")
    linked = _nonempty_ids(candidate.get("evidence_ids"), "evidence_ids")
    unknown = set(linked) - set(evidence_by_id)
    if unknown:
        raise ValueError("Unknown candidate evidence IDs: " + ", ".join(sorted(unknown)))

    supporting = candidate.get("supporting_evidence_ids", [])
    contradicting = candidate.get("contradicting_evidence_ids", [])
    for values, field in ((supporting, "supporting_evidence_ids"),
                          (contradicting, "contradicting_evidence_ids")):
        if not isinstance(values, list) or any(not isinstance(v, str) or not v.strip() for v in values):
            raise ValueError(field + " must be a list of non-empty evidence IDs.")
        if len(set(values)) != len(values):
            raise ValueError(field + " must contain unique evidence IDs.")
        if not set(values).issubset(set(linked)):
            raise ValueError(field + " must be a subset of evidence_ids.")
    if set(supporting) & set(contradicting):
        raise ValueError("Supporting and contradicting evidence IDs must be disjoint.")

    blockers = []
    for evidence_id in linked:
        item = evidence_by_id[evidence_id]
        screen = item.get("target_observability_screen")
        if screen not in ALLOWED_OBSERVABILITY:
            blockers.append("evidence " + evidence_id + " fails target-scale effective-resolution screen: " + str(screen))

    sampling = candidate.get("sampling_assessment")
    if not isinstance(sampling, dict):
        blockers.append("missing_sampling_assessment")
    else:
        try:
            sample_ids = _nonempty_ids(sampling.get("evidence_ids"), "sampling_assessment.evidence_ids")
            if not set(sample_ids).issubset(set(linked)):
                blockers.append("sampling evidence is not included in candidate evidence_ids")
            count = sampling.get("valid_target_pixel_count")
            if isinstance(count, bool) or not isinstance(count, int) or count < REQUIRED_SAMPLE_PIXELS:
                blockers.append("valid target pixel count is below the strict minimum of 9 or is missing")
            if not isinstance(sampling.get("method"), str) or not sampling["method"].strip():
                blockers.append("sampling method is not documented")
        except ValueError as exc:
            blockers.append(str(exc))

    temporal = candidate.get("temporal_assessment")
    if not isinstance(temporal, dict):
        blockers.append("missing_temporal_assessment")
    else:
        try:
            temporal_ids = _nonempty_ids(temporal.get("evidence_ids"), "temporal_assessment.evidence_ids")
            if not set(temporal_ids).issubset(set(linked)):
                blockers.append("temporal evidence is not included in candidate evidence_ids")
            dates = set()
            for evidence_id in temporal_ids:
                stamp = evidence_by_id[evidence_id].get("acquisition_time")
                if not stamp:
                    blockers.append("temporal evidence " + evidence_id + " has no acquisition timestamp")
                else:
                    dates.add(stamp)
            if len(dates) < 2:
                blockers.append("fewer than two distinct acquisition timestamps are documented")
            if not isinstance(temporal.get("method"), str) or not temporal["method"].strip():
                blockers.append("temporal assessment method is not documented")
        except (ValueError, KeyError) as exc:
            blockers.append(str(exc))

    assessments = []
    for evidence_id in linked:
        audit = evidence_by_id[evidence_id].get("surface_confounders")
        if audit is None:
            blockers.append("evidence " + evidence_id + " has no surface-confounder audit")
            continue
        assessments.append(audit.get("assessment_id"))
        for factor, detail in audit.get("factors", {}).items():
            status = detail.get("status")
            if status != "ruled_out_with_evidence":
                blockers.append("surface confounder " + factor + " remains " + str(status)
                                + " in evidence " + evidence_id)
            validation_ids = detail.get("validation_evidence_ids", [])
            if not validation_ids or not set(validation_ids).issubset(set(evidence_by_id)):
                blockers.append("surface confounder " + factor + " lacks resolvable validation evidence")
    if not assessments:
        blockers.append("no linked surface-confounder assessment is available")

    status = "blocked_insufficient_or_confounded_evidence"
    if not blockers:
        status = "eligible_for_human_review_only"
    return {
        "candidate_id": candidate_id,
        "status": status,
        "evidence_ids": linked,
        "supporting_evidence_ids": supporting,
        "contradicting_evidence_ids": contradicting,
        "surface_confounder_assessment_ids": sorted(set(x for x in assessments if x)),
        "blockers": sorted(set(blockers)),
        "interpretation": (
            "Review eligibility only. This is not a detection, a subsurface attribution, "
            "a cavity/metal classification, a probability, or a depth estimate."
        ),
    }


def build_review(ledger_report, candidates):
    if not isinstance(ledger_report, dict) or not isinstance(ledger_report.get("evidence"), list):
        raise ValueError("ledger_report must contain an evidence array.")
    evidence = ledger_report["evidence"]
    evidence_by_id = {}
    for item in evidence:
        if not isinstance(item, dict) or not isinstance(item.get("evidence_id"), str):
            raise ValueError("Every ledger evidence item must have an evidence_id.")
        evidence_id = item["evidence_id"]
        if evidence_id in evidence_by_id:
            raise ValueError("Duplicate evidence ID in ledger report: " + evidence_id)
        evidence_by_id[evidence_id] = item
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("At least one candidate review item is required.")
    reviewed = [review_candidate(item, evidence_by_id) for item in candidates]
    ids = [item["candidate_id"] for item in reviewed]
    if len(ids) != len(set(ids)):
        raise ValueError("Candidate IDs must be unique.")
    return {
        "status": "surface_anomaly_review_gate_only",
        "candidate_count": len(reviewed),
        "eligible_for_human_review_count": sum(x["status"] == "eligible_for_human_review_only" for x in reviewed),
        "blocked_count": sum(x["status"] != "eligible_for_human_review_only" for x in reviewed),
        "candidates": reviewed,
        "prohibited_outputs": ["detection_probability", "cavity_or_metal_label", "depth_estimate", "sensor_fusion_score"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="JSON with ledger_report and candidates")
    parser.add_argument("--output", default="-")
    args = parser.parse_args()
    try:
        with open(args.input, encoding="utf-8") as handle:
            payload = json.load(handle)
        result = build_review(payload["ledger_report"], payload["candidates"])
        rendered = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        if args.output == "-":
            print(rendered)
        else:
            with open(args.output, "w", encoding="utf-8") as handle:
                handle.write(rendered + "\\n")
        return 0
    except Exception as exc:
        print(json.dumps({"status": "invalid_candidate_review", "error_type": type(exc).__name__,
                          "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
