#!/usr/bin/env python3
"""Validate provenance, labels and split isolation in a learning JSONL manifest."""
import argparse, datetime as dt, json, math
from pathlib import Path
from urllib.parse import urlparse

SPLITS = {"train", "validation", "test"}
MODALITIES = {"sentinel1_slc", "sentinel1_grd", "sentinel2", "hls", "dem", "derived"}
LABEL_TYPES = {"none", "synthetic", "independent_observation", "expert_annotation"}


def validate_record(row, base_dir):
    errors = []
    if not isinstance(row, dict):
        return ["record_not_object"]
    for key in ("sample_id", "split_group", "modality", "acquisition_date", "asset_path", "source"):
        if not isinstance(row.get(key), str) or not row[key].strip():
            errors.append("missing_or_invalid_" + key)
    if row.get("modality") not in MODALITIES:
        errors.append("unsupported_modality")
    try:
        dt.date.fromisoformat(row.get("acquisition_date", ""))
    except (TypeError, ValueError):
        errors.append("invalid_acquisition_date")
    source = row.get("source")
    if isinstance(source, str) and source:
        parsed = urlparse(source)
        if parsed.scheme not in {"https", "http"} and not source.startswith(("NASA:", "ESA:", "ASF:", "USGS:", "LOCAL:")):
            errors.append("source_must_be_url_or_declared_provider")
    label = row.get("label", {})
    if not isinstance(label, dict):
        errors.append("label_must_be_object")
        label = {}
    kind = label.get("type", "none")
    if kind not in LABEL_TYPES:
        errors.append("invalid_label_type")
    if kind in {"independent_observation", "expert_annotation", "synthetic"} and not str(label.get("provenance", "")).strip():
        errors.append("label_provenance_required")
    if kind == "synthetic" and label.get("real_world_ground_truth") is True:
        errors.append("synthetic_data_cannot_claim_real_world_ground_truth")
    if kind == "independent_observation" and label.get("independent_validation") is not True:
        errors.append("independent_label_requires_independent_validation_flag")
    if row.get("split") is not None and row["split"] not in SPLITS:
        errors.append("invalid_split")
    if row.get("asset_path"):
        asset = Path(row["asset_path"])
        if not asset.is_absolute():
            asset = base_dir / asset
        if not asset.exists():
            errors.append("asset_file_missing")
    quality = row.get("quality")
    if quality is not None:
        if not isinstance(quality, dict):
            errors.append("quality_must_be_object")
        else:
            for key, value in quality.items():
                if isinstance(value, (int, float)) and not math.isfinite(value):
                    errors.append("non_finite_quality_" + key)
    return errors


def validate_manifest(path):
    path = Path(path)
    if not path.exists():
        return {"status": "manifest_missing", "record_count": 0, "issues": [{"line": 0, "errors": ["manifest_file_missing"]}]}
    records, issues = [], []
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        try:
            row = json.loads(raw)
        except json.JSONDecodeError as exc:
            issues.append({"line": number, "errors": ["invalid_json:" + exc.msg]})
            continue
        errors = validate_record(row, path.parent)
        if errors:
            issues.append({"line": number, "errors": errors})
        else:
            records.append(row)
    groups = {}
    for row in records:
        if row.get("split"):
            groups.setdefault(row["split_group"], set()).add(row["split"])
    for group, splits in groups.items():
        if len(splits) > 1:
            issues.append({"line": 0, "errors": ["group_leakage:" + group]})
    kinds = sorted(LABEL_TYPES)
    return {"status": "valid" if not issues else "invalid", "record_count": len(records),
            "independent_group_count": len({r["split_group"] for r in records}),
            "label_type_counts": {k: sum(r.get("label", {}).get("type", "none") == k for r in records) for k in kinds},
            "issues": issues}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--manifest", required=True)
    p.add_argument("--output", default="learning-dataset-validation.json")
    a = p.parse_args()
    result = validate_manifest(a.manifest)
    Path(a.output).write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "record_count": result["record_count"], "issue_count": len(result["issues"])}))
    return 0 if result["status"] == "valid" else 2


if __name__ == "__main__":
    raise SystemExit(main())
