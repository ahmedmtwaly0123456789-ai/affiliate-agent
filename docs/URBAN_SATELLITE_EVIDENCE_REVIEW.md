# Urban satellite evidence review: built-up and residential environments

**Status:** literature-grounded design review; not a validated urban subsurface detector.
**Operational scope:** satellite observations only. Ground, airborne, UAV, laboratory, excavation and utility-survey methods are discussed only to identify how published studies validated or constrained their claims; they are not inputs to the operational detection pipeline.

## 1. Executive conclusion

Urban areas are not simply noisy versions of open terrain. Buildings, roofs, roads, foundations, buried utilities, groundwater abstraction, construction, demolition, fill, and surface sealing change optical, thermal and SAR signals. A satellite may monitor surface materials, land-cover history, and surface deformation. It does not thereby image a small void or metal object beneath a building.

The strongest transferable urban satellite capability found in this review is time-series monitoring of surface deformation with Sentinel-1 InSAR, especially where buildings and other stable structures provide persistent radar scatterers. This can flag deformation patterns potentially associated with tunnelling, groundwater change, consolidation, excavation or sinkhole activity. It cannot uniquely identify the cause, image the cavity, or infer its depth without independent constraints.

Optical and historical imagery are useful for mapping built-up expansion, demolition, construction chronology, exposed soil, and land-cover context. They are not direct subsurface measurements. Thermal imagery may describe surface thermal behaviour, but building materials, shading, roof properties, HVAC, roads and vegetation are major confounders.

**No reviewed satellite-only study demonstrates reliable detection of a 10 m × 10 m cavity or buried metal object at 20–25 m depth in a dense residential area.** The system must report not identifiable / insufficient evidence rather than invent a target or depth.

## 2. Relevant peer-reviewed case studies

### 2.1 Giza Necropolis, Egypt — multi-sensor urban growth and subsidence (Elfadaly et al., 2024)
- DOI: https://doi.org/10.3390/land13040471
- Inputs: historical CORONA (1965), Landsat-5 (2009), Sentinel-2 (2016), Sentinel-1 SLC (2016/2019), and SRTM.
- Processing: historical image georeferencing; unsupervised built-up classification and raster-to-vector conversion; Sentinel-1 TOPS split, precise orbit, calibration, deburst, multilooking and terrain correction in SNAP; interferometric analysis; spatial cluster/outlier analysis, Moran's I and spatial autocorrelation.
- Findings: mapped major urban expansion around Giza between 1965 and 2019; reported a subsidence value of about -0.0138 m for its selected interval and discussed groundwater and land-use impacts.
- Establishes: satellite imagery can document urban encroachment and broad surface deformation context around a sensitive archaeological landscape.
- Does not establish: detection of a buried cavity, object-level 100 m² resolution, a 25 m depth estimate, or a unique causal interpretation of deformation.

### 2.2 Greater Cairo / Egypt's Nile Delta — Parcak, Mumford & Childs (2017)
- DOI: https://doi.org/10.3390/geosciences7040094
- Satellite evidence: historical CORONA imagery and other open satellite data were used to identify landscape/archaeological clues; at Tell Tebilla, contrast/brightness enhancement of older imagery helped reveal a rectangular enclosure feature. Historical imagery was valuable where later construction, including a modern water plant, had disturbed the feature.
- Validation context: the paper also discusses ground magnetometry, resistivity and GPR examples in Egypt. These methods are not part of this project's satellite-only operational workflow.
- Urban lesson: modern city layers make deeper archaeological remains harder to detect even with subsurface survey methods. Historical images can preserve a view of a site before urban disturbance.
- Transfer: build a historical-image archive and construction/disturbance chronology; never treat the archaeological interpretation as proof of a deep void.

