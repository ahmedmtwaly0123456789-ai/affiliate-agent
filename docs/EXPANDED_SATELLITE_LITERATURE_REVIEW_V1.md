# Expanded scientific literature review — satellite-only subsurface indicators

Review date: 2026-12-31
Project scope: satellite observations only; target footprints at or below 100 m²; research objective around 25 m depth.
Status: literature synthesis and method requirements, not a detection claim.

## Executive conclusion

The literature supports a cautious, multi-evidence search for *surface expressions and selected near-surface subsurface anomalies*. It does not demonstrate reliable satellite-only detection of an isolated cavity of 100 m² or less at 25 m depth.

The strongest directly relevant Egyptian precedent is Gaber et al. (2013): ALOS/PALSAR L-band polarimetric data revealed a distinctive buried geometric feature in dry sand in Egypt's Western Desert. The enclosing feature was about 500 m² and contained a roughly 53 m² circular feature. The interpretation was supported by optical imagery, field context and 28 GPR profiles; reported GPR responses were around 1.5 m depth. This is an important proof-of-possibility for selected buried-feature signatures, not evidence of a 53 m² cavity or 25 m penetration.

A 2025 open-access review of 113 papers and more than 70 airborne/spaceborne methods is particularly valuable. It organizes subsurface remote-sensing proxies into multiple physical categories and stresses independent underground verification. It identifies soil/vegetation, groundwater behaviour, thermal retention, surface elevation and SAR-related density/deformation signals as useful indirect pathways. Most are not direct measurements of voids.

## Literature and project implications

### A. Buried features beneath dry sand

1. **Gaber et al. (2013), Near-surface imaging of a buried foundation in the Western Desert, Egypt, using space-borne and ground penetrating radar.** Journal of Archaeological Science 40(4), 1946–1955. DOI: https://doi.org/10.1016/j.jas.2012.12.019
   - Sensor: ALOS/PALSAR L-band full polarimetry, with optical satellite imagery and independent GPR investigation.
   - Reported feature: approximately 500 m² enclosing geometry, with an internal approximately 53 m² circular feature.
   - Processing: polarimetric H/alpha and Freeman-Durden decompositions, unsupervised classification and CFAR edge detection.
   - Relevance: use polarimetric decomposition, double-bounce/entropy/alpha descriptors and edge geometry as *candidate buried-feature indicators* where suitable L-band products exist.
   - Limitation: the paper's GPR responses were around 1.5 m; the target was interpreted as a wall-like foundation, not a deep natural cavity. The validation method is not part of this satellite-only project.

2. **McCauley et al. (1982), Subsurface valleys and geoarcheology of the eastern Sahara revealed by shuttle radar.** Science 218(4576), 1004–1020. DOI: https://doi.org/10.1126/science.218.4576.1004
   - Sensor: SIR-A spaceborne imaging radar.
   - Relevance: historic demonstration that radar imagery can reveal broad buried palaeodrainage and geological structures under exceptionally dry eastern Saharan sand.
   - Limitation: broad valleys/structures and very dry cover; not small isolated cavities, not 25 m cavity detection.

3. **Xiong, Muller & Li (2017), The Application of ALOS/PALSAR InSAR to Measure Subsurface Penetration Depths in Deserts.** Remote Sensing 9(6), 638. DOI: https://doi.org/10.3390/rs9060638
   - Relevance: compares L-band radar-derived elevation with C-band/optical context; reports a roughly 1–2 m elevation difference over sandy areas consistent with L-band penetration in the studied hyper-arid setting.
   - Limitation: indirect penetration inference in a particular desert; not a universal penetration depth or cavity-depth measurement.

4. **Blumberg et al. (2004), Mapping exposed and buried drainage systems using remote sensing in the Negev Desert, Israel.** Geomorphology 61, 239–250. DOI: https://doi.org/10.1016/j.geomorph.2003.12.008
   - Relevance: combines visible/infrared, SAR and GPR to map exposed and buried drainage systems, including northern Sinai context.
   - Limitation: broad palaeodrainage and corroboration from non-satellite observations; not small-cavity validation.

5. **Mapping Palaeohydrography in Deserts: Contribution from Space-Borne Imaging Radar (2017).** Water 9(3), 194. https://www.mdpi.com/2073-4441/9/3/194
   - Relevance: synthesis of L-band and airborne P-band desert imaging; explains why longer wavelengths can reveal more beneath low-loss dry sand.
   - Limitation: reported few-metre penetration expectations are conditional; airborne P-band examples must not be represented as orbital satellite capability.

### B. Review of subsurface remote sensing and proxy selection

6. **Detecting shallow subsurface anomalies with airborne and spaceborne remote sensing: A review (2025).** Science of Remote Sensing 11, 100187. DOI: https://doi.org/10.1016/j.srs.2024.100187
   - Open-access review of 113 papers and over 70 methods.
   - Reports that optical/multispectral studies often exploit visible archaeological surface indicators and soil-matrix irregularities; groundwater behaviour and heat-retention anomalies recur across research motivations; SAR studies often use surface-elevation change.
   - Relevance: use as the master taxonomy for candidate proxy families and for building a traceable evidence matrix.
   - Limitation: the review spans airborne and spaceborne sensors, multiple anomaly classes and varied validation settings. Its breadth is not proof that every method can detect cavities or meet our target size/depth.

### C. Sinkhole/cavity-related surface deformation

