# Residential and Dense-Urban Satellite Evidence Review

Updated: 2027-01-01

## Scope and scientific boundary

This review focuses on residential and dense built-up settings. Satellite-only operational inputs remain optical, thermal, SAR and InSAR data. GNSS, levelling, GPR, ERT, excavation, building inspection and ground surveys mentioned by source papers are recorded only as independent validation or causal-attribution context; they are not operational inputs to this project.

**No reviewed study establishes satellite-only detection of an isolated 100 m² cavity or metal target at 20–25 m depth beneath a dense residential block.** Urban InSAR detects surface displacement, not cavity geometry. Optical archaeological signatures are surface proxies. Thermal anomalies are dominated by urban surface energy balance and have insufficient spatial support for a 100 m² target in common thermal products.

## New and expanded studies

| Study | Satellite methods | What it supports | Critical limitation |
|---|---|---|---|
| Alizadeh et al. (2024), Tehran, DOI: 10.3390/land13122237 | 144 Sentinel-1 scenes; 36 TerraSAR-X scenes; SBAS and PSI | Urban collapse-hotspot screening; SBAS patterns near known collapse locations; higher-resolution X-band follow-up | Surface deformation only; known events and limited sites; not cavity depth |
| Nabil et al. (2024), East Cairo, DOI: 10.1515/jag-2024-0094 | 140 ascending/descending Sentinel-1 scenes; PSI | Egypt-specific urban deformation context in new cities | GNSS used for validation; regional rates are not target-scale cavity evidence |
| Gaber et al. (2017), Port Said, DOI: 10.3390/rs9070752 | ALOS/PALSAR-1 SBAS DInSAR; ALOS/PRISM DEM | DEM/residual-topography error budget for urban deformation | Ground GCPs/levelling calibrated the DEM; city-scale subsidence, not void detection |
| El-Behaedi (2022), Hermopolis, DOI: 10.3390/rs14010092 | WorldView-3 VHR optical; vegetation and iron-oxide indices | Egyptian archaeological surface-proxy interpretation | Candidate archaeological features, not independently verified deep voids or modern residential transfer |
| Gamba et al. (2003), DOI: 10.1016/S0924-2716(03)00021-2 | SAR/InSAR geometry in built-up scenes | Layover, shadow and dominant building scattering masks | Urban geometry methods, not subsurface imaging |
| Abou Samra (2023), Greater Cairo, DOI: 10.1016/j.uclim.2023.101729 | Sentinel-1 urban footprint; Sentinel-3 thermal; MODIS and Sentinel-5P context | Day/night thermal confounders and urban morphology | LST is surface temperature; coarse thermal support cannot resolve 100 m² targets |
| Elmarakby et al. (2022), Greater Cairo, DOI: 10.1016/j.asej.2021.06.030 | Remote-sensing UHI compared with ground/thermal measurements | NDVI and urban morphology affect thermal UHI estimates | Mixed validation study; thermal signal is not a cavity indicator |
| Effat & Hassan (2014), Cairo, DOI: 10.1016/j.uclim.2014.10.011 | Multi-temporal Landsat optical/thermal | Long-term land-cover and thermal change context | Thermal pixels are much larger than the target area |
| SAR Features and Techniques for Urban Planning (2024), DOI: 10.3390/rs16111923 | Review of SAR, polarimetry, InSAR and TomoSAR | Urban scattering and multi-scatterer/layover constraints | Building-height tomography is not underground cavity tomography |

## Required urban processing controls

1. Build an urban-context layer: building footprints/heights where available, road/rail corridors, surface material/land-cover classes, vegetation, water, terrain and historical construction chronology.
2. Compute SAR observability masks per acquisition geometry: layover, radar shadow, foreshortening, low coherence, temporal decorrelation and unstable scatterers. Keep masks separate from anomaly scores.
3. Use Sentinel-1 ascending and descending time series where possible; preserve LOS geometry and do not convert to vertical displacement unless geometry and assumptions support it.
4. Compare PSI and SBAS rather than assuming one is universally superior. Add time-frequency features only as candidate screening features and test them against controls.
5. Add confounder timelines: construction, excavation, dewatering, groundwater changes, leakage, roadworks, building loading, fill/demolition and seasonal moisture.
6. Use historical optical imagery (including CORONA where suitable) to reconstruct pre-urbanization surface patterns; do not treat historical surface marks as proof of present subsurface targets.
7. Thermal and multispectral products are contextual only. Preserve native pixel size and never claim that resampling creates 1–10 m evidence from coarse thermal data.
8. For every candidate, report observability, competing explanations, temporal persistence, spatial support and evidence class. If quality is insufficient, return `not_observable`, not a negative cavity result.

## Project-specific interpretation policy

- A deformation anomaly means observed surface motion only.
- A coherent urban SAR scatterer is often a building/road reflector, not a buried target.
- No deformation does not rule out a stable or deep cavity.
- A thermal or vegetation anomaly is not unique to a cavity or metal.
- A high-resolution archaeological proxy is not automatically transferable to dense modern housing.
- No cavity probability, depth estimate or positive training label may be derived from these studies without independent, target-specific ground truth and external validation.
