# Evidence tiers for target-pixel support

The target (at most 10 m x 10 m) is often smaller than the native pixel of free sensors. Instead of silently lowering the nine-native-pixel gate, every sample is labelled with a tier derived from the number of valid native pixel centres inside the target, for the weakest acquisition.

| Tier | Valid native centres inside target | Permitted use | Training-eligible |
|---|---|---|---|
| A | 9 or more | Target-level internal surface summary | Yes |
| B | 4 to 8 | Exploratory, low-confidence surface summary; no target-level claim | No |
| C | 1 to 3 | Time series of the mixed pixel containing the target only; no spatial analysis | No |
| none | 0 | Target not observed | No |

No tier establishes subsurface observability, cavities or depth. Geolocation accuracy must still be verified separately; for 10 m sensors it can be as large as the target.

## Behaviour
- **Default is tier A.** Nothing changes unless `minimum_evidence_tier` is set.
- Opt in per site, or for all sites, in the private `SATELLITE_AOI_CONFIG_JSON`: `"minimum_evidence_tier": "A" | "B" | "C"`.
- Sentinel-2 intake: the pre-flight upper bound and the exact per-acquisition gate use the requested tier. A 10 m x 10 m target can contain at most about one 10 m pixel, so only tier C can pass.
- Each sample records `minimum_evidence_tier`, `evidence_tier` and `training_eligible` in its metadata. The dataset validator recomputes the tier from the stored mask and rejects forged or inconsistent values. Samples created before this policy are still held to nine pixels.
- Dataset versioning excludes samples with `training_eligible: false` and reports `excluded_not_training_eligible_count`. A release made only of such samples is refused.
- Analyses of tier B/C data must name the tier in every figure caption and table.

Code: `scripts/evidence_tier.py`. Tests: `tests/test_evidence_tiers.py`, `tests/test_learning_dataset_versioning.py`.
