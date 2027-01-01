# Synthetic Earth Laboratory v1

## Purpose

Create reproducible synthetic **surface-only** observations with known labels for testing data
plumbing, self-supervised representations, masking, split logic, and training diagnostics.

## What it generates

- Three time steps and six abstract, unitless surface-response channels.
- Four synthetic surface classes: bare, vegetation, built, and water.
- Cloud-like and sensor-gap masks with explicit validity masks.
- A per-scene random seed, generator version, parameter record, metadata sidecar, and SHA-256.
- Separate scene-level train, validation, and test groups (minimum three scenes).

The channels are abstract proxies. They are **not** calibrated Sentinel-1 or Sentinel-2 bands,
not a physically validated sensor simulator, and not evidence of satellite detectability.

## Run

```bash
python scripts/generate-synthetic-earth.py \
  --output /tmp/synthetic-earth-v1 \
  --seed 20270101 \
  --scenes 12 \
  --height 64 \
  --width 64
```

Outputs include `synthetic-manifest.jsonl`, one NPZ and metadata JSON per scene, and
`generation-summary.json`. Re-running with the same version, seed, and dimensions yields
the same arrays and manifest content (asset hashes included).

## Scientific safeguards

- Every row and metadata sidecar has `synthetic=true`.
- Ground truth is restricted to synthetic surface classes.
- No cavity, metal, subsurface geometry, depth, or underground detection labels are generated.
- Synthetic ground truth must never be merged into real-world labels or used as proof of
  sim-to-real transfer.
- A successful synthetic benchmark only validates behavior inside this generator's assumptions.
- Any future subsurface experiment requires a separately reviewed forward-physics model,
  independent evidence, and explicit sim-to-real validation before it can inform a claim.

## Known limitations

This first version uses simple spatial regions, class signatures, additive noise, seasonal
offsets, and stochastic masks. It does not model atmospheric radiative transfer, sensor point
spread functions, SAR scattering physics, urban multipath, topography, soil propagation,
or underground target responses. It is a software test fixture, not an Earth-observation
product simulator.
