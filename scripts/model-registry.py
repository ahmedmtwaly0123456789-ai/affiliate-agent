#!/usr/bin/env python3
"""Register immutable research model metadata; never promotes a model automatically."""
import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import math

ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def resolve_inside(base, relative, required=True):
    candidate = Path(relative)
    if candidate.is_absolute():
        raise ValueError("registry_paths_must_be_relative")
    resolved = (base / candidate).resolve()
    try:
        resolved.relative_to(base.resolve())
    except ValueError:
        raise ValueError("registry_path_escapes_candidate_directory")
    if required and not resolved.is_file():
        raise ValueError("registry_file_missing:" + str(relative))
    return resolved


def validate_spec(spec, base):
    errors = []
    candidate_id = spec.get("candidate_id")
    if not isinstance(candidate_id, str) or not ID_PATTERN.fullmatch(candidate_id):
        raise ValueError("invalid_candidate_id")
    task = spec.get("task")
    if not isinstance(task, str) or not task.strip():
        raise ValueError("task_required")
    artifact = resolve_inside(base, spec.get("model_path", ""))
    data_kind = spec.get("training_data_kind")
    if data_kind not in {"real_satellite", "synthetic_only"}:
        raise ValueError("training_data_kind_must_be_explicit")
    if spec.get("synthetic_data") is True and data_kind != "synthetic_only":
        raise ValueError("synthetic_data_cannot_be_declared_real_satellite")
    groups = {}
    for split in ("train_groups", "validation_groups", "test_groups"):
        values = spec.get(split)
        if not isinstance(values, list) or not values or not all(isinstance(x, str) and x.strip() for x in values):
            raise ValueError(split + "_must_be_non_empty_string_list")
        if len(values) != len(set(values)):
            raise ValueError("duplicate_group_in_" + split)
        groups[split] = set(values)
    if groups["train_groups"] & groups["validation_groups"]:
        errors.append("train_validation_group_overlap")
    if groups["train_groups"] & groups["test_groups"]:
        errors.append("train_test_group_overlap")
    if groups["validation_groups"] & groups["test_groups"]:
        errors.append("validation_test_group_overlap")
    metrics = spec.get("metrics")
    if not isinstance(metrics, dict) or not metrics:
        errors.append("metrics_required")
    else:
        for name, value in metrics.items():
            if not isinstance(name, str) or not name.strip() or not isinstance(value, (int, float)) or not math.isfinite(value):
                errors.append("invalid_metric:" + str(name))
    evidence = spec.get("evidence", {})
    if not isinstance(evidence, dict):
        evidence = {}
    if data_kind == "synthetic_only":
        status = "synthetic_benchmark_only_not_real_world_evidence"
    elif task == "masked_reconstruction_representation_only":
        status = "representation_only_not_a_detector"
    else:
        required_flags = (
            "independent_real_labels",
            "geographic_holdout",
            "temporal_holdout",
            "sim_to_real_gap_assessed",
            "uncertainty_calibration_reviewed",
        )
        for flag in required_flags:
            if evidence.get(flag) is not True:
                errors.append("missing_evidence:" + flag)
        if not str(evidence.get("label_provenance", "")).strip():
            errors.append("missing_evidence:label_provenance")
        if len(groups["test_groups"]) < 3:
            errors.append("at_least_three_independent_test_groups_required")
        for report_key in ("calibration_report_path", "uncertainty_report_path"):
            try:
                resolve_inside(base, evidence.get(report_key, ""))
            except ValueError as exc:
                errors.append("missing_evidence:" + report_key + ":" + str(exc))
        status = "blocked_missing_evidence" if errors else "research_candidate_requires_human_scientific_review"
    return artifact, status, errors, groups


def register(spec_path, registry_root):
    spec_file = Path(spec_path).resolve()
    if not spec_file.is_file():
        raise ValueError("candidate_spec_missing")
    base = spec_file.parent
    spec = json.loads(spec_file.read_text(encoding="utf-8"))
    artifact, status, errors, groups = validate_spec(spec, base)
    registry_root = Path(registry_root).resolve()
    candidate_id = spec["candidate_id"]
    destination = registry_root / candidate_id
    if destination.exists():
        raise ValueError("candidate_id_already_registered")
    record = {
        "schema_version": "1.0",
        "candidate_id": candidate_id,
        "registered_at_utc": datetime.now(timezone.utc).isoformat(),
        "task": spec["task"],
        "training_data_kind": spec["training_data_kind"],
        "synthetic_data": spec.get("synthetic_data") is True,
        "model_artifact_name": artifact.name,
        "model_artifact_sha256": sha256(artifact),
        "model_artifact_size_bytes": artifact.stat().st_size,
        "train_group_count": len(groups["train_groups"]),
        "validation_group_count": len(groups["validation_groups"]),
        "test_group_count": len(groups["test_groups"]),
        "metrics": spec.get("metrics", {}),
        "evidence": spec.get("evidence", {}),
        "status": status,
        "blocking_reasons": errors,
        "automatic_promotion": False,
        "production_enabled": False,
        "scientific_notice": (
            "Registration records provenance and evaluation metadata only. It does not validate "
            "the scientific truth of labels or prove underground detection or depth capability."
        ),
    }
    destination.mkdir(parents=True, exist_ok=False)
    (destination / "candidate-record.json").write_text(
        json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return {"status": status, "candidate_id": candidate_id,
            "automatic_promotion": False, "registry_record": str(destination / "candidate-record.json"),
            "blocking_reasons": errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--registry", default="models/registry")
    args = parser.parse_args()
    try:
        print(json.dumps(register(args.spec, args.registry), ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "not_registered", "error_type": type(exc).__name__,
                          "error": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
