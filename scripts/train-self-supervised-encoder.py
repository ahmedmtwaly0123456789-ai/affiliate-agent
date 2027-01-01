#!/usr/bin/env python3
"""CPU-first masked reconstruction pretraining; this is representation learning only.

Each JSONL row points to an NPZ with x shaped [T,C,H,W] and optional
valid_mask shaped [T,H,W]. No cavity, metal or depth labels are consumed.
"""
import argparse
import json
import random
import time
from pathlib import Path

import numpy as np

try:
    import torch
    from torch import nn
    from torch.utils.data import Dataset, DataLoader
except ImportError as exc:
    raise SystemExit("Optional PyTorch dependency is required for this stage.") from exc


class PatchDataset(Dataset):
    def __init__(self, rows):
        self.rows = rows

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, index):
        row = self.rows[index]
        asset_path = row.get("_asset_path_resolved", row["asset_path"])\n        with np.load(asset_path, allow_pickle=False) as data:
            x = np.asarray(data["x"], dtype=np.float32)
            mask = np.asarray(data["valid_mask"], dtype=bool) if "valid_mask" in data else np.ones((x.shape[0], x.shape[2], x.shape[3]), dtype=bool)
        if x.ndim != 4 or mask.shape != (x.shape[0], x.shape[2], x.shape[3]):
            raise ValueError("Invalid tensor or validity-mask shape: " + row["sample_id"])
        if not np.isfinite(x).all() or not mask.any():
            raise ValueError("Non-finite or fully masked sample: " + row["sample_id"])
        x = np.clip(x, -10, 10)
        return torch.from_numpy(x.reshape(-1, x.shape[-2], x.shape[-1])), torch.from_numpy(mask.any(axis=0))


class SmallEncoder(nn.Module):
    def __init__(self, channels):
        super().__init__()
        self.encoder = nn.Sequential(
            nn.Conv2d(channels, 16, 3, padding=1), nn.GELU(),
            nn.Conv2d(16, 24, 3, stride=2, padding=1), nn.GELU(),
            nn.Conv2d(24, 16, 3, padding=1), nn.GELU())
        self.decoder = nn.Sequential(
            nn.ConvTranspose2d(16, 16, 4, stride=2, padding=1), nn.GELU(),
            nn.Conv2d(16, channels, 3, padding=1))

    def forward(self, x):
        return self.decoder(self.encoder(x))


def load_rows(path, split):
    rows = [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]
    return [dict(r, _asset_path_resolved=str((Path(path).resolve().parent / r["asset_path"]).resolve()))\n            for r in rows if r.get("split") == split]


def run(args):
    started = time.monotonic()
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    torch.set_num_threads(2)
    rows = {s: load_rows(args.manifest, s) for s in ("train", "validation", "test")}
    if any(not rows[s] for s in rows):
        raise ValueError("Train, validation and test sets must all be non-empty.")
    if sum(map(len, rows.values())) > args.max_samples:
        raise ValueError("Dataset exceeds the per-run sample cap.")
    datasets = {s: PatchDataset(rows[s]) for s in rows}
    first, _ = datasets["train"][0]
    channels = first.shape[0]
    height, width = first.shape[-2:]
    if height % 2 or width % 2:
        raise ValueError("Patch height and width must be even for this encoder.")
    for split in ("validation", "test"):
        sample, _ = datasets[split][0]
        if sample.shape != first.shape:
            raise ValueError("All samples must have identical tensor dimensions.")
    model = SmallEncoder(channels)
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
        history.append({"epoch": epoch, "train_masked_mse": train_loss, "validation_masked_mse": validation_loss})
        if validation_loss is not None and validation_loss < best_validation:
            best_validation = validation_loss
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
        if time.monotonic() - started > args.max_minutes * 60:
            break
    if best_state is None:
        raise RuntimeError("No valid validation score; refusing to create a checkpoint.")
    model.load_state_dict(best_state)
    test_loss = evaluate(datasets["test"], False)
    Path(args.output_dir).mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": model.state_dict(), "channels": channels,
                "task": "masked_reconstruction_representation_only"},
               Path(args.output_dir) / "encoder.pt")
    report = {
        "status": "pretraining_complete_not_a_detector",
        "task": "self_supervised_masked_reconstruction",
        "training_samples": len(datasets["train"]),
        "validation_samples": len(datasets["validation"]),
        "test_samples": len(datasets["test"]),
        "best_validation_masked_mse": best_validation,
        "held_out_test_masked_mse": test_loss,
        "history": history,
        "elapsed_seconds": round(time.monotonic() - started, 2),
        "scientific_limits": [
            "This model learns a generic representation of the supplied satellite tensors only.",
            "It is not trained to detect cavities, metals or depth.",
            "Reconstruction loss is not evidence of geological detection capability.",
            "Promotion requires independent labelled validation and a separately approved task-specific model."
        ]
    }
    (Path(args.output_dir) / "training-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output-dir", default="self-learning-output")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--max-minutes", type=float, default=12)
    parser.add_argument("--max-samples", type=int, default=256)
    parser.add_argument("--learning-rate", type=float, default=0.0005)
    parser.add_argument("--seed", type=int, default=20270101)
    args = parser.parse_args()
    if not 1 <= args.epochs <= 5 or not 1 <= args.max_minutes <= 15 or not 1 <= args.max_samples <= 256:
        raise ValueError("Resource limits exceed the approved CPU-first policy.")
    report = run(args)
    print(json.dumps({k: report[k] for k in ("status", "training_samples", "validation_samples", "test_samples", "best_validation_masked_mse", "held_out_test_masked_mse")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
