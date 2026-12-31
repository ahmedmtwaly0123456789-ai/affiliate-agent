#!/usr/bin/env python3
"""Explicit smoke test for pretrained Prithvi-EO-2.0 tiny-TL using synthetic four-date inputs."""
import argparse
import datetime as dt
import json
import sys

import numpy as np
import torch
from terratorch.registry import BACKBONE_REGISTRY

from prithvi_feature_pooling import build_temporal_coordinates, pool_feature_array

MODEL_ID = "ibm-nasa-geospatial/Prithvi-EO-2.0-tiny-TL"
FEATURE_DIM = 192


def run_smoke_test(device_name="cpu"):
    torch.manual_seed(17)
    device = torch.device(device_name)
    model = BACKBONE_REGISTRY.build(
        MODEL_ID,
        pretrained=True,
        num_frames=4,
        coords_encoding=["time", "location"]
    )
    model.eval().to(device)
    parameter_count = sum(int(p.numel()) for p in model.parameters())
    if parameter_count < 1_000_000:
        raise RuntimeError("Model parameter count is unexpectedly small; verify pretrained backbone registration.")
    image = torch.randn((1, 6, 4, 224, 224), dtype=torch.float32, device=device)
    dates = build_temporal_coordinates([
        dt.date(2025, 1, 1), dt.date(2025, 4, 1),
        dt.date(2025, 7, 1), dt.date(2025, 10, 1)
    ])
    temporal = torch.tensor([dates], dtype=torch.float32, device=device)
    location = torch.tensor([[31.0, 27.0]], dtype=torch.float32, device=device)
    with torch.inference_mode():
        features = model(image, temporal_coords=temporal, location_coords=location)
    if isinstance(features, dict):
        for key in ("features", "x_norm_patchtokens", "last_hidden_state"):
            if key in features:
                features = features[key]
                break
        else:
            features = list(features.values())[-1]
    if isinstance(features, (tuple, list)):
        features = features[-1]
    if not torch.is_tensor(features):
        raise RuntimeError("Prithvi backbone returned no tensor feature representation.")
    values = features.detach().float().cpu().numpy()
    pooled = pool_feature_array(values, num_features=FEATURE_DIM)
    if values.ndim != 3 or values.shape[-1] != FEATURE_DIM:
        raise RuntimeError(f"Unexpected Prithvi token tensor shape: {values.shape}")
    if not np.isfinite(values).all() or not np.isfinite(pooled).all():
        raise RuntimeError("Prithvi smoke test produced non-finite features.")
    return {
        "status": "pretrained_prithvi_smoke_test_passed",
        "model_id": MODEL_ID,
        "pretrained_weights_requested": True,
        "model_parameter_count": parameter_count,
        "device": str(device),
        "input_shape": [1, 6, 4, 224, 224],
        "temporal_coordinates": dates,
        "temporal_day_indexing": "zero_based_day_of_year",
        "location_coordinate_order": ["longitude", "latitude"],
        "feature_tensor_shape": list(values.shape),
        "pooled_embedding_dimension": int(pooled.shape[0]),
        "finite_features": True,
        "scope": "Model-load and forward-pass smoke test only; no AOI, satellite observations, cavity labels, training or depth inference."
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--confirm-model-download", action="store_true")
    parser.add_argument("--output", default="prithvi-model-smoke.json")
    args = parser.parse_args()
    try:
        if not args.confirm_model_download:
            raise ValueError("Explicit confirmation is required to download pretrained model weights.")
        result = run_smoke_test(args.device)
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "smoke_test_failed", "error_type": type(exc).__name__,
                          "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