### 2.3 Buto / Tell el-Fara'in, Nile Delta — satellite plus geophysics and excavation (Abouarab et al., 2025)
- DOI: https://doi.org/10.1002/arp.1971
- Inputs included Google Earth, Landsat 8, OrbView-3, and thermal-band land-surface temperature; the study also used vertical magnetic gradient and electrical resistivity tomography, then compared results with excavation.
- Findings: buried Roman-period architectural remains were mapped through combined evidence; soil salinity, weak contrasts in magnetic susceptibility/resistivity, overlapping structures and complex spatial distribution made 2-D interpretation difficult. Thermal LST was initially used to interpret mud-brick-related surface behaviour.
- Transfer: thermal anomalies are contextual clues only and must be interpreted against surface materials, moisture, season, land use and independent evidence. The integrated result depended on non-satellite validation, which this project does not use operationally.

### 2.4 Saruq Al-Hadid, UAE — L-band SAR and VHR optical (Ben-Romdhane et al., 2023)
- DOI: https://doi.org/10.3390/geosciences13060179
- Inputs: ALOS-2/PALSAR-2 full-polarimetric L-band SLC (about 4.3 m resolution in the cited mode) and WorldView-3 multispectral imagery (0.31 m panchromatic / 1.24 m VNIR), with DEM and historic/geographic context.
- Processing: georeferencing and radiometric calibration; PCA and spectral ratios including NDVI/NHFD; SAR first-order statistics (standard deviation, minimum, temporal gradient); clustering (K-means++), spatial feature extraction and ML/DL workflow.
- Authors' stated expectation: under optimum dry, bare-soil conditions, large features (>1 m) might be detectable at shallow burial (<2 m). This is an expectation for that setting, not a universal penetration guarantee.
- Findings: candidate archaeological zones were identified, with interpretation checked against previous archaeological work and geological/geomorphological field surveys.
- Urban transfer limitation: this is an arid, exposed-site study, not a dense residential study. It offers feature-engineering ideas but cannot support 25 m urban detection.

### 2.5 Gafsa, southern Tunisia — high-resolution X-band SAR (Bachagha et al., 2022)
- DOI: https://doi.org/10.3390/rs14092128
- Inputs: TerraSAR-X and COSMO-SkyMed very-high-resolution SAR, including spotlight products; selected scenes have reported ground resolutions around 0.22–0.4 m.
- Method: non-local SAR (NL-SAR) speckle reduction to enhance subtle radar features; optical imagery and terrain context were used for interpretation.
- Findings: archaeological fortification/settlement features were identified; GPS-based field survey and ground-truth data confirmed and completed the interpretation.
- Transfer: evaluate advanced speckle-aware SAR processing for high-resolution satellite imagery. It does not remove urban layover, shadow, double-bounce ambiguity or prove subsurface origin. The result depended on field confirmation and exposed archaeological context.

### 2.6 Dense residential Tokyo — tunnel-induced deformation (Karunathilake et al., 2024)
- DOI: https://doi.org/10.1007/s44288-024-00086-2
- Method: ascending and descending repeat-pass Sentinel-1; PS-InSAR and interferometric stacking; time-series analysis along a tunnel excavation corridor.
- Finding: stable, coherent scatterers are relatively abundant in built-up residential environments, but scatterer selection and LOS geometry matter. Combining ascending and descending tracks helps separate vertical and east-west displacement components.
- Validation: results were compared with conventional levelling measurements and tunnel excavation timing.
- Transfer: supports an urban deformation-monitoring module, not an underground cavity detector. Satellite-only operation can show deformation patterns but cannot reproduce the independent validation used in the paper.

### 2.7 Dangjin, Korea — tunnelling and dewatering (Ramirez et al., 2022)
- DOI: https://doi.org/10.1016/j.jag.2022.102721
- Method: Sentinel-1B PS-InSAR, time-series displacement and velocity mapping; compared with levelling and construction phases.
- Findings: a localized subsidence trough followed vertical shafts and shield tunnelling; maximum LOS velocity exceeded 40 mm/year and cumulative displacement was about 200 mm in the study; dewatering and consolidation of compressible soils were identified as important mechanisms.
- Transfer: deformation chronology can help screen for construction-related ground response. It is not a unique indicator of natural voids; groundwater drawdown and soil consolidation are competing explanations.

