# Satellite evidence ledger and target-scale gate v1

## Purpose
Audit each satellite observation's provenance, evidence role, effective native resolution, pixel spacing and evidence class before interpretation. This component is an evidence-quality gate, not a cavity detector or depth estimator.

## Input
JSON object:
- target: area_m2 and depth_m (requested depth only; never treated as measured)
- observations: one record per satellite product/acquisition
- alternative_hypotheses: plausible non-cavity explanations

Each observation requires ID, sensor, product, acquisition date, native effective resolution, pixel spacing, evidence role, evidence class and source URL/DOI. Keep polarization, incidence angle, calibration/noise, orbit direction, temporal baseline, coherence and geolocation accuracy in the record where available.

Evidence roles are deliberately separate:
- subsurface_sensitive_radar: only for a product/acquisition with a defensible subsurface-sensitive interpretation; not a default label for all SAR.
- surface_deformation: InSAR displacement/coherence evidence at the surface.
- optical_surface_proxy: soil/vegetation/spectral marks.
- geomorphology: surface landform context.
- thermal_surface_proxy: surface temperature/emissivity/thermal inertia.

Evidence classes: measured, modelled, inferred. A modelled or inferred value must never be relabelled measured.

## Target-scale screen
For a square-equivalent target, the first-pass heuristic is three native effective resolution lengths per side. For a 100 m² square-equivalent target (10 m side), this gives 3.33 m as a stringent preliminary scale screen. This is a screening heuristic, not a universal sensor theorem or a detection guarantee. Product-specific point-spread functions, SNR, geolocation error, target contrast and processing matter.

Pixel spacing is stored separately, including oversampled grids where present. Resampling a 10 m effective-resolution product to 1 m pixels does not make it a 1 m observation; the scale gate always uses native effective resolution.

## Statuses
- not_observable_at_target_scale_with_supplied_observations
- surface_proxy_evidence_only
- surface_deformation_evidence_only
- candidate_anomaly_requires_competing_explanation_review

No status confirms a cavity. The requested 25 m depth is explicitly labelled unverified.

## Competing explanations
The caller should preserve plausible alternatives such as paleochannel, dune movement, sediment boundary, wet layer, anthropogenic structure, topographic feature, surface deformation due to groundwater extraction, and processing artefact. The gate does not collapse these into an uncalibrated probability.

## Scientific safeguards
- NISAR L-band resolution varies by acquisition mode; use actual product metadata rather than mission-level best-case specifications.
- NISAR Level-3 soil-moisture products are much coarser than target-scale imagery and must not be used to resolve a 100 m² feature.
- Thermal products retain native thermal footprint; never claim target detail after upsampling.
- Optical vegetation/soil marks are surface manifestations, not images of underground structures.
- Surface deformation can be associated with sinkhole processes but is not an image of the cavity.
- A passing scale screen does not demonstrate radar penetration to target depth.
