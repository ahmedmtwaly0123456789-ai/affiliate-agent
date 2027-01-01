# Urban Context Support Metrics — Implementation Phase 2A

## Purpose
This module adds a reproducible way to compare the supplied target AOI with its surrounding urban context. It measures how much of each region is covered by externally prepared building, road, impervious-surface, vegetation, water and construction-change masks.

## Scientific rationale and boundaries
Urban remote-sensing studies show that land use, building geometry, construction chronology and surface materials are essential competing explanations for observed satellite signals. The module therefore records contextual proportions separately from SAR/optical anomaly measurements.

It does not create building/road maps itself, infer underground utilities, or claim that a surface mask proves an underground object. Mask quality, source date, native resolution, license and classification accuracy remain mandatory provenance supplied by the upstream data provider.

## Inputs
- Target mask and context mask: binary GeoTIFFs.
- Optional aligned binary masks: building, road, impervious, vegetation, water, construction change.
- Every input must have identical CRS, affine transform, width and height. The module rejects misalignment and never silently reprojects or resamples.

## Outputs
- Native grid metadata and source paths.
- Pixel counts for target and context.
- Per-layer positive pixel fractions in both regions and target-minus-context contrast.
- Explicit surface-only interpretation and limitations.

## Integration
This is Phase 2A support infrastructure. It can be called after AOI mask generation and after open/licensed urban context layers are prepared. Its outputs should be stored as urban-context metadata in the evidence ledger, not as target detections or model labels.

## Validation
Unit tests cover region fractions, overlap rejection, empty AOI rejection and exact-grid mismatch rejection. No real AOI or external urban mask has been processed in this implementation.
