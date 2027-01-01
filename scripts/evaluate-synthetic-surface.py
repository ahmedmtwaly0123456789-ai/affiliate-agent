#!/usr/bin/env python3
"""Evaluate a transparent baseline on the synthetic surface-only benchmark.

This is a software/experimental-control benchmark. It does not infer underground
objects, satellite detectability, cavity geometry, metal, or depth.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

CLASSES = (0, 1, 2, 3)
CLASS_NAMES = {0: "bare", 1: "vegetation", 2: "built", 3: "water"}


def _load_scene(row, root):
    if row.get("synthetic") is not True or row.get("ground_truth_type") != "surface_class_only":
        raise ValueError("benchmark_accepts_synthetic_surface_labels_only")
    metadata_path = (root / row["metadata_path"]).resolve()
    asset_path = (root / row["asset_path"]).resolve()
    for path in (metadata_path, asset_path):
        try:
            path.relative_to(root.resolve())
        except ValueError as exc:
            raise ValueError("manifest_path_escapes_root") from exc
        if not path.is_file():
            raise ValueError("benchmark_asset_missing")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if metadata.get("synthetic") is not True or metadata.get("ground_truth_scope") != "surface_class_only":
        raise ValueError("synthetic_metadata_scope_mismatch")
    if metadata.get("subsurface_labels") is not False:
        raise ValueError("subsurface_labels_must_be_absent")
    with np.load(asset_path, allow_pickle=False) as data:
        x = data["x"].astype(np.float64)
        valid = data["valid_mask"].astype(bool)
        labels = data["surface_class"].astype(np.int64)
    if x.ndim != 4 or valid.shape != (x.shape[0], x.shape[2], x.shape[3]):
        raise ValueError("synthetic_tensor_shape_invalid")
    if labels.shape != x.shape[2:] or not np.isfinite(x).all():
        raise ValueError("synthetic_tensor_or_label_invalid")
    if not set(np.unique(labels)).issubset(set(CLASSES)):
        raise ValueError("unknown_surface_class")
    # Per-pixel temporal mean; invalid acquisitions are excluded, not treated as zero.
    counts = valid.sum(axis=0)
    features = np.zeros((x.shape[2], x.shape[3], x.shape[1]), dtype=np.float64)
    for t in range(x.shape[0]):
        features += x[t].transpose(1, 2, 0) * valid[t][..., None]
    np.divide(features, counts[..., None], out=features, where=counts[..., None] > 0)
    usable = counts > 0
    return features[usable], labels[usable]


def evaluate(manifest_path, output_path=None):
    manifest_path = Path(manifest_path)
    root = manifest_path.parent.resolve()
    rows = [json.loads(line) for line in manifest_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        raise ValueError("synthetic_manifest_empty")
    ids = [row.get("sample_id") for row in rows]
    if any(not isinstance(value, str) or not value for value in ids) or len(set(ids)) != len(ids):
        raise ValueError("sample_ids_must_be_unique")
    groups = {}
    for row in rows:
        group, split = row.get("split_group"), row.get("split")
        if not isinstance(group, str) or not group or split not in {"train", "validation", "test"}:
            raise ValueError("invalid_group_or_split")
        groups.setdefault(group, set()).add(split)
    if any(len(splits) != 1 for splits in groups.values()):
        raise ValueError("group_leakage_across_splits")
    if set(split for row in rows for split in [row["split"]]) != {"train", "validation", "test"}:
        raise ValueError("train_validation_test_splits_required")
    train_features, train_labels, test_features, test_labels = [], [], [], []
    scene_counts = {name: 0 for name in ("train", "validation", "test")}
    asset_hashes = []
    for row in rows:
        features, labels = _load_scene(row, root)
        scene_counts[row["split"]] += 1
        asset_hashes.append((row["sample_id"], hashlib.sha256((root / row["asset_path"]).read_bytes()).hexdigest()))
        if row["split"] == "train":
            train_features.append(features)
            train_labels.append(labels)
        elif row["split"] == "test":
            test_features.append(features)
            test_labels.append(labels)
    if not train_features or not test_features:
        raise ValueError("train_and_test_samples_required")
    x_train, y_train = np.concatenate(train_features), np.concatenate(train_labels)
    x_test, y_test = np.concatenate(test_features), np.concatenate(test_labels)
    prototypes = {}
    for class_id in CLASSES:
        selected = x_train[y_train == class_id]
        if not len(selected):
            raise ValueError("training_split_missing_surface_class_" + str(class_id))
        prototypes[class_id] = selected.mean(axis=0)
    distances = np.stack([np.square(x_test - prototypes[c]).sum(axis=1) for c in CLASSES], axis=1)
    predictions = np.asarray(CLASSES)[distances.argmin(axis=1)]
    confusion = [[int(((y_test == actual) & (predictions == predicted)).sum()) for predicted in CLASSES] for actual in CLASSES]
    per_class = {}
    f1_values = []
    for index, class_id in enumerate(CLASSES):
        tp = confusion[index][index]
        fp = sum(confusion[actual][index] for actual in range(len(CLASSES)) if actual != index)
        fn = sum(confusion[index][predicted] for predicted in range(len(CLASSES)) if predicted != index)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        f1_values.append(f1)
        per_class[CLASS_NAMES[class_id]] = {
            "support": int((y_test == class_id).sum()),
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }
    report = {
        "status": "synthetic_surface_benchmark_completed",
        "benchmark_scope": "surface_classification_only",
        "synthetic_only": True,
        "model": "nearest_training_class_mean_euclidean",
        "split_unit": "independent_scene_group",
        "scene_counts": scene_counts,
        "train_pixel_count": int(len(y_train)),
        "test_pixel_count": int(len(y_test)),
        "accuracy": float((predictions == y_test).mean()),
        "macro_f1": float(np.mean(f1_values)),
        "classes": per_class,
        "confusion_matrix_rows_actual_columns_predicted": confusion,
        "class_order": [CLASS_NAMES[c] for c in CLASSES],
        "asset_sha256": dict(sorted(asset_hashes)),
        "interpretation_limits": [
            "Scores apply only to this synthetic generator and its abstract unitless surface channels.",
            "No satellite sensor physics, urban scattering, underground propagation, cavity, metal, or depth is simulated.",
            "No probability calibration or real-world generalization claim is made.",
            "Validation split is reserved and not used for fitting or final test scoring.",
        ],
    }
    if output_path:
        Path(output_path).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output", default="synthetic-surface-benchmark.json")
    args = parser.parse_args()
    report = evaluate(args.manifest, args.output)
    print(json.dumps({key: report[key] for key in ("status", "scene_counts", "accuracy", "macro_f1")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
