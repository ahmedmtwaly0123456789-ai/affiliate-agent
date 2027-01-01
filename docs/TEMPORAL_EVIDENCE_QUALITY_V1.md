# Multi-temporal evidence quality screen v1

## Purpose

This module adds a conservative recurrence and sampling-quality summary to the existing quarterly Sentinel-1/2 surface-indicator pipeline. It evaluates target-versus-context robust z-scores already computed by the optical and SAR processors. It is not a cavity detector.

## Method and provenance

- Requires at least four temporal periods by default. This is an engineering precondition for the current recurrence screen, not a literature-validated cavity threshold.
- Requires unique period IDs and unique, non-overlapping ISO-8601 date intervals in chronological order. Repeated composites or duplicated date windows cannot inflate recurrence counts.
- Requires at least three valid same-direction observations by default. This is an operational recurrence rule, not a validated cavity criterion.
- Uses an explicitly configurable descriptive threshold (default absolute robust z >= 2). The value is a screening heuristic, not a statistical significance test and not a cavity threshold.
- Uses context median and median absolute deviation (MAD) through the upstream processors. Robust statistics reduce sensitivity to outliers but do not remove sensor, sampling, or spatial-support bias.
- Requires the exact upstream analyzer status `adequate_for_internal_summary_only` and an explicit `valid_target_pixels >= 9` count before using a period's robust z-score. This aligns the consumer contract with both optical and SAR analyzers; a status string alone cannot bypass the nine-pixel gate.
- Reports excluded periods and their reasons rather than silently treating missing values as zero.
- Does not pool optical and radar scores into a probability or composite cavity score.

## Critical spatial observability constraint

The optical and radar analyzers classify nine or more valid target pixels as `adequate_for_internal_summary_only`; the temporal consumer now checks that exact status and independently verifies the reported count is at least nine. The analyzers default to a minimum of nine valid target pixels. The requested target is constrained to 1–10 m per side (maximum 100 m²), while the Sentinel-2 10 m bands and nominal 10 m output grid can provide at most about one pixel center across a 10 m square. Sentinel-1's effective spatial resolution is coarser than its 10 m output pixel spacing. Consequently, many or all requested target observations can be rejected as `not_observable` by the existing nine-pixel criterion.

This is an intentional quality failure, not a reason to lower the minimum or resample and pretend that new information exists. A one-pixel observation cannot characterize internal target variability or geometry. The pipeline must preserve `not_observable` when spatial support is inadequate. Resampling changes pixel spacing, not native effective resolution.

## Scientific interpretation and confounders

A recurring contrast is a repeatable surface observation, not a subsurface detection. Sentinel-1 backscatter and interferometric observables are influenced by near-surface moisture, vegetation, roughness, scattering conditions, acquisition geometry, temporal decorrelation and processing errors. Sentinel-2 indices are influenced by vegetation phenology, cloud/shadow contamination, land cover, cultivation and surface changes. These variables can co-vary, so agreement between optical and SAR indicators is not automatically independent corroboration.

Multi-sensor fusion literature recommends compatible acquisition timing, spatial co-registration, orthorectification, comparable spatial support and radiometric consistency before fusion. If those checks fail, report `not_comparable`, not agreement.

No cavity probability, depth, size, geometry, or confirmation is produced. Synthetic data are not ground truth.

## Literature supporting the safeguards

1. Rahmati et al. (2026), *Soil moisture retrieval from Sentinel-1: Lessons learned after more than a decade in orbit*, Remote Sensing of Environment 333, 115146. DOI: [10.1016/j.rse.2025.115146](https://doi.org/10.1016/j.rse.2025.115146). Supports near-surface moisture sensitivity and limitations from vegetation, roughness, spatial/temporal constraints and uncertainty; it does not support deep cavity detection.
2. Wu & Madson (2024), *Error Sources of Interferometric Synthetic Aperture Radar Satellites*, Remote Sensing 16(2), 354. DOI: [10.3390/rs16020354](https://doi.org/10.3390/rs16020354). Supports explicit treatment of InSAR geometry, atmosphere, decorrelation and processing error sources; it does not validate cavity inference.
3. Multi-sensor fusion review (2025), *A critical review on multi-sensor and multi-platform remote sensing data fusion approaches: current status and prospects*, International Journal of Remote Sensing. DOI: [10.1080/01431161.2024.2429784](https://doi.org/10.1080/01431161.2024.2429784). Supports acquisition-time compatibility, co-registration, orthorectification, consistent spatial support and radiometric consistency before fusion.
4. Shi et al. (2025), *Coupling SAR and optical remote sensing data for soil moisture retrieval over dense vegetation covered areas*, PLOS ONE 20(1), e0315971. DOI: [10.1371/journal.pone.0315971](https://doi.org/10.1371/journal.pone.0315971). Demonstrates vegetation as a confounder in SAR-based surface moisture retrieval; it is not a cavity study.

## Validation still required

Use independently labelled positive and negative sites, geographic holdouts, sensor-specific acquisition geometry checks, and explicit not-observable outcomes. Independent field/geophysical observations may be cited as validation references in scientific literature, but are not operational inputs to this satellite-only system.
