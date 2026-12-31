#!/usr/bin/env python3
"""Build a traceable multimodal satellite surface-evidence ledger.

Consumes normalized outputs from the existing optical, SAR, temporal and
foundation-model feature workflows. It does not process raw imagery, infer
subsurface geometry, or produce cavity probabilities/depths.
"""
import argparse
import json
import math
import sys
from collections import defaultdict
from datetime import datetime


ALLOWED_FAMILIES = {"optical", "sar_backscatter", "insar_deformation"}
REQUIRED_OBSERVATION_FIELDS = (
    "sensor", "indicator", "acquired_at", "target_side_m",
    "effective_resolution_m", "registration_error_m",
    "registration_tolerance_m", "processing_consistent",
    "radiometric_consistent", "quality_status", "uncertainty_bounded",
)


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_timestamp(value):
    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.tzinfo is not None
    except ValueError:
        return False


def validate_observation(item):
    missing = [key for key in REQUIRED_OBSERVATION_FIELDS if key not in item]
    if missing:
        return False, "missing_fields:" + ",".join(missing)
    if not validate_timestamp(item["acquired_at"]):
        return False, "invalid_timezone_aware_acquisition_time"
    if not finite(item["target_side_m"]) or item["target_side_m"] <= 0:
        return False, "invalid_target_side_m"
    if not isinstance(item["effective_resolution_m"], (int, float, list, tuple, dict)):
        return False, "missing_native_effective_resolution"
    if item["quality_status"] not in ("adequate", "marginal", "poor", "unknown"):
        return False, "invalid_quality_status"
    if item["processing_consistent"] is not True or item["radiometric_consistent"] is not True:
        return False, "processing_or_radiometry_not_verified"
    if item["uncertainty_bounded"] is not True:
        return False, "uncertainty_not_bounded"
    return True, None


def summarize_temporal(temporal):
    if temporal is None:
        return {"status": "not_provided", "recurring_indicators": [], "note": "No temporal assessment supplied."}
    if not isinstance(temporal, dict):
        return {"status": "invalid_input", "recurring_indicators": [], "note": "Temporal assessment must be a JSON object."}
    recurring = temporal.get("recurring_surface_contrasts", [])
    if not isinstance(recurring, list):
        recurring = []
    # Preserve the upstream status; never reinterpret recurrence as subsurface evidence.
    return {
        "status": temporal.get("status", "unknown"),
        "period_count": temporal.get("period_count"),
        "assessable_indicator_count": temporal.get("assessable_indicator_count"),
        "not_observable_indicator_count": temporal.get("not_observable_indicator_count"),
        "recurring_indicators": recurring,
        "interpretation": "Temporal recurrence describes repeated surface contrast only; it is not a cavity label or independent sensor."
    }


def summarize_deep_learning(model):
    if model is None:
        return {"status": "not_provided"}
    if not isinstance(model, dict):
        return {"status": "invalid_input", "reason": "model_metadata_must_be_object"}
    role = model.get("model_role")
    output_type = model.get("output_type")
    if role != "feature_extractor" or output_type not in ("embedding", "feature_map"):
        return {
            "status": "rejected",
            "reason": "Only documented feature-extractor embeddings/feature maps are accepted; unvalidated class predictions and probabilities are not fusion evidence."
        }
    required = ("model_id", "checkpoint_id", "input_sensor", "pretraining_domain")
    missing = [key for key in required if not model.get(key)]
    if missing:
        return {"status": "insufficient_metadata", "missing_fields": missing}
    return {
        "status": "representation_only",
        "model_id": model["model_id"],
        "checkpoint_id": model["checkpoint_id"],
        "input_sensor": model["input_sensor"],
        "pretraining_domain": model["pretraining_domain"],
        "validation_domain": model.get("validation_domain"),
        "validation_status": model.get("validation_status", "not_independently_validated_for_project_target"),
        "interpretation": "Embeddings are contextual representations, not cavity detections. Pretraining on Earth observation imagery does not validate this target."
    }


