# Parent-SLC Baseline Evidence for Sentinel-1 Burst Candidates

## Why a separate baseline stage is required

ASF documents that `fullBurstID` identifies a near frame-aligned burst stack, but burst catalogue records do not necessarily carry the perpendicular baseline needed for InSAR pair screening. ASF's burst documentation and search conventions distinguish burst granules from their parent SLC scenes.

This stage uses each burst record's ASF `groupID` to resolve its parent Sentinel-1 SLC scene, then queries the ASF baseline endpoint for the parent reference scene. If the secondary parent scene appears in that stack with a numeric `perpendicularBaseline`, the value is recorded as parent-scene-level screening metadata.

## Critical limitation

A parent SLC baseline is not a burst-specific baseline measurement and does not prove that the selected bursts overlap or that their phase is coherent. The value is never used as a substitute for burst-level geometry, precise orbit checks, co-registration, coherence or actual HyP3 processing. Missing values remain missing; they are not replaced with zero.

## Outputs

- `sentinel1-burst-pairs-with-baselines.json`
- Parent SLC IDs for each candidate, when resolved.
- Parent-scene perpendicular and temporal baseline metadata, when available.
- Explicit status and provider errors for missing lookups.

No SLC data is downloaded, no HyP3 job is submitted, and no credits are spent.
