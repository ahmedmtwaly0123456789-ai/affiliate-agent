# Cross-sensor evidence comparability design v1

## Scope

This is a satellite-only quality-control design for comparing surface observations from Sentinel-1 and Sentinel-2. It does not claim that either sensor directly observes a cavity, estimates cavity depth, or proves that two surface signals share a subsurface cause.

## Evidence units and dependency groups

Every observation must retain: sensor and product identifier, acquisition start/end time, orbit/pass and viewing geometry where relevant, processing baseline, native effective spatial resolution, pixel spacing, resampling history, CRS, target/context footprint, valid-pixel counts, mask coverage, radiometric units, uncertainty/quality flags, and source citation.

Indicators from the same acquisition are dependent evidence, not independent confirmations:
- Sentinel-2 NDVI, NDWI, NDBI and BSI share bands and atmospheric/land-cover conditions.
- Sentinel-1 VV, VH and VH/VV share the same acquisition, calibration, speckle and viewing geometry.
- Multiple composites derived from overlapping scenes are not independent temporal replications.

## Comparability gates

A cross-sensor comparison may be labelled `comparable` only when all required checks pass:

1. **Spatial support:** compare only at a support justified by each sensor's native effective resolution. Pixel spacing after resampling is not a substitute for effective resolution. If the target is sub-pixel or has too few independent resolution elements, return `not_observable`.
2. **Co-registration:** record the estimated registration error and method. If registration quality is absent or exceeds a separately validated, sensor-specific tolerance, return `not_comparable`. Do not invent a universal tolerance.
3. **Temporal alignment:** retain actual acquisition timestamps and their difference. Apply only a predeclared, application-specific time window supported by validation. If timestamps are missing or outside that window, return `not_comparable`; do not silently compare seasonal composites.
4. **Radiometric and processing consistency:** verify product level, calibration, units, incidence/view geometry, atmospheric correction where applicable, masks, and resampling. Otherwise return `not_comparable`.
5. **Sampling quality:** preserve valid target/context sample counts and per-band/per-polarization masks. Missing, cloudy, shadowed, decorrelated, or invalid samples are excluded, not imputed as zero.
6. **Uncertainty:** retain uncertainty and quality flags. If uncertainty cannot be quantified or bounded for a comparison, label the result `insufficient_evidence`.

No universal numerical tolerance is introduced here. Any future numeric threshold must cite a method source, explain its sensor/product scope, and be calibrated on independent reference data.

## Confounder ledger

Record relevant satellite-observable context and possible confounders separately from the target contrast:
- soil moisture and recent rainfall-related surface wetting;
- vegetation cover, vegetation water content and phenological cycles;
- surface roughness, soil texture, sediment and land-cover changes;
- cultivation, irrigation, harvest, construction and changing building loads;
- topographic effects, incidence angle, orbit direction, layover, foreshortening and radar shadow;
- SAR speckle, temporal decorrelation, atmospheric/ionospheric delay, phase-unwrapping and processing errors;
- optical clouds, cloud shadows, haze, seasonal illumination and bidirectional reflectance effects.

A confounder layer is not proof that the confounder caused the observation. It records plausible alternative explanations to test.

## Permitted result states

- `comparable`: all comparability gates passed; this permits a descriptive comparison only.
- `not_comparable`: one or more alignment, registration or processing requirements failed. Spatial-support failures take precedence and must be labelled `not_observable`, not `not_comparable`.
- `insufficient_evidence`: data exist but quality/uncertainty is inadequate.
- `not_observable`: the target is below the sensor's defensible spatial support or sampling requirement.
- `concordant_surface_only`: comparable surface indicators show a similar pattern; this is not independent subsurface confirmation.
- `discordant_surface_only`: comparable indicators disagree; retain the disagreement and do not force a fused score.

## Prohibited interpretations

- No weighted fusion score or cavity probability without independently labelled positive and negative sites, geographic holdouts, calibration, and uncertainty evaluation.
- No conversion of surface moisture, vegetation, backscatter, coherence or deformation into cavity depth.
- No claim that agreement between correlated indicators is independent corroboration.
- No use of ground geophysics, UAV, field measurements or boreholes as operational inputs. Such measurements may appear only as validation context in the cited literature.
- Synthetic data can test software behavior but cannot establish detection performance.

## Scientific basis

The gates are informed by:
- Samadzadegan, Toosi & Dadrass Javan (2025), DOI: 10.1080/01431161.2024.2429784 — acquisition-time compatibility, co-registration, orthorectification, spatial-information consistency and radiometric consistency for multi-sensor fusion.
- Wu & Madson (2024), DOI: 10.3390/rs16020354 — InSAR systematic/random errors and location-induced radar geometry effects.
- Rahmati et al. (2026), DOI: 10.1016/j.rse.2025.115146 — Sentinel-1 near-surface soil-moisture sensitivity and limitations from vegetation, roughness, spatial/temporal constraints and uncertainty.
- Shi et al. (2025), DOI: 10.1371/journal.pone.0315971 — vegetation effects on SAR backscatter and optical-SAR coupling for surface soil-moisture retrieval.

These sources support quality controls and confounder handling; none demonstrates satellite-only detection of a 100 m² cavity at 20–25 m depth.
