# Urban Multisensor Evidence Review and RAG Integration

Date: 2027-01-01  
Project: Satellite Intelligence Research Platform  
Scope: Residential and built-up environments; satellite-only operational inputs; indirect surface evidence only.

## Executive decision

The project adopts an urban-first, multisensor evidence architecture. Urban studies are especially valuable for designing surface-deformation time series, multi-geometry SAR interpretation, building-scattering masks, land-use context and confounder controls. They do **not** establish direct satellite imaging of a void smaller than 100 m² at 20–25 m depth.

Three additional records have been added to `data/research/satellite_literature_registry.json` (registry version remains 2.0; record count is now 102). Existing urban records already in the registry include residential tunnel PS-InSAR in Greater Tokyo (Karunathilake et al., 2024), Tehran collapse-hotspot monitoring (Alizadeh et al., 2024), Port Said SBAS-DInSAR (Gaber et al., 2017), East Cairo PSI/GNSS context, Greater Cairo thermal studies, Giza multi-sensor archaeological change, Nile Delta satellite studies, and urban SAR review material. Existing records were retained; no duplicate IDs were added.

## Newly integrated studies

### 1. Wnuk, Zhou & Gutierrez (2021) — downtown Los Angeles excavation

DOI: https://doi.org/10.3390/rs13234748  
Sensors: Sentinel-1 C-band and COSMO-SkyMed X-band (spaceborne), plus UAVSAR L-band (airborne). Ground settlement points and GPS were used as validation/context.

The study combines different line-of-sight geometries to estimate 3D surface displacement above a known subway excavation. The paper reports approximately 2.5 cm maximum vertical and 1.7 cm horizontal deformation components. The excavation geometry and timing were known; the study monitors the surface response rather than discovering an unknown void. UAVSAR is airborne and must not be counted as a satellite input.

System consequence: add a multi-geometry LOS observability and displacement-component design reference. Keep platform provenance explicit and do not fuse airborne or ground-validation data into the satellite-only operational input stack.

### 2. Lenardón Sánchez, Farías & Cigna (2024) — Rome, Bologna and Florence

DOI: https://doi.org/10.3390/land13122103  
Sensors/data: ERS-1/2, ENVISAT, COSMO-SkyMed, Sentinel-1/EGMS PS-InSAR, and Copernicus Urban Atlas.

The study integrates multi-decadal urban deformation with land-use, population and infrastructure vulnerability. It explicitly discusses limits from a 50 m analysis grid and incomplete building characteristics. This is useful for urban context and hazard/exposure separation, but far too coarse to validate a 100 m² target.

System consequence: create a separate urban-context layer (land use, building/infrastructure exposure, population context where licensed and appropriate), preserve each source's mapping scale, and block coarse urban-risk products from target-scale scoring.

### 3. Dubois, Thiele & Hinz (2016) — building layover in InSAR phase

DOI: https://doi.org/10.1016/j.isprsjprs.2016.02.009  
The paper examines high-resolution SAR/InSAR phase geometry to detect building layover and derive selected above-ground building parameters. It documents the importance of layover, double-bounce and shadow effects and is limited to selected building forms.

System consequence: implement urban SAR observability metadata and building-confounder masks. Above-ground building layover and TomoSAR are not subsurface imaging and must never be interpreted as a cavity signal.

## Urban research evidence already present in the RAG

The current registry already contains (among others):

- Karunathilake et al. (2024), densely populated residential tunnel construction using Sentinel-1 ascending/descending PS-InSAR, compared with levelling.
- Alizadeh et al. (2024), Tehran urban collapse hotspots using Sentinel-1 SBAS/PSI and TerraSAR-X.
- Gaber et al. (2017), Port Said ALOS/PALSAR SBAS-DInSAR and residual-topography correction, with field-calibrated DEM context.
- Nabil et al. (2025), East Cairo urbanization-related deformation using Sentinel-1 and GNSS context.
- Abou Samra et al. (2023) and related Greater Cairo studies on day/night thermal urban heat-island behavior and its confounders.
- Giza, Buto, Nile Delta and North Sinai archaeological/urban-context studies.
- Urban SAR methods review covering polarimetry, InSAR and TomoSAR limitations.

These records are retained with their individual evidence class and limitations. Mixed-platform and field-validated papers are not reclassified as satellite-only.

## Required architecture changes by project phase

### Phase A — Literature/RAG and evidence governance (current)

- Add urban/residential vocabulary to lexical RAG query expansion.
- Preserve DOI, platform, sensor, study region, target, evidence class, access state, validation type, limitations and intended system use.
- Add a platform taxonomy: spaceborne-only; spaceborne + airborne; spaceborne + ground validation; mixed satellite/ancillary; review/methodological.
- Retrieval must return transferability warnings and must not treat abstracts/metadata as full-text ingestion.
- No literature record may become a cavity label automatically.

### Phase B — Urban AOI intake and context builder

- Separate target AOI from a wider context window. The context window supports building/road/land-use and neighborhood baselines; it does not increase the target's native spatial resolution.
- Add built-up fraction, building/road/rail proximity where open/licensed data allow, imperviousness, vegetation, construction/change context and urban density.
- Store acquisition geometry, orbit direction, incidence angle, native resolution, pixel spacing, geolocation uncertainty and source lineage.
- Add urban privacy and sensitive-site handling; do not infer private building interiors or occupants.

