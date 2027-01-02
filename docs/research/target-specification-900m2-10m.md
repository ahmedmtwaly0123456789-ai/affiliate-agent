# Research target specification: 900 m² / 10 m reference depth

**Status:** approved study design; not a claim of demonstrated satellite detection capability.

## Target geometry

- Target footprint area: **900 m²**.
- Nominal footprint: **30 m × 30 m**, axis-aligned in the local ground frame unless the site geometry explicitly supplies a polygon.
- Acquisition context/buffer is separate from the target footprint. A larger downloaded image or context window does not enlarge the target and does not improve native spatial resolution.
- Preserve the exact target polygon and source-specific pixel-centre masks in private artifacts. Do not expose AOI coordinates in public logs or reports.

## Depth hypothesis

- Reference depth for the research question: **10 m**.
- Treat 10 m strictly as a **subsurface hypothesis / desired validation depth**, not as a satellite-observable depth, a measured depth, or a model label.
- Optical imagery, Sentinel-1 backscatter, historical CORONA/U-2 imagery, and InSAR may support surface-context or surface-deformation observations. They do not directly image a 10 m-deep cavity.
- Any claim that a cavity exists, its dimensions, or its depth requires independent ground truth (for example, appropriately designed ERT, GPR, microgravity, borehole, excavation, or other site-appropriate geophysical/geological validation).

## Sensor eligibility and evidence rules

1. Retain each sensor's **native effective resolution**, acquisition mode, processing level, calibration, geolocation uncertainty, date, and quality flags. Pixel spacing/resampling must never be represented as native resolution.
2. Keep the strict requirement of at least **9 valid native pixel centres inside the target footprint** where that evidence gate applies. A theoretical upper bound or a resampled grid is not a substitute for the exact footprint mask.
3. A source can fail the target-scale screen and still be retained as contextual evidence, but it cannot be promoted to target-scale evidence.
4. Historical imagery remains isolated from modern observations and from training labels until orthorectification, registration, positional accuracy, and radiometric suitability have been independently reviewed.
5. Synthetic targets and simulated labels remain simulation-only. They are not real-world ground truth.
6. Record alternative explanations for surface anomalies (moisture, vegetation, soil/rock boundaries, paleochannels, dunes, topography, anthropogenic disturbance, and acquisition artifacts).

## Study objective

Evaluate whether multi-temporal, multi-sensor **surface indicators** over a 900 m² target are statistically associated with independently verified subsurface conditions at a nominal 10 m reference depth. The project must report negative and inconclusive outcomes, source coverage gaps, and uncertainty. It must not claim that satellite imagery alone detects or measures a buried cavity at 10 m.

## Operational configuration

- For the manual satellite AOI workflow, the target side length is 30 m (900 m²); context buffer remains a separate input.
- Private AOI secrets are not changed by repository code. The owner must update the private `SATELLITE_AOI_CONFIG_JSON` dimensions to 30 m × 30 m before running private Sentinel-2 or historical intake workflows that read that secret.
- The private configuration must not be copied into public files, issues, workflow logs, or this document.
