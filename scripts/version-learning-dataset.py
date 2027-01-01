#!/usr/bin/env python3
"""Validate and freeze a learning manifest as a content-addressed dataset release."""
import argparse
import hashlib
import importlib.util
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
VALIDATOR_PATH = ROOT / "scripts/validate-learning-dataset.py"
SPEC = importlib.util.spec_from_file_location("learning_dataset_validator", VALIDATOR_PATH)
VALIDATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VALIDATOR)


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def resolve_inside(base, relative, required=True):
    candidate = Path(relative)
    if candidate.is_absolute():
        raise ValueError("dataset_asset_path_must_be_relative")
    resolved = (base / candidate).resolve()
    try:
        resolved.relative_to(base.resolve())
    except ValueError:
        raise ValueError("dataset_asset_path_escapes_manifest_directory")
    if required and not resolved.is_file():
        raise ValueError("dataset_asset_file_missing:" + str(relative))
    return resolved


def inspect_npz(path, row):
    with np.load(path, allow_pickle=False) as data:
        if "x" not in data.files or "valid_mask" not in data.files:
            raise ValueError("npz_requires_x_and_valid_mask:" + row["sample_id"])
        x = data["x"]
        mask = data["valid_mask"]
        if x.ndim != 4:
            raise ValueError("tensor_must_have_TCHW_shape:" + row["sample_id"])
        if mask.shape != (x.shape[0], x.shape[2], x.shape[3]):
            raise ValueError("valid_mask_shape_mismatch:" + row["sample_id"])
        if not np.issubdtype(x.dtype, np.number) or not np.all(np.isfinite(x)):
            raise ValueError("tensor_must_be_finite_numeric:" + row["sample_id"])
        if mask.dtype != np.bool_:
            raise ValueError("valid_mask_must_be_boolean:" + row["sample_id"])
        if not mask.any():
            raise ValueError("sample_has_no_valid_pixels:" + row["sample_id"])
        return {
            "tensor_shape": list(x.shape),
            "tensor_dtype": str(x.dtype),
            "valid_mask_dtype": str(mask.dtype),
            "valid_pixel_count": int(mask.sum()),
        }


def freeze(manifest_path, output_root, version):
    manifest = Path(manifest_path).resolve()
    if not manifest.is_file():
        raise ValueError("manifest_file_missing")
    base = manifest.parent
    validation = VALIDATOR.validate_manifest(manifest)
    if validation["status"] != "valid":
        raise ValueError("manifest_validation_failed:" + json.dumps(validation["issues"], ensure_ascii=False))
    rows = [json.loads(line) for line in manifest.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        raise ValueError("empty_dataset_manifest")
    ids = [row["sample_id"] for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate_sample_id")
    output_root = Path(output_root).resolve()
    release = output_root / version
    if release.exists():
        raise ValueError("dataset_release_already_exists")
    output_root.mkdir(parents=True, exist_ok=True)

    frozen_rows = []
    asset_records = []
    group_splits = {}
    for row in rows:
        item = dict(row)
        asset = resolve_inside(base, row["asset_path"])
        asset_info = inspect_npz(asset, row)
        item["asset_origin_path"] = str(asset)
        item["asset_sha256"] = sha256(asset)
        item["asset_size_bytes"] = asset.stat().st_size
        item["tensor_metadata"] = asset_info
        metadata_rel = row.get("metadata_path")
        if metadata_rel:
            metadata = resolve_inside(base, metadata_rel)
            parsed = json.loads(metadata.read_text(encoding="utf-8"))
            if parsed.get("sample_id") != row["sample_id"]:
                raise ValueError("metadata_sample_id_mismatch:" + row["sample_id"])
            item["metadata_origin_path"] = str(metadata)
            item["metadata_sha256"] = sha256(metadata)
        frozen_rows.append(item)
        asset_records.append({
            "sample_id": row["sample_id"],
            "asset_sha256": item["asset_sha256"],
            "metadata_sha256": item.get("metadata_sha256"),
        })
        if row.get("split"):
            group_splits.setdefault(row["split_group"], set()).add(row["split"])
    if any(len(splits) != 1 for splits in group_splits.values()):
        raise ValueError("split_group_leakage")
    manifest_payload = "".join(
        json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in frozen_rows
    )
    manifest_hash = hashlib.sha256(manifest_payload.encode("utf-8")).hexdigest()
    release.mkdir(parents=False, exist_ok=False)
    frozen_manifest = release / "dataset-manifest.jsonl"
    frozen_manifest.write_text(manifest_payload, encoding="utf-8")
    summary = {
        "schema_version": "1.0",
        "dataset_version": version,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_manifest": str(manifest),
        "source_manifest_directory": str(base),
        "source_manifest_sha256": sha256(manifest),
        "frozen_manifest_sha256": manifest_hash,
        "sample_count": len(rows),
        "independent_group_count": len({row["split_group"] for row in rows}),
        "modality_counts": dict(Counter(row["modality"] for row in rows)),
        "label_type_counts": validation["label_type_counts"],
        "split_counts": dict(Counter(row.get("split", "unassigned") for row in rows)),
        "split_group_count": len(group_splits),
        "assets": asset_records,
        "scientific_scope": "Immutable input dataset release; no underground detection or depth inference.",
    }
    (release / "dataset-version.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return {
        "status": "dataset_version_created",
        "dataset_version": version,
        "sample_count": len(rows),
        "frozen_manifest_sha256": manifest_hash,
        "release_directory": str(release),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output-root", default="data/learning/releases")
    parser.add_argument("--version", required=True, help="Immutable version label, e.g. 2027.01.01-001")
    args = parser.parse_args()
    try:
        result = freeze(args.manifest, args.output_root, args.version)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({
            "status": "not_versioned",
            "error_type": type(exc).__name__,
            "error": str(exc),
        }, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