7. **Kulshrestha, Chang & Stein (2021), Sinkhole Scanner: A New Method to Detect Sinkhole-Related Spatio-Temporal Patterns in InSAR Deformation Time Series.** Remote Sensing 13(15), 2906. DOI: https://doi.org/10.3390/rs13152906
   - Uses time-series InSAR deformation and a moving spatio-temporal Gaussian-pattern model.
   - Tested with simulated and real Sentinel-1 data; performance depends on coherent-scatterer density. The authors report lower efficiency for small sinkholes than large ones.
   - Relevance: adapt anomaly-shape and time-evolution screening as an *indirect surface-deformation module*, with explicit minimum support and coherence checks.
   - Limitation: detects deformation patterns associated with sinkhole activity, not an intact underground cavity; small features and rural decorrelation are difficult.

8. **Talib et al. (2022), Detection of sinkhole activity in West-Central Florida using InSAR time series observations.** Remote Sensing of Environment 269, 112793. DOI: https://doi.org/10.1016/j.rse.2021.112793
   - Demonstrates sinkhole-related surface deformation using high-resolution TerraSAR-X time series.
   - Relevance: supports multi-temporal deformation as a hazard/precursor indicator where coherent, high-resolution SAR is available.
   - Limitation: TerraSAR-X results cannot be transferred directly to NISAR or Sentinel-1; this is deformation detection, not depth imaging.

9. **Raspini et al. (2022), Review of satellite radar interferometry for subsidence analysis.** Earth-Science Reviews 235, 104239. DOI: https://doi.org/10.1016/j.earscirev.2022.104239
   - Relevance: establishes the capabilities and operational caveats of satellite InSAR for measuring surface subsidence through time.
   - Limitation: InSAR measures line-of-sight surface motion, not the geometry or depth of a cavity.

10. **InSAR Measurements and Viscoelastic Modeling of Sinkhole Precursory Subsidence (2018).** Journal of Geophysical Research: Earth Surface. DOI: https://doi.org/10.1002/2017JF004594
   - Studies precursory subsidence sequences around Dead Sea sinkholes and models their time evolution.
   - Relevance: supports a competing-hypothesis module that looks for gradual deformation patterns and considers soluble geology/groundwater context.
   - Limitation: sinkhole formation mechanism and geological setting are specific; no general cavity-depth inference.

### D. Thermal, optical, soil and vegetation proxies

11. **Pérez-García et al. (2018), Georeferenced thermal infrared images from UAV surveys as a potential tool to detect and characterize shallow cave ducts.** Engineering Geology 246, 277–287. DOI: https://doi.org/10.1016/j.enggeo.2018.09.014
   - Shows that shallow cave conduits can produce thermal anomalies under favourable seasonal and weather conditions.
   - Relevance: informs a hypothesis for thermal-inertia/temperature-contrast indicators.
   - Limitation: this was UAV thermal imaging over shallow known karst features, not satellite thermal detection; do not transfer its spatial resolution or performance to Landsat/ASTER.

12. **Remote Sensing and GIS Contribution to the Investigation of Karst Landscapes in NW-Morocco (2014).** Geosciences 4(2), 50. https://www.mdpi.com/2076-3263/4/2/50
   - Uses vegetation indices and moisture-related spectral indices to characterize karst depressions; vegetation response can reflect soil moisture differences.
   - Relevance: include NDVI/NDWI and multi-season persistence as contextual indicators where vegetation exists.
   - Limitation: identifies surface karst landforms and moisture/vegetation contrast, not hidden deep cavities. In bare desert these proxies may be absent.

13. **Karst Depression Detection Using ASTER, ALOS/PRISM and SRTM-Derived Digital Elevation Models in the Bambuí Group, Brazil (2014).** Remote Sensing 6(1), 330. https://doi.org/10.3390/rs6010330
   - Relevance: DEM morphometry, closed-depression and drainage analysis can screen for surface karst context.
   - Limitation: surface doline detection, not subsurface cavity detection; global DEM resolution may be inadequate for a 100 m² target.

## What to implement from this literature

1. **Evidence ledger:** each indicator must store source paper, sensor/product, physical mechanism, expected scale, environmental conditions, confounders, and validation class.
2. **Polarimetric L-band descriptors:** only when the actual product contains the required polarizations and calibrated metadata. Do not synthesize unavailable channels.
3. **Time-series InSAR module:** deformation trend, velocity changes, spatial footprint, coherence density, atmospheric/noise quality and competing causes. A lack of deformation is not evidence that no cavity exists.
4. **Optical/soil/vegetation module:** multi-date NDVI, NDWI/soil moisture proxies, bare-soil reflectance and surface lineaments. Treat as context, not direct subsurface evidence.
5. **Thermal module:** include only if satellite product native thermal resolution and revisit support the target/context scale. Landsat thermal pixels are much larger than 100 m²; do not claim subpixel cavity localization.
6. **Geomorphology module:** drainage networks, palaeochannel context, lineaments, surface depressions and lithological boundaries using satellite-derived products, with native scale disclosed.
7. **Competing-explanation engine:** moisture/irrigation, groundwater extraction, seasonal vegetation, dunes, surface roughness, lithological contacts, construction, mining, atmospheric artefacts and ordinary subsidence.
8. **Small-target observability gate:** reject any method whose native effective resolution, geolocation error, coherence support or pixel mixing cannot support the target footprint.
9. **No depth from proxy scores:** depth remains “Not estimable” without independent depth-labelled validation. No model probability from synthetic-only evidence.

## Satellite-only boundary

The project remains satellite-only. UAV, airborne radar, ground penetrating radar, field surveys and drilling appear in the cited papers as external validation or comparative literature only; they are not to be added as operational project sensors or required user inputs.

## Research verdict

The literature justifies building a scientific system that screens surface and near-surface signatures, especially in dry desert settings, and evaluates whether selected satellite products contain observable evidence. It does not justify promising detection of ≤100 m² cavities at 25 m. The system must be allowed to conclude “not observable with available satellite data.”