### Phase C — Sensor-specific processing and quality gates

- SAR: ascending/descending availability, coherence, phase quality, atmospheric/orbital/topographic residual checks, layover/shadow/foreshortening and strong-scatterer contamination masks.
- InSAR: LOS-only outputs unless independent geometries support a justified decomposition; no unsupported conversion to vertical/3D displacement.
- Optical: cloud/shadow, atmospheric correction, co-registration, seasonal comparability and building-shadow masks.
- Thermal: retain actual thermal sensor support, overpass time, emissivity/urban-material confounders and mixed-pixel limits; no downscaling claims.
- DEM: vertical datum, epoch, native resolution, building/vegetation contamination and residual-topography uncertainty.
- Hyperspectral: optional only where genuine satellite acquisitions, licensing and spatial support are adequate; never substitute simulated or resampled bands for observations.

### Phase D — Urban confounder and alternative-cause engine

- Explicit competing explanations: building geometry/material, road/rail traffic, excavation/construction, groundwater withdrawal, drainage/leaks, utility trenches, soil compaction, vegetation/irrigation, surface moisture, thermal inertia, atmospheric artefacts and seasonal land-cover change.
- Maintain separate masks and evidence records for each confounder.
- A candidate is downgraded or marked unobservable when its SAR/optical/thermal evidence is dominated by confounders.

### Phase E — Multisensor evidence ledger and fusion

- Keep sensor-specific observations and uncertainties separate before any combination.
- Record dependencies: same acquisition, same wavelength, same orbit geometry, shared preprocessing and common environmental drivers.
- Do not count multiple algorithms applied to one image as independent sensors.
- Fuse only evidence with compatible spatial/temporal support and explicit uncertainty; retain disagreement and missing-data states.
- Report surface observation, interpretation hypothesis and independently verified ground truth as distinct levels.

### Phase F — Validation and model development

- Create urban positive/negative reference cohorts only where independently verified records exist and use permissions permit.
- Split by geographic site and time, not random neighboring pixels; prevent overlapping AOIs and acquisition leakage.
- Include matched controls with similar building density, road type, geology, land cover and construction history.
- Evaluate false alarms per area/time, precision/recall where labels exist, calibration, spatial stability and sensor ablation.
- Synthetic data remain simulation truth only; no model may claim real cavity depth from synthetic labels alone.

### Phase G — Reporting and decision support

- Report data availability and native support first.
- Label each result as observed surface signal, candidate surface process, alternative explanation, or independently verified target.
- Provide a confidence/uncertainty statement only for the observable being measured; do not turn it into a cavity probability or depth estimate.
- Explicitly state when a 10×10 m AOI is below the usable spatial support of the available sensor data.

## Changes to existing project stages

| Existing stage | Required urban amendment |
|---|---|
| Scientific RAG | Urban/residential corpus, platform taxonomy, provenance and transferability warnings |
| AOI/data intake | Separate 100 m² target from neighborhood context; native-scale observability gate |
| Sentinel-1/SAR | Urban layover/shadow/building scattering and ascending/descending geometry QA |
| HyP3/InSAR | Urban deformation time series, LOS geometry and confounder checks; no automatic cavity interpretation |
| Sentinel-2 | Urban material, roof/road/shadow, vegetation and seasonal controls; keep surface-only interpretation |
| DEM/context | Buildings, roads, land use, urban growth and elevation uncertainty at native scales |
| Thermal | Day/night, emissivity, roof/pavement and urban heat-island confounders; coarse-support warning |
| Evidence ledger | Sensor dependence, platform type, observability, confounder and alternative-cause records |
| Synthetic dataset | Urban scene simulation for artefacts and nuisance variation, not fabricated real-world cavity truth |
| Self-supervised learning | Learn surface representation only; no pseudo-labels equating anomalies with cavities |
| Supervised/model evaluation | Independent urban labels, site holdouts, negative controls and leakage prevention |
| Final report | Distinguish deformation monitoring from target detection and report limits at 100 m² / 25 m |

## Implementation status and boundaries

This change updates the scientific registry and retrieval vocabulary only. It does not change production detection algorithms, thresholds, model weights, cavity/metal labels, AOI processing, Neon records, HyP3 submissions or satellite-data claims. The lexical RAG is still not an embedding/vector database; adding records improves the curated retrieval corpus but does not itself prove semantic retrieval quality. A separate retrieval benchmark is required.

## Sources checked for this tranche

- Wnuk et al. (2021): https://doi.org/10.3390/rs13234748
- Lenardón Sánchez et al. (2024): https://doi.org/10.3390/land13122103
- Dubois et al. (2016): https://doi.org/10.1016/j.isprsjprs.2016.02.009
- Karunathilake et al. (2024): https://doi.org/10.1007/s44288-024-00086-2
- Alizadeh et al. (2024): https://doi.org/10.3390/land13122237
- Gaber et al. (2017): https://doi.org/10.3390/rs9070752
- Koukiou (2024): https://doi.org/10.3390/rs16111923

No algorithmic or operational claim is approved by this documentation/RAG update.