def build_ledger(payload):
    if not isinstance(payload, dict):
        raise ValueError("Input must be a JSON object.")
    observations = payload.get("observations", [])
    if not isinstance(observations, list):
        raise ValueError("observations must be an array.")

    families = defaultdict(list)
    rejected = []
    for index, item in enumerate(observations):
        if not isinstance(item, dict):
            rejected.append({"index": index, "reason": "observation_not_object"})
            continue
        family = item.get("family")
        if family not in ALLOWED_FAMILIES:
            rejected.append({"index": index, "reason": "unsupported_or_missing_family"})
            continue
        ok, reason = validate_observation(item)
        if not ok:
            rejected.append({"index": index, "family": family, "sensor": item.get("sensor"), "indicator": item.get("indicator"), "reason": reason})
            continue
        families[family].append({
            "sensor": item["sensor"],
            "indicator": item["indicator"],
            "acquired_at": item["acquired_at"],
            "target_side_m": item["target_side_m"],
            "effective_resolution_m": item["effective_resolution_m"],
            "pixel_spacing_m": item.get("pixel_spacing_m"),
            "quality_status": item["quality_status"],
            "uncertainty_bounded": item["uncertainty_bounded"],
            "comparison_key": item.get("comparison_key"),
            "normalized_signal": item.get("normalized_signal"),
            "source_product": item.get("source_product"),
            "source_uri": item.get("source_uri"),
            "registration_error_m": item["registration_error_m"],
            "registration_tolerance_m": item["registration_tolerance_m"],
            "processing_consistent": item["processing_consistent"],
            "radiometric_consistent": item["radiometric_consistent"],
        })

    family_summary = {}
    for family in sorted(ALLOWED_FAMILIES):
        items = families[family]
        family_summary[family] = {
            "status": "evidence_available" if items else "not_available",
            "observation_count": len(items),
            "indicators": sorted({x["indicator"] for x in items}),
            "sensors": sorted({x["sensor"] for x in items}),
            "observations": items,
            "independence_rule": "Indicators within this sensor family are correlated/contextual and are counted as one evidence family, not independent votes."
        }

    temporal = summarize_temporal(payload.get("temporal_assessment"))
    deep = summarize_deep_learning(payload.get("deep_learning"))
    available_families = [name for name, info in family_summary.items() if info["observation_count"]]
    if len(available_families) >= 2:
        integration_status = "multi_family_surface_evidence_available"
    elif len(available_families) == 1:
        integration_status = "single_family_surface_evidence"
    else:
        integration_status = "insufficient_satellite_evidence"

    return {
        "method_version": "multimodal-satellite-evidence-ledger-v1",
        "aoi": payload.get("aoi"),
        "scope": "Satellite-only surface and surface-deformation evidence; no underground imaging or depth estimation.",
        "integration_status": integration_status,
        "evidence_family_count": len(available_families),
        "evidence_families": family_summary,
        "temporal_assessment": temporal,
        "deep_learning": deep,
        "rejected_observations": rejected,
        "fusion_policy": {
            "numeric_fusion_score": None,
            "cavity_probability": None,
            "depth_estimate_m": None,
            "rules": [
                "Do not combine NDVI/NDWI/NDBI/BSI as independent votes; they are related optical features.",
                "Keep SAR backscatter and InSAR surface displacement separate: they measure different physical observables.",
                "Temporal recurrence is metadata about repeated observations, not an independent sensor family.",
                "Foundation-model embeddings are contextual representations only unless a separately validated target-specific model exists.",
                "Only compare two observations when they share a physically justified comparison_key and pass the dedicated comparability gates.",
                "Missing resolution, acquisition, registration, processing, quality, or uncertainty metadata must remain visible as a rejection, not be imputed."
            ]
        },
        "scientific_guardrails": [
            "A surface anomaly is not proof of an underground cavity.",
            "Satellite-only data do not directly measure cavity depth at 20-25 m.",
            "A 10 m target may be sub-pixel for Sentinel-2 10 m bands and is below the native effective resolution of Sentinel-1 IW GRD.",
            "Resampling or adding more indices does not create new spatial information.",
            "No AOI, raster, or ground-truth dataset was acquired or inferred by this ledger."
        ],
        "required_validation": "Evaluate independently labelled positive and negative sites with geographic and temporal holdouts before any performance claim."
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Normalized JSON evidence package.")
    parser.add_argument("--output", default="-")
    args = parser.parse_args()
    try:
        with open(args.input, encoding="utf-8") as handle:
            payload = json.load(handle)
        result = build_ledger(payload)
        rendered = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        if args.output == "-":
            print(rendered)
        else:
            with open(args.output, "w", encoding="utf-8") as handle:
                handle.write(rendered + "\n")
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
