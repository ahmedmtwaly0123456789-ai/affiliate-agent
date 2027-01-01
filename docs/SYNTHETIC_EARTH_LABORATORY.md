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


## Controlled surface-class benchmark (v1.1)

The companion evaluator `scripts/evaluate-synthetic-surface.py` runs a deliberately
simple nearest-class-mean baseline. It fits prototypes from **train scenes only**,
reserves validation scenes unused, and reports final metrics on test scenes. A
`split_group` may occur in exactly one split; leakage fails closed. It reports
per-class support, precision, recall, F1, macro-F1, accuracy, a confusion matrix,
scene counts, and SHA-256 hashes for the evaluated assets.

Run after generating a dataset:

```bash
python scripts/generate-synthetic-earth.py --output /tmp/synthetic-earth --scenes 12
python scripts/evaluate-synthetic-surface.py \
  --manifest /tmp/synthetic-earth/synthetic-manifest.jsonl \
  --output /tmp/synthetic-earth/benchmark-report.json
```

This evaluator measures only whether a simple baseline can recover the generator's
four **surface** classes from its abstract channels. It is not a satellite sensor
simulator, does not test underground-target observability, and cannot support a
cavity/metal/depth claim. The validation split is reserved but this baseline does
not tune hyperparameters, so no model-selection claim is made. Results are
conditional on this generator and must not be presented as real-world accuracy.


## Urban nuisance stressors (v1.2)

Generator v1.1 adds seven time-indexed, pixel-level stress masks alongside the
surface-class labels:

- vegetation phenology proxy;
- surface-moisture perturbation proxy;
- localized construction disturbance;
- road/traffic-like linear disturbance;
- building-shadow proxy;
- scene-wide radiometric drift proxy;
- deliberate one-pixel inter-acquisition translation (co-registration stress).

The NPZ field `confounder_masks` has shape
`[time, confounder, height, width]`; the ordered names are recorded in each
metadata sidecar. The translation invalidates wrapped edge pixels. Scene labels
remain reference surface labels and are not reinterpreted as subsurface truth.

**Critical limitation:** these are controlled nuisance perturbations for testing
mask handling, temporal robustness, and false-alarm sensitivity. They are not
validated optical or SAR forward models. In particular, the shadow and moisture
effects are abstract, and there is no layover, double-bounce, atmospheric
radiative-transfer, topographic, point-spread-function, soil-propagation, cavity,
or metal simulation. A mask indicates where the generator applied a nuisance,
not where a real satellite would necessarily observe that effect. Do not use
these outputs to claim detection performance in residential areas or at depth.


## Confounder-stratified benchmark reporting (v1.3)

The evaluator now reports test-set accuracy and error rate for pixels marked by
each of the seven synthetic nuisance masks, plus a generator-defined
`no_recorded_confounder` control slice. These are descriptive, potentially
overlapping slices: they are not causal effects, independent samples, or
estimates of real-world confounder impact. Pixel counts accompany every score;
empty slices are reported as null rather than zero. The global test metrics
remain the primary summary.


## Paired nuisance sensitivity and ablation experiments (v1.4)

The generator can now produce paired variants of each base scene under nine
scenarios: `baseline`, one `*_only` scenario for each of the seven nuisance
factors, and `combined`. Each variant uses the same base surface labels and
seed. Independent deterministic random streams keep factor-specific perturbations
reproducible when scenarios are toggled. All variants of one base scene share
the same `split_group` and split; the evaluator rejects any group spanning
train, validation, and test.

Run the complete paired experiment:

```bash
python scripts/generate-synthetic-earth.py \
  --output /tmp/synthetic-earth-ablation \
  --seed 20270101 --scenes 12 --scenarios baseline vegetation_phenology_only surface_moisture_only construction_disturbance_only road_traffic_only building_shadow_proxy_only radiometric_drift_only coregistration_shift_only combined
python scripts/evaluate-synthetic-surface.py \
  --manifest /tmp/synthetic-earth-ablation/synthetic-manifest.jsonl \
  --output /tmp/synthetic-earth-ablation/ablation-report.json
```

The evaluator reports descriptive accuracy/error by scenario using one shared
nearest-class-mean model fitted only on training base-scene groups. The validation
groups remain unused. Scenario variants are intentionally kept together across
splits to prevent paired-scene leakage. The scenario comparison is conditional
on this generator and model; it is not a causal estimate, a calibrated sensitivity
curve, or a real-world error rate. Pixel slices remain potentially overlapping.

To run a smaller scenario subset, pass `--scenarios baseline vegetation_phenology_only combined`.
The `--scenes` value counts base scenes, not generated variants.

**Interpretation boundary:** the factors remain abstract, unitless perturbations.
This experiment tests software behavior and sensitivity within the synthetic
generator only. It does not validate Sentinel-1/Sentinel-2 physics, urban
backscatter, layover, double bounce, atmospheric effects, subsurface propagation,
cavity or metal observability, or depth.
