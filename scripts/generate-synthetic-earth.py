#!/usr/bin/env python3
"""Generate paired, deterministic surface-only scenes for nuisance ablations.

All perturbations are abstract controls, not calibrated satellite physics.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

GENERATOR_VERSION = "1.2.0"
CLASS_NAMES = {0: "bare", 1: "vegetation", 2: "built", 3: "water"}
CONFOUNDER_NAMES = (
    "vegetation_phenology", "surface_moisture", "construction_disturbance",
    "road_traffic", "building_shadow_proxy", "radiometric_drift",
    "coregistration_shift",
)
SCENARIOS = ("baseline",) + tuple(name + "_only" for name in CONFOUNDER_NAMES) + ("combined",)
FACTOR_INDEX = {name: index for index, name in enumerate(CONFOUNDER_NAMES)}


def make_surface(height, width, rng):
    yy, xx = np.mgrid[0:height, 0:width]
    centers = [(height * 0.25, width * 0.25, 0), (height * 0.25, width * 0.75, 1), (height * 0.75, width * 0.25, 2), (height * 0.75, width * 0.75, 3)]
    centers.extend((rng.uniform(0, height), rng.uniform(0, width), int(rng.integers(0, 4))) for _ in range(4))
    distances = np.stack([(yy - cy) ** 2 + (xx - cx) ** 2 for cy, cx, _ in centers])
    nearest = distances.argmin(axis=0)
    labels = np.asarray([centers[index][2] for index in nearest.flat], dtype=np.uint8).reshape(height, width)
    # Reserve a tiny seed patch for each class so every generated scene has
    # all four surface labels, independent of random extra-region placement.
    labels[:2, :2] = 0
    labels[:2, -2:] = 1
    labels[-2:, :2] = 2
    labels[-2:, -2:] = 3
    return labels


def _active_factors(scenario):
    if scenario == "baseline":
        return set()
    if scenario == "combined":
        return set(CONFOUNDER_NAMES)
    if scenario in SCENARIOS:
        return {scenario[:-5]}
    raise ValueError("unknown_confounder_scenario:" + str(scenario))


def build_scene(seed, height, width, scenario="combined"):
    active = _active_factors(scenario)
    # Independent deterministic streams keep the base scene and each nuisance
    # perturbation paired across scenarios even when one factor is disabled.
    streams = np.random.SeedSequence(int(seed)).spawn(12)
    rngs = [np.random.default_rng(item) for item in streams]
    labels = make_surface(height, width, rngs[0])
    signatures = np.array([
        [0.35, 0.31, 0.27, 0.29, 0.33, 0.42],
        [0.18, 0.29, 0.22, 0.78, 0.39, 0.24],
        [0.52, 0.49, 0.45, 0.38, 0.47, 0.68],
        [0.12, 0.16, 0.21, 0.08, 0.06, 0.10],
    ], dtype=np.float32)
    time_steps, channels = 3, signatures.shape[1]
    x = np.empty((time_steps, channels, height, width), dtype=np.float32)
    valid_mask = np.ones((time_steps, height, width), dtype=bool)
    confounder_masks = np.zeros((time_steps, len(CONFOUNDER_NAMES), height, width), dtype=bool)
    yy, xx = np.mgrid[0:height, 0:width]
    built = labels == 2
    factor_rng = {name: rngs[index + 1] for index, name in enumerate(CONFOUNDER_NAMES)}

    for t in range(time_steps):
        vegetation = (labels == 1) if "vegetation_phenology" in active else np.zeros_like(labels, dtype=bool)
        moisture = ((factor_rng["surface_moisture"].random((height, width)) < 0.035) & (labels != 3)
                    if "surface_moisture" in active else np.zeros_like(labels, dtype=bool))
        construction = np.zeros((height, width), dtype=bool)
        if "construction_disturbance" in active and t == 1:
            cy = int(factor_rng["construction_disturbance"].integers(4, height - 4))
            cx = int(factor_rng["construction_disturbance"].integers(4, width - 4))
            construction[max(0, cy-2):cy+3, max(0, cx-2):cx+3] = True
        traffic = (((np.abs(yy - (height // 2 + t - 1)) <= 1)
                    & (xx > width // 5) & (xx < 4 * width // 5))
                   if "road_traffic" in active else np.zeros_like(labels, dtype=bool))
        shadow = (np.roll(built, shift=(2, 3), axis=(0, 1)) & ~built
                  if "building_shadow_proxy" in active else np.zeros_like(labels, dtype=bool))
        dy, dx = ((0, 0), (1, -1), (-1, 1))[t] if "coregistration_shift" in active else (0, 0)

        for channel in range(channels):
            seasonal = (0.025 + 0.025 * np.sin((t + 1) * np.pi / 2)) if channel in (2, 3, 4) else 0.0
            layer = signatures[labels, channel] + (t - 1) * 0.015
            layer = layer + vegetation * seasonal
            layer = layer + moisture * (-0.07 if channel in (0, 1, 2) else 0.035)
            layer = np.where(construction, layer + (0.12 if channel % 2 == 0 else -0.09), layer)
            layer = layer + traffic * (0.025 if channel % 2 == 0 else -0.02)
            layer = layer * np.where(shadow, 0.72, 1.0)
            if "radiometric_drift" in active:
                layer = layer + (t - 1) * 0.012
            layer = layer + rngs[10].normal(0.0, 0.035, size=(height, width))
            x[t, channel] = np.clip(layer, 0.0, 1.0).astype(np.float32)

        confounder_masks[t] = np.stack([
            vegetation, moisture, construction, traffic, shadow,
            np.full((height, width), "radiometric_drift" in active and t != 1, dtype=bool),
            np.full((height, width), bool(dy or dx), dtype=bool),
        ])
        cloud = rngs[11].random((height, width)) < 0.08
        sensor_gap = factor_rng["coregistration_shift"].random((height, width)) < 0.015
        valid_mask[t] = ~(cloud | sensor_gap)
        if dy or dx:
            x[t] = np.roll(x[t], shift=(dy, dx), axis=(1, 2))
            valid_mask[t] = np.roll(valid_mask[t], shift=(dy, dx), axis=(0, 1))
            confounder_masks[t] = np.roll(confounder_masks[t], shift=(dy, dx), axis=(1, 2))
            if dy > 0: valid_mask[t, :dy, :] = False
            if dy < 0: valid_mask[t, dy:, :] = False
            if dx > 0: valid_mask[t, :, :dx] = False
            if dx < 0: valid_mask[t, :, dx:] = False
        x[t, :, ~valid_mask[t]] = 0.0
    return x, valid_mask, labels, confounder_masks


def generate(output_dir, seed=20270101, scenes=12, height=64, width=64, scenarios=None):
    if scenes < 3:
        raise ValueError("at_least_three_scenes_required_for_independent_splits")
    if height < 16 or width < 16:
        raise ValueError("scene_dimensions_must_be_at_least_16_pixels")
    scenarios = tuple(SCENARIOS if scenarios is None else scenarios)
    if not scenarios or len(set(scenarios)) != len(scenarios) or any(s not in SCENARIOS for s in scenarios):
        raise ValueError("invalid_or_duplicate_confounder_scenario")
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    manifest_path = output / "synthetic-manifest.jsonl"
    rows = []
    splits = ("train", "validation", "test")
    for index in range(scenes):
        base_scene_id = f"synthetic-base-{index + 1:04d}"
        sample_seed = int(seed + index * 1009)
        split = splits[index % 3]
        for scenario in scenarios:
            sample_id = base_scene_id + "-" + scenario.replace("_", "-")
            x, valid_mask, labels, confounder_masks = build_scene(sample_seed, height, width, scenario)
            asset_name = sample_id + ".npz"
            metadata_name = sample_id + ".metadata.json"
            np.savez_compressed(output / asset_name, x=x, valid_mask=valid_mask,
                                surface_class=labels, confounder_masks=confounder_masks)
            metadata = {
                "sample_id": sample_id, "base_scene_id": base_scene_id,
                "scenario": scenario, "active_confounders": sorted(_active_factors(scenario)),
                "synthetic": True, "ground_truth_scope": "surface_class_only",
                "surface_class_names": CLASS_NAMES, "confounder_names": list(CONFOUNDER_NAMES),
                "confounder_semantics": "abstract_stress_masks_not_sensor_physics_or_subsurface_evidence",
                "generator": "scripts/generate-synthetic-earth.py",
                "generator_version": GENERATOR_VERSION, "base_seed": int(seed), "sample_seed": sample_seed,
                "parameters": {
                    "height": height, "width": width, "time_steps": 3,
                    "abstract_surface_channels": 6, "surface_regions": 8,
                    "cloud_fraction_target": 0.08, "sensor_gap_fraction_target": 0.015,
                    "scenario": scenario, "urban_confounder_factors": sorted(_active_factors(scenario)),
                    "abstract_noise_sigma": 0.035,
                    "co_registration_shift_pixels_by_time": [[0, 0], [1, -1], [-1, 1]]
                        if "coregistration_shift" in _active_factors(scenario) else [[0, 0], [0, 0], [0, 0]],
                },
                "channel_semantics": "abstract_unitless_surface_proxies_not_sensor_calibrated",
                "subsurface_labels": False, "source_data": "synthetic_generator_only",
            }
            (output / metadata_name).write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            rows.append({
                "sample_id": sample_id, "base_scene_id": base_scene_id,
                "split_group": base_scene_id, "split": split, "scenario": scenario,
                "synthetic": True, "generator_version": GENERATOR_VERSION,
                "random_seed": sample_seed, "asset_path": asset_name, "metadata_path": metadata_name,
                "ground_truth_type": "surface_class_only", "surface_class_count": len(CLASS_NAMES),
                "confounder_count": len(CONFOUNDER_NAMES), "tensor_shape": list(x.shape),
                "valid_pixel_count": int(valid_mask.sum()),
                "asset_sha256": hashlib.sha256((output / asset_name).read_bytes()).hexdigest(),
            })
    manifest_path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows), encoding="utf-8")
    summary = {
        "status": "synthetic_dataset_created", "synthetic": True,
        "generator_version": GENERATOR_VERSION, "base_seed": int(seed),
        "base_scene_count": scenes, "variant_count": len(rows), "scenarios": list(scenarios),
        "split_base_scene_counts": {split: sum(row["split"] == split and row["scenario"] == scenarios[0] for row in rows) for split in splits},
        "manifest": manifest_path.name,
        "confounder_model": "paired_abstract_urban_stressors_ablation_v1_not_physically_calibrated",
        "scientific_limit": (
            "Paired synthetic surface benchmark with abstract nuisance factors only. "
            "It does not simulate calibrated satellite physics, subsurface propagation, "
            "underground objects, or depth."
        ),
    }
    (output / "generation-summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--seed", type=int, default=20270101)
    parser.add_argument("--scenes", type=int, default=12, help="Number of base scenes; each is generated in every selected scenario.")
    parser.add_argument("--height", type=int, default=64)
    parser.add_argument("--width", type=int, default=64)
    parser.add_argument("--scenarios", nargs="+", choices=SCENARIOS, default=list(SCENARIOS))
    args = parser.parse_args()
    print(json.dumps(generate(args.output, args.seed, args.scenes, args.height, args.width, args.scenarios), indent=2))


if __name__ == "__main__":
    main()
