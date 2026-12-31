# Spatial penetration prior v1

## Purpose

This component creates a per-cell, uncertainty-aware **material path-loss envelope** and preserves multi-source satellite covariates for later modelling. It is a conservative bridge between the literature review and future spatial inference.

It is **not** a cavity detector, a depth estimator, a satellite echo simulator, or a probability-of-detection model.

## Input CSV

Required:
- `cell_id`

Optional context observations (retained as observations; never converted to dielectric parameters):
- `backscatter_db`
- `insar_cband_dem_offset_m`
- `ndvi`
- `bare_soil_fraction`
- `roughness_proxy`
- `hematite_proxy`

To calculate a material path-loss envelope, all of the following must be supplied:
- `frequency_hz`, `path_depth_m`
- `epsilon_real_min`, `epsilon_real_max`
- `loss_tangent_min`, `loss_tangent_max`
- `conductivity_s_m_min`, `conductivity_s_m_max`
- `property_status`, `property_source`

`property_status` should identify the provenance, e.g. `measured_local`, `independently_calibrated_local`, `literature_analogue`, `modelled_regional`, or `inferred_remote_sensing`. Only the first two are treated as locally parameterized; even then the output is not detection evidence.

## Calculation

For each cell, the tool evaluates the homogeneous-medium attenuation equation at all eight corners of the supplied dielectric parameter interval. It reports the minimum and maximum one-way attenuation, one-way material loss, and round-trip material loss.

The interval is deterministic parameter sensitivity, **not** a statistical confidence interval. The model assumes a homogeneous path. For explicit stratigraphy, use `layered-radar-propagation.py`.

## Critical safeguards

1. Backscatter, polarization, optical indices, InSAR DEM offsets, roughness and hematite proxies are never silently translated into dielectric properties.
2. Missing dielectric bounds produce `insufficient_dielectric_evidence`, not a guessed penetration depth.
3. Literature analogue or regional model inputs remain provisional and must carry their source.
4. No depth is inferred from a surface anomaly.
5. No output is called cavity detectability, satellite echo strength, or probability of detection.
6. A 25 m path can be evaluated as a hypothetical material-loss sensitivity only; this does not establish that an orbiting sensor can detect a target at that depth.

## Next research steps

- Build acquisition-specific covariate adapters that retain native resolution, polarization availability, incidence angle, noise-equivalent sigma-zero, temporal baseline, and product lineage.
- Develop a spatially varying dielectric-property model only after acquiring independently calibrated labels and validating geographic transfer.
- Compare any future machine-learning baseline against simple physical baselines using spatially blocked holdouts.
- Keep synthetic samples in a separate namespace and never mix them with measured or literature-derived labels.
- Add explicit competing explanations and negative-evidence gates before any candidate ranking.