### 2.8 Nile Delta — regional subsidence (Rateb & Abotalib, 2020)
- DOI: https://doi.org/10.1016/j.scitotenv.2020.138868
- Method: 144 Sentinel-1 images from 2015–2019, coherence SBAS-InSAR using about 2,900 interferograms, compared with GPS.
- Findings: urban loading, natural compaction and groundwater abstraction were identified as major subsidence mechanisms.
- Transfer: these are essential confounder classes for Egyptian urban AOIs. A deformation anomaly must not be labelled a cavity merely because it occurs near a building or archaeological feature.

### 2.9 Greater Cairo — Persistent Scatterer InSAR (2009)
- DOI: https://doi.org/10.1111/j.1365-246X.2009.04250.x
- Method: 34 ERS-1/ERS-2 InSAR images from 1993–2000 using a Permanent Scatterer approach.
- Findings: subsidence patterns in Greater Cairo were associated with natural sediment compaction, tectonic activity and groundwater pumping.
- Transfer: long time series and urban persistent scatterers can characterize surface motion, but causal attribution remains multi-factorial.

### 2.10 Ebro Valley evaporite karst — DInSAR sinkhole monitoring (Galve et al., 2015)
- DOI: https://doi.org/10.1016/j.geomorph.2014.07.035
- Method: compared three DInSAR displacement maps with an existing sinkhole inventory.
- Findings/limitation: some previously un-inventoried sinkholes were detected and some activity classifications were revised, but the maps overlooked 70% of inventoried active sinkholes.
- Transfer: InSAR can be a useful screening layer for active surface deformation, but a negative InSAR result does not exclude a sinkhole/void. Detection completeness is not guaranteed.

## 3. Urban confounders that must be explicitly modelled
1. Building roofs, facades and double-bounce returns; layover and radar shadow.
2. Building foundations, basements, piles and construction-induced settlement.
3. Roads, asphalt, paving, parking areas and surface sealing.
4. Buried water/sewer/gas/electric/telecom infrastructure and maintenance excavations.
5. Groundwater pumping, leakage, drainage, dewatering and seasonal water-table changes.
6. Compressible alluvium, made ground, historic fill, demolition rubble and soil consolidation.
7. Heat-island effects, roof materials, HVAC exhaust, shade and different thermal inertia.
8. Vegetation/irrigation and moisture variation in courtyards, parks and street trees.
9. Temporal decorrelation caused by construction, traffic, vegetation and changing surfaces.
10. Archaeological remains and modern infrastructure can produce similar surface proxies.

## 4. Satellite-only urban workflow to implement

### Stage A — Urban context and data-quality masks
- Create built-up, road, vegetation, bare-soil, water and shadow/context layers using satellite imagery and openly licensed map context.
- Maintain separate masks for building footprints, roads, known construction sites and likely infrastructure corridors where reliable data exists.
- Track provenance and confidence for every ancillary map; missing utility records must never be interpreted as absence of utilities.
- Use historical CORONA/Landsat/available VHR scenes to establish a chronology of construction, demolition, excavation and land-cover changes.

### Stage B — Optical and thermal context
- Use Sentinel-2/Landsat time series for built-up/vegetation/moisture/impervious-surface context at their true native support.
- Use ASTER/Landsat thermal only as coarse surface thermal context; do not downscale it into fictitious building- or target-scale detail.
- Use commercial VHR imagery only if lawfully available and its native resolution, acquisition date, licensing and urban shadow conditions are recorded.
- Do not use thermal roof anomalies as evidence of a subsurface void.

### Stage C — Urban SAR and InSAR
- Sentinel-1 GRD: surface-scattering context only; identify layover/shadow and avoid interpreting built-up backscatter as subsurface reflection.
- Sentinel-1 SLC time series: PS-InSAR/SBAS where scene stack, coherence and geometry permit; prefer ascending + descending tracks for displacement decomposition.
- Use coherence, amplitude stability, phase quality, atmospheric/orbit error screening and temporal consistency gates.
- Treat deformation as a surface-motion observation. Keep LOS displacement distinct from vertical displacement.
- Do not interpret absence of deformation as absence of a void.

