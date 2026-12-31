# Scientific architecture v2 — satellite-led, physics-supported cavity research

## Chosen scope
The platform is satellite-led. Physical and geophysical models support hypothesis testing,
sensitivity analysis and interpretation; they do not convert satellite imagery into a direct
underground measurement.

## Processing architecture
1. **Study-area definition:** user-authorized phone geolocation or manually entered WGS84
   coordinates. Coordinates are not persisted until the user explicitly saves the area.
2. **Satellite evidence acquisition:** Sentinel-1 SAR, Sentinel-2 optical, Landsat 8/9,
   NASA HLS and available DEM products. Preserve source IDs, timestamps, native resolution,
   CRS, processing level, licence and quality flags.
3. **Surface-analysis engines:** optical spectral/soil/moisture indicators, SAR backscatter
   and temporal change, terrain morphology and geological context. Outputs remain surface
   observations and screening indicators.
4. **Physics/geophysics support:** gravity forward simulation now; later, independently tested
   DC resistivity (ERT) and seismic refraction/tomography (SRT) solvers. Sweep target size,
   depth, contrast and host geology. Synthetic outputs are not field measurements.
5. **Evidence fusion:** combine evidence by independent modality and provenance. Correlated
   indices from one sensor are not independent confirmations. Satellite anomalies are never
   represented as geophysical measurements.
6. **Validation/reporting:** distinguish surface anomaly, modelled subsurface response,
   field geophysical anomaly and independently confirmed cavity. Report uncertainty at each stage.

## Recommended method stack
| Layer | Primary methods | Role | Cannot establish alone |
|---|---|---|---|
| Optical | Sentinel-2 L2A, Landsat 8/9, HLS | Surface reflectance and temporal context | Buried cavity or depth |
| Radar | Sentinel-1 IW GRD; InSAR only with suitable coherent time series | Surface roughness/moisture and deformation context | Direct cavity image or unique cause |
| Terrain | Best available DEM; finer public terrain data where licensed | Landform and drainage context | Small buried geometry if native resolution is coarse |
| EO foundation models | Prithvi-EO-2.0; CROMA after input/licence checks | General features for screening | Cavity classification/depth without validated task data |
| Physics | Gravity forward model; future ERT/SRT solvers | Expected response and sensitivity | Proof of an actual target from synthetic inputs |
| Geophysical observations | User-supplied gravity/ERT/SRT data, if available | Independent subsurface evidence | Universal detection in every geology |

## Depth policy
- Satellite-only depth: **not estimable**.
- Synthetic-model depth: scenario input only, never a measured estimate.
- Field-geophysics depth: report as a model/inversion result with uncertainty, not confirmed depth.
- Confirmed depth: require independent direct measurement or authoritative ground-truth record.
- No numeric candidate depth until geographically independent depth-verified references support
  calibration and external validation.

## Small targets and the 20–25 m objective
A 10 × 10 m target is at or below the native sampling support of several free regional satellite
products; resampling does not create spatial detail. Satellite imagery ranks context and surface
clues; it does not resolve the cavity footprint. The 20–25 m objective must be evaluated through
physics-based sensitivity studies and, where available, independent field geophysical data.
Feasibility depends on dimensions, depth, contrast, geology, survey layout, noise and instrument.
The system may conclude **insufficient evidence / not detectable under stated assumptions**.

## Current implementation boundary
The first custom physics engine is an analytical gravity forward model for an idealized uniform
sphere with a density deficit. It produces synthetic response curves only. ERT and SRT are future
separately tested solvers; no simplified proxy will be labelled an ERT/SRT inversion. No actual
gravity, ERT or SRT field data are assumed.
