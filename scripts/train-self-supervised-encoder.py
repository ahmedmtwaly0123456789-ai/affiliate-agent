#!/usr/bin/env python3
"""CPU-first masked reconstruction pretraining; representation learning only.

Input NPZ tensors use x=[T,C,H,W] and optional boolean valid_mask=[T,H,W].
Only real, unlabelled satellite samples are accepted. No geological labels are consumed.
"""
import argparse
import json
import math
import time
from pathlib import Path

import numpy as np


def prepare_rows(manifest_path):
    manifest = Path(manifest_path).resolve()
    if not manifest.is_file():
        raise ValueError("training_manifest_missing")
    base = manifest.parent
    rows = [json.loads(line) for line in manifest.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        raise ValueError("training_manifest_empty")
    ids = [row.get("sample_id") for row in rows]
    if any(not isinstance(value, str) or not value.strip() for value in ids):
        raise ValueError("sample_id_required")
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate_sample_id")
    groups_by_split = {"train": set(), "validation": set(), "test": set()}
    prepared = {split: [] for split in groups_by_split}
    seen_group_split = {}
    for row in rows:
        if row.get("synthetic") is True or row.get("label", {}).get("type") == "synthetic":
            raise ValueError("synthetic_samples_forbidden_in_real_satellite_pretraining")
        split = row.get("split")
        group = row.get("split_group")
        if split not in prepared or not isinstance(group, str) or not group.strip():
            raise ValueError("each_sample_requires_valid_split_and_split_group")
        if group in seen_group_split and seen_group_split[group] != split:
            raise ValueError("split_group_leakage:" + group)
        seen_group_split[group] = split
        groups_by_split[split].add(group)
        relative = Path(row.get("asset_path", ""))
        if relative.is_absolute():
            raise ValueError("absolute_asset_path_forbidden:" + row["sample_id"])
        asset = (base / relative).resolve()
        try:
            asset.relative_to(base)
        except ValueError:
            raise ValueError("asset_path_escapes_manifest_directory:" + row["sample_id"])
        if not asset.is_file():
            raise ValueError("asset_file_missing:" + row["sample_id"])
        metadata_rel = row.get("metadata_path")
        if metadata_rel:
            metadata_path = Path(metadata_rel)
            if metadata_path.is_absolute():
                raise ValueError("absolute_metadata_path_forbidden:" + row["sample_id"])
            resolved_metadata = (base / metadata_path).resolve()
            try:
                resolved_metadata.relative_to(base)
            except ValueError:
                raise ValueError("metadata_path_escapes_manifest_directory:" + row["sample_id"])
            if resolved_metadata.is_file():
                metadata = json.loads(resolved_metadata.read_text(encoding="utf-8"))
                if metadata.get("synthetic") is True:
                    raise ValueError("synthetic_metadata_forbidden_in_real_satellite_pretraining")
        item = dict(row)
        item["_asset_path_resolved"] = str(asset)
        prepared[split].append(item)
    if any(not prepared[split] for split in prepared):
        raise ValueError("train_validation_test_must_all_be_non_empty")
    if any(not groups_by_split[split] for split in groups_by_split):
        raise ValueError("independent_groups_required_for_all_splits")
    if len(seen_group_split) < 3:
        raise ValueError("at_least_three_independent_groups_required")
    return prepared


def load_sample(row):
    with np.load(row["_asset_path_resolved"], allow_pickle=False) as data:
        if "x" not in data.files:
            raise ValueError("npz_missing_x:" + row["sample_id"])
        x = np.asarray(data["x"], dtype=np.float32)
        if "valid_mask" in data.files:
            mask = np.asarray(data["valid_mask"])
            if mask.dtype != np.bool_:
                raise ValueError("valid_mask_must_be_boolean:" + row["sample_id"])
        else:
            mask = np.ones((x.shape[0], x.shape[2], x.shape[3]), dtype=bool) if x.ndim == 4 else None
    if x.ndim != 4 or mask is None or mask.shape != (x.shape[0], x.shape[2], x.shape[3]):
        raise ValueError("invalid_tensor_or_valid_mask_shape:" + row["sample_id"])
    if not np.isfinite(x).all() or not mask.any():
        raise ValueError("non_finite_or_fully_masked_sample:" + row["sample_id"])
    return x, mask


def run(args):
    started = time.monotonic()
    import random
    import torch
    from torch import nn
    from torch.utils.data import Dataset, DataLoader

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    torch.set_num_threads(2)
    rows = prepare_rows(args.manifest)
    all_rows = [row for split_rows in rows.values() for row in split_rows]
    if len(all_rows) > args.max_samples:
        raise ValueError("dataset_exceeds_per_run_sample_cap")
    reference_shape = None
    for row in all_rows:
        x, _ = load_sample(row)
        if reference_shape is None:
            reference_shape = x.shape
        elif x.shape != reference_shape:
            raise ValueError("all_samples_must_share_identical_tensor_shape")
    _, time_steps, channels, height, width = (len(all_rows), *reference_shape)
    if height % 2 or width % 2:
        raise ValueError("patch_height_and_width_must_be_even")

    class PatchDataset(Dataset):
        def __init__(self, selected_rows):
            self.rows = selected_rows

        def __len__(self):
            return len(self.rows)

        def __getitem__(self, index):
            x, mask = load_sample(self.rows[index])
            tensor = np.clip(x.reshape(-1, height, width), -10, 10)
            return torch.from_numpy(tensor.copy()), torch.from_numpy(mask.any(axis=0).copy())

    datasets = {split: PatchDataset(rows[split]) for split in rows}
    model = nn.Sequential(
        nn.Conv2d(time_steps * channels, 16, 3, padding=1), nn.GELU(),
        nn.Conv2d(16, 24, 3, stride=2, padding=1), nn.GELU(),
        nn.Conv2d(24, 16, 3, padding=1), nn.GELU(),
        nn.ConvTranspose2d(16, 16, 4, stride=2, padding=1), nn.GELU(),
        nn.Conv2d(16, time_steps * channels, 3, padding=1),
    )
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate)

    def evaluate(dataset, training):
        loader = DataLoader(dataset, batch_size=1, shuffle=training)
        model.train(training)
        losses = []
        for x, valid in loader:
            x = x.float()
            valid = valid.bool()
            mask = (torch.rand((1, 1, height, width)) < 0.25) & valid[:, None]
            if not mask.any():
                continue
            corrupted = x.clone()
            corrupted[mask.expand_as(x)] = 0
            with torch.set_grad_enabled(training):
                prediction = model(corrupted)
                expanded = mask.expand_as(x)
                loss = ((prediction - x) ** 2)[expanded].mean()
                if training:
                    optimizer.zero_grad()
                    loss.backward()
                    optimizer.step()
            losses.append(float(loss.detach()))
        return float(np.mean(losses)) if losses else None

    best_validation, best_state, history = float("inf"), None, []
    for epoch in range(1, args.epochs + 1):
        train_loss = evaluate(datasets["train"], True)
        validation_loss = evaluate(datasets["validation"], False)
        history.append({"epoch": epoch, "train_masked_mse": train_loss,
                        "validation_masked_mse": validation_loss})
        if validation_loss is not None and validation_loss < best_validation:
            best_validation = validation_loss
            best_state = {key: value.detach().cpu().clone()
                          for key, value in model.state_dict().items()}
        if time.monotonic() - started > args.max_minutes * 60:
            break
    if best_state is None:
        raise RuntimeError("no_valid_validation_score_refusing_checkpoint")
    model.load_state_dict(best_state)
    test_loss = evaluate(datasets["test"], False)
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    torch.save({
        "state_dict": model.state_dict(),
        "input_shape": list(reference_shape),
        "task": "masked_reconstruction_representation_only",
        "training_sample_ids": [row["sample_id"] for row in rows["train"]],
        "validation_sample_ids": [row["sample_id"] for row in rows["validation"]],
    }, output / "encoder.pt")
    report = {
        "status": "pretraining_complete_not_a_detector",
        "task": "self_supervised_masked_reconstruction",
        "training_samples": len(rows["train"]),
        "validation_samples": len(rows["validation"]),
        "test_samples": len(rows["test"]),
        "best_validation_masked_mse": best_validation,
        "held_out_test_masked_mse": test_loss,
        "history": history,
        "elapsed_seconds": round(time.monotonic() - started, 2),
        "scientific_limits": [
            "This model learns a generic representation of supplied real satellite tensors only.",
            "It is not trained to detect cavities, metals or depth.",
            "Reconstruction loss is not evidence of geological detection capability.",
            "Promotion requires independent labelled validation and explicit scientific review.",
        ],
    }
    (output / "training-report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output-dir", default="self-learning-output")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--max-minutes", type=float, default=12)
    parser.add_argument("--max-samples", type=int, default=256)
    parser.add_argument("--learning-rate", type=float, default=0.0005)
    parser.add_argument("--seed", type=int, default=20270101)
    args = parser.parse_args()
    if not 1 <= args.epochs <= 5 or not 1 <= args.max_minutes <= 15:
        raise ValueError("resource_limits_exceed_approved_policy")
    if not 1 <= args.max_samples <= 256:
        raise ValueError("sample_cap_exceeds_approved_policy")
    if not math.isfinite(args.learning_rate) or args.learning_rate <= 0:
        raise ValueError("learning_rate_must_be_positive_and_finite")
    report = run(args)
    print(json.dumps({
        key: report[key] for key in (
            "status", "training_samples", "validation_samples", "test_samples",
            "best_validation_masked_mse", "held_out_test_masked_mse"
        )
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