### Stage D — Alternative-cause analysis
For each candidate anomaly, compare competing explanations: groundwater change, natural compaction, building loading, construction/tunnelling, roadworks, utility repair, fill/demolition, slope/tectonic movement and seasonal moisture/thermal variation. Record which alternatives were checked and which remain unknown.

### Stage E — Candidate triage, not cavity confirmation
- Output candidate surface indicators, evidence provenance, effective/native resolution, temporal coverage, urban clutter level, alternative explanations and observability status.
- Use statuses: urban_context_only, surface_deformation_observed, candidate_surface_indicator, confounded_by_urban_activity, insufficient_data, not_identifiable.
- Never output a 25 m depth, metal/void identity or calibrated cavity probability from these surface indicators alone.

## 5. New software modules recommended
1. urban_context_builder.py — satellite-derived built-up/roads/vegetation/water/bare-surface context.
2. historical_urban_change.py — CORONA/Landsat/VHR chronology and change provenance.
3. urban_sar_quality_masks.py — layover/shadow/coherence/urban-scatterer quality flags.
4. urban_insar_timeseries.py — PS/SBAS time-series summaries with ascending/descending geometry and uncertainty.
5. urban_confounder_registry.py — competing causes and evidence status, without assuming missing records mean absence.
6. urban_candidate_triage.py — conservative candidate status and audit trail; explicitly not a cavity/metal detector.

Before implementing these, inspect existing repository modules and reuse the multisensor evidence ledger, target sampling gates, temporal evidence quality and cross-sensor comparability code.

## 6. Acceptance tests
- A roof/road/building-edge radar anomaly must not be labelled a subsurface target solely due to high backscatter.
- Layover/shadow or low-coherence areas must be flagged or withheld from deformation interpretation.
- LOS displacement must never be labelled vertical displacement unless multi-geometry decomposition supports it.
- A deformation signal must retain alternative explanations such as groundwater drawdown, consolidation, building load and construction.
- Historical imagery registration error and date uncertainty must be stored.
- Thermal differences between roof, asphalt, shade and vegetation must not become cavity evidence.
- Native/effective resolution and target footprint gates must remain active for 100 m² targets.
- A no-signal result must not be interpreted as proof that no void or metal exists.
- No depth or probability output without independent, geographically held-out reference data.

## 7. References
- Elfadaly et al. (2024), Giza multi-sensor urban change and subsidence, https://doi.org/10.3390/land13040471
- Parcak, Mumford & Childs (2017), Egypt Delta open satellite data and ground-based context, https://doi.org/10.3390/geosciences7040094
- Abouarab et al. (2025), Buto remote sensing plus geophysics/excavation, https://doi.org/10.1002/arp.1971
- Ben-Romdhane et al. (2023), Saruq Al-Hadid satellite SAR/optical and ML, https://doi.org/10.3390/geosciences13060179
- Bachagha et al. (2022), high-resolution X-band SAR in Gafsa, https://doi.org/10.3390/rs14092128
- Karunathilake et al. (2024), residential Tokyo tunnel subsidence with Sentinel-1 PS-InSAR, https://doi.org/10.1007/s44288-024-00086-2
- Ramirez et al. (2022), tunnelling-related urban deformation, https://doi.org/10.1016/j.jag.2022.102721
- Rateb & Abotalib (2020), Nile Delta Sentinel-1/GPS subsidence, https://doi.org/10.1016/j.scitotenv.2020.138868
- Greater Cairo PS-InSAR (2009), https://doi.org/10.1111/j.1365-246X.2009.04250.x
- Galve et al. (2015), Ebro Valley DInSAR sinkhole monitoring, https://doi.org/10.1016/j.geomorph.2014.07.035

**Evidence policy:** this review informs urban surface-context and deformation monitoring. It does not establish satellite-only detection of small, deep urban voids or buried metal.
