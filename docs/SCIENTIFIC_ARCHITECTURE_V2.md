# Scientific architecture v3 — satellite-only cavity-indicator research

## Non-negotiable scope
This project uses spaceborne Earth-observation data only. It does not develop, integrate, request, or interpret ground geophysical instruments or field surveys. ERT, SRT, gravity surveys, GPR, drilling, and other ground-measurement workflows are outside this project's scope.

The research objective is to investigate whether satellite observations can identify indirect surface or near-surface indicators associated with underground cavities, including very small target footprints (at or below 100 m²) and a research depth objective around 25 m. These are target requirements to test, not demonstrated capabilities.

## Scientific interpretation boundary
- Satellites observe reflected/emitted energy and changes at or near the surface; they do not directly image a cavity at 25 m depth.
- Every output must be classified as: measured surface observation, derived surface indicator, modelled/simulated scenario, or research hypothesis.
- A surface anomaly is not proof of a cavity. A cavity may have no detectable surface expression.
- Satellite-only depth estimation is currently not established. Do not output numeric depth or detection probability without independent, geographically held-out, depth-verified reference data.
- Synthetic data can test code and hypotheses; it cannot establish real-world detection performance or serve as measured ground truth.

## Spaceborne data sources
| Source | Role | Resolution / limitation |
|---|---|---|
| NISAR L-band SAR | Priority long-wavelength SAR candidate; polarimetry, repeat-pass coherence and deformation products where available | 3–10 m mode-dependent resolution; L-band does not imply 25 m soil penetration |
| ALOS/PALSAR and ALOS-2/PALSAR-2 | Historical and current L-band comparison; polarimetric and backscatter analysis where access permits | Product resolution and access vary; open ScanSAR products are coarser than high-resolution modes |
| Sentinel-1 C-band SAR | Long time series, backscatter change and InSAR surface-deformation context | IW GRD effective resolution about 20 × 22 m despite 10 m pixel spacing |
| Sentinel-2 | Optical surface reflectance, vegetation, moisture and bare-soil indicators | 10 m bands; a 100 m² target may occupy about one pixel |
| Landsat 8/9 | Long-term optical and thermal surface context | Thermal spatial support is much coarser than 100 m² |
| NASA HLS | Harmonized Landsat/Sentinel-2 temporal optical analysis | 30 m grid; not a direct small-target imager |
| Copernicus DEM and other space-derived DEMs | Terrain morphology, drainage and surface-depression context | Global DEM grids are too coarse for reliable internal geometry of a 100 m² target |

Native sensor resolution, pixel spacing, acquisition mode, incidence angle, polarization, processing level, geolocation error, and resampling history must be stored separately. Resampling must never be described as improved native resolution.

## Research workstreams
1. Small-footprint observability: calculate target-to-pixel support, point-spread/mixing effects, geolocation uncertainty, and minimum detectable surface footprint for each sensor/product.
2. Long-wavelength radar: prioritize NISAR L-band and available ALOS/PALSAR L-band products. Test whether any measurable subsurface contribution is physically plausible under explicitly defined dry, homogeneous, low-loss cover conditions. Do not assume penetration depth from wavelength alone.
3. Surface precursors: analyse repeat-pass SAR deformation/coherence, optical spectral change, thermal context, and terrain morphology as indirect evidence. Distinguish cavity precursors from irrigation, groundwater withdrawal, mining, construction, seasonal moisture, and atmospheric artefacts.
4. Temporal and multi-sensor fusion: combine only evidence with known provenance and model dependence. Correlated bands/indices from one acquisition are not independent confirmations.
5. Physics-informed synthetic benchmark: generate layered-media scenarios with explicit dielectric permittivity, conductivity, moisture, roughness, overburden thickness, cavity dimensions, depth, and sensor geometry. Include negative controls and scenarios where the cavity produces no observable satellite signal. Synthetic labels remain simulation labels.
6. Pretrained models: use EO foundation models only for general feature extraction or surface-change representation until a cavity-specific dataset and independent evaluation exist.
7. Validation and reporting: use spatially separated holdouts, ablation tests, false-positive analysis, uncertainty calibration, and reproducible data provenance. Report insufficient evidence or not observable with these data when appropriate.

## Small-area and depth objectives
A 10 m × 10 m footprint is 100 m². Sentinel-2 10 m pixels cannot resolve its internal shape. Sentinel-1 IW GRD 10 m pixel spacing does not mean 10 m effective resolution. NISAR offers finer spaceborne L-band sampling (mode-dependent 3–10 m), making it a priority for small-footprint experiments, but a 100 m² target remains near the sampling limit and can be mixed with surrounding pixels.

The 25 m objective is a separate physical observability question. Existing literature demonstrates selected subsurface radar expressions under unusually dry, homogeneous desert-sand conditions, generally at shallow-to-few-metre scales; it does not establish reliable orbital detection of a 100 m² cavity at 25 m. The research must explicitly test this gap and may conclude that the requirement is beyond current satellite-only capability.

## Data and privacy
Study areas are defined only through user-authorized phone geolocation or manually entered WGS84 coordinates. GPS must be requested after a user action; show reported accuracy and timestamp; allow manual entry. Do not transmit or persist coordinates until the user explicitly saves/submits the study area. No default site is treated as a real target.

## Release gates
- No real-site claim without actual satellite pixels and complete source metadata.
- No cavity claim from a surface anomaly alone.
- No depth estimate without independent depth labels, calibration, and spatially independent test performance.
- No accuracy/probability claim from synthetic-only tests.
- No training run is claimed unless model weights, dataset manifest, code revision, and metrics are archived.
- All user-facing interface, data fields, and reports remain in English.
