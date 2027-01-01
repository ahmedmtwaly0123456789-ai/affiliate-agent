# Urban Sentinel-1 SAR quality screening

This module provides conservative quality masks for surface-scattering analysis. It is not a buried-object detector.

## Current implemented inputs and outputs

- VV and VH must be finite positive calibrated backscatter values on the same raster grid.
- Optional coherence must be an independently produced, co-registered coherence raster. GRD amplitude does not create coherence.
- The current command-line workflow does not compute layover or radar shadow. Those geometry masks remain unavailable rather than being inferred from intensity.
- Accepted pixels mean only eligible for subsequent surface-scattering analysis. They are not evidence of a cavity, metal object, or depth.

## Screening thresholds

The present default low-signal thresholds are VV < -30 dB and VH < -35 dB. They are configurable only by code at present and are explicitly heuristic screening cutoffs, not universal physical boundaries or validated urban classification thresholds.

The optional coherence cutoff defaults to 0.35 and is validated to be finite and within [0, 1]. Coherence screening is applied only when a coherence raster is actually supplied. If it is absent, the report records that the coherence threshold was not applied.

The report now records the active thresholds and whether coherence screening was applied. Logarithms are evaluated only on positive valid samples, avoiding numerical warnings from zero/invalid pixels.

## Geometry limitations

A physically defensible layover/shadow assessment requires acquisition-specific viewing geometry and terrain information, and should be checked against processor-generated geometry masks. The present CLI does not accept DEM/incidence/look-azimuth inputs and therefore does not claim those masks. Do not use a simplified intensity threshold as a substitute.

## Spatial limitation

Sentinel-1 GRD pixel spacing must not be confused with effective spatial resolution. For the small target in this project, the previously established native-resolution and sampling gates remain unchanged. No resampling, upsampling, or contextual neighborhood can create independent target-scale SAR observations.

## Research interpretation

These masks identify data-quality limitations and possible surface-scattering confounders. They do not reveal subsurface geometry, depth, or material. All thresholds require validation against independent reference data before being treated as operational decision thresholds.
