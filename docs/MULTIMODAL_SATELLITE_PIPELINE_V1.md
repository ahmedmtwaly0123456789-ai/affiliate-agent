# Multimodal satellite evidence pipeline v1

## Research objective and scope
Integrate multispectral optical remote sensing, satellite radar, multitemporal analysis, deep-learning representations, and remote-sensing data fusion into one traceable workflow for small-area research. Operational inputs remain satellite-derived only. No ground survey, GPR, ERT, gravity, UAV, or other field sensor is part of the operating pipeline.

This pipeline currently detects and organizes *surface indicators*: Sentinel-2 multispectral contrasts and Sentinel-1 GRD backscatter. Spaceborne deformation detection is deferred until a validated SLC InSAR processing chain is implemented and independently checked. It does not image underground cavities, estimate cavity depth, or claim a 20-25 m detection capability.

## Method families and implementation status

| Method family | Existing project component | Role in integrated workflow | Important limit |
|---|---|---|---|
| Multispectral optical | `analyze-optical-raster.py` | NDVI, NDWI, NDBI, BSI; target/context contrasts; SCL cloud/shadow mask | Surface reflectance only; indices are correlated |
| SAR backscatter | `analyze-sar-raster.py` | Sentinel-1 VV/VH, dB, ratio, target/context contrast | Backscatter is not deep subsurface imaging |
| Radar mission discovery | `discover-radar-missions.py` | NISAR/BIOMASS metadata discovery | Catalog metadata is not raster analysis |
| Sentinel-1 SLC InSAR discovery | `discover-sentinel1-slc-network.py` | CDSE STAC IW SLC scene discovery and same-relative-orbit pair candidates | Metadata-only; no SLC download, interferogram, phase unwrapping or displacement estimate |
| Radar physics screening | `radar-propagation-physics.py`, `layered-radar-propagation.py` | Conditional propagation and attenuation sensitivity | Idealized physics; not a satellite echo/SNR detector |
| Multitemporal analysis | `run-temporal-aoi.py`, `temporal-evidence-quality.py` | Recurrence of optical and SAR surface contrasts | Not an independent sensor; not cavity evidence |
| Deep learning | `extract-prithvi-features.py` | Prithvi-EO-2.0 HLS contextual embeddings | Embeddings are not cavity predictions; model requires its checkpoint and aligned HLS input |
| Cross-sensor quality | `cross-sensor-comparability.py` | Resolution, time, registration, processing, quality and uncertainty gates | A comparison is allowed only for the same physically justified observable |
| Integrated evidence | `multimodal-satellite-evidence.py` | Traceable family-level ledger, missing-evidence handling, fusion guardrails | No scalar fusion score or cavity probability |
| Unsupervised multispectral screening | `analyze-multispectral-anomalies.py` | PCA residual, global RX, Isolation Forest, LOF, One-Class SVM, K-means, DBSCAN and descriptive LISA maps | Context-relative surface anomalies only; no validated cavity classifier or calibrated thresholds |

## Historical and modern research methods adopted
- **Sarah Parcak-style archaeological remote sensing:** multi-season vegetation/soil marks, spectral contrast, contextual landscape patterns, anomaly mapping and human review. This is adapted for surface proxies, not assumed to identify a deep void.
- **Lasaponara and Masini:** multispectral and multi-source archaeological remote sensing, spectral transformations, PCA, clustering and anomaly screening; candidate patterns remain hypotheses.
- **Cigna and Tapete:** satellite SAR for archaeological prospection and heritage monitoring; radar geometry, acquisition modes and coherence/quality are retained.
- **Gaber et al. (2013), Western Desert Egypt:** ALOS/PALSAR full-polarimetric descriptors and edge geometry are a research reference for buried-feature signatures under exceptionally dry sand. Their target was a wall/foundation-like feature with GPR context around 1.5 m, not a deep cavity. Full polarimetry is not inferred from Sentinel-1 GRD.
- **Sinkhole Scanner / modern InSAR literature:** temporal surface deformation patterns may support candidate surface-subsidence screening where suitable coherent SAR time series exist. This is not direct cavity imaging.
- **2025-2026 AI studies:** use segmentation/representation-learning methods as methodological precedents only. A tell-site model, sinkhole-surface classifier or Prithvi embedding is not a trained detector for a 10 m-wide cavity at depth.

## Integrated execution sequence
1. Acquire satellite products only after a user-approved AOI and date range exist.
2. Preserve each product's native effective resolution, pixel spacing, processing level, acquisition time, orbit/geometry and quality masks.
3. Run optical indices and SAR backscatter as separate sensor-family analyses.
4. Run multitemporal recurrence within each family; do not count time steps as independent sensors.
5. Run optional foundation-model embeddings only when model/checkpoint, input sensor, pretraining domain and aligned input are documented.
6. Create a per-observation evidence ledger. Missing metadata remains missing and is not imputed.
7. Apply cross-sensor comparability gates only to observations with a shared, physically justified comparison key. NDVI and VV backscatter are not directly comparable measurements.
8. Report concordance, discordance, non-comparability and not-observable explicitly. Never sum correlated indices as independent votes.
9. Produce a candidate surface-anomaly dossier with citations, uncertainty, confounders and rejected evidence. Human scientific review is required.

## Current implementation boundary (important)
The workflow now automatically converts each temporal Sentinel-1/2 report into a multimodal evidence input and writes a family-level evidence ledger as a GitHub Actions artifact, and persists the versioned ledger JSON in the existing `satellite_research.observations` table using an idempotent observation key. The current adapter deliberately records exact acquisition time, co-registration error, product-specific registration tolerance, and bounded uncertainty as unavailable because the current Process API workflow does not emit them. Such observations are retained with explicit quality gaps and are not eligible for cross-sensor comparison.

Operationally integrated today:
- Sentinel-2 multispectral indices and Sentinel-1 IW GRD VV/VH backscatter.
- Multi-period optical and SAR contrast recurrence.
- Evidence ledger and strict family-level counting, wired into the multi-temporal GitHub Actions workflow.
- Optional Prithvi feature extraction exists as a separate workflow/script, but it is not yet automatically invoked by the current temporal job.

Not yet operationally integrated:
- A dedicated Sentinel-1 SLC InSAR time-series processor for line-of-sight deformation.
- Full-polarimetric decomposition (the current Sentinel-1 IW GRD input is dual-polarization VV/VH, not full-pol ALOS/PALSAR).
- PCA/unsupervised multispectral anomaly mapping as a separate validated processor.
- A target-specific deep-learning classifier or segmentation model trained and independently validated on small underground cavities. No such labels or model are currently available.

## Unsupervised multispectral screening (new implementation)
The temporal GitHub Actions workflow now runs a separate Sentinel-2-only unsupervised screening step for each acquired period. It uses B02/B03/B04/B08/B11 and excludes SCL classes outside 2, 4, 5 and 6. It writes separate GeoTIFF maps for PCA reconstruction residual, regularized global RX statistic, Isolation Forest, Local Outlier Factor, One-Class SVM, K-means clusters, DBSCAN clusters and descriptive local Moran's I calculated on the RX map.

The algorithms are intentionally not fused: their scores have different meanings and scales. Hyperparameters and minimum sample counts are software heuristics, not calibrated thresholds. LISA has no permutation p-values in this version. The target's valid pixel count is reported independently; if fewer than nine valid pixels remain, the target is `not_observable` even when context maps can be computed. The nine-pixel floor is an internal conservative workflow gate, not a universal sensor law. Context anomaly maps cannot be reinterpreted as a detection inside the target.

The evidence ledger now retains observations missing native effective resolution with an explicit `quality_gaps` entry and `insufficient_metadata` status instead of dropping them. Such observations remain ineligible for cross-sensor comparisons.

Scientific basis added to the RAG includes the Racetin & Krtalić systematic review of hyperspectral anomaly detection (2021), the Landsat desertification study comparing OCSVM/Isolation Forest/LOF (2024), Goovaerts et al. on PCA/geostatistics/LISA (2005), Leichtle et al. on PCA plus K-means for VHR change detection (2017), and Landsat OLI RX gas-flaring screening (2023). Their domains are not cavity ground truth and no reported accuracy is transferred to this project.

These are explicit next engineering stages, not silently assumed capabilities. Thermal satellite products may be investigated as contextual surface indicators later, but their coarse spatial support is unlikely to resolve a 1–10 m target.


## Sentinel-1 SLC InSAR discovery and HyP3 planning (new metadata-only stages)
The temporal workflow now queries the Copernicus Data Space STAC collection `sentinel-1-slc` and records IW SLC scene metadata. It proposes candidate pairs only when exact acquisition times, relative orbit, orbit direction and VV polarization are compatible, with an initial 6–48 day temporal-baseline filter. This is a catalogue-screening heuristic, not a universal InSAR baseline criterion. Missing relative orbit metadata is never inferred from absolute orbit numbers.

The output is a discovery report, not an InSAR result. A second step creates an ASF HyP3 job plan from compatible pair candidates. It validates ESA IW SLC product IDs and chronology, requests full-scene 10x2 processing options, and records the product's 40 m pixel spacing and 80 m output resolution. A separate submission adapter is available only through explicit manual workflow inputs, a 60-day NASA Earthdata bearer token stored as a GitHub secret, acknowledgement of public job visibility, and acknowledgement that the 1–10 m target is below the product resolution. Submission is limited to one pair and does not wait for completion or download results. Default remains no submission. Each pair retains a null perpendicular baseline and explicit false values for precise-orbit verification, co-registration, coherence assessment and interferogram generation. The next processor must verify SAFE product mode/swath/bursts, precise orbits, perpendicular baselines, TOPS/ESD co-registration, coherence, DEM phase removal, filtering, phase unwrapping, atmospheric/orbital corrections, network redundancy and reference stability.

Sentinel-1 IW SLC has about 22.5–22.7 m azimuth resolution even though azimuth pixel spacing is about 14.1 m; pixel spacing is not resolution. Therefore a target side below this azimuth resolution is marked `not_observable_at_target_scale`. The resulting InSAR product, if later built, can only describe line-of-sight surface deformation; it cannot directly image a cavity or measure its depth.

## HyP3 resolution and privacy boundary\nASF HyP3 full-scene InSAR 10x2 products have 40 m pixel spacing and 80 m output resolution. The 1–10 m target is therefore explicitly not observable at this product scale. HyP3 Burst InSAR can reach 20 m pixel spacing at 40 m resolution, which still cannot isolate the target. HyP3 Basic requires Earthdata Login, has a documented free monthly credit allocation, exposes job metadata publicly to other HyP3 users, and most products expire after 14 days. No job is submitted without a separate user-triggered and explicitly approved operation. See `docs/INSAR_HYP3_FEASIBILITY.md`.\n\n## Why the integration does not produce a fused probability
Optical vegetation indices, SAR backscatter, InSAR displacement and foundation-model embeddings represent different observables and have different error structures. Without independent labelled positive/negative sites and calibrated likelihood models, a weighted sum would create false precision. The current ledger therefore reports availability and quality by family, not a probability.

## Core confounders to track
Rainfall/soil moisture, vegetation phenology, surface roughness, cultivation, land-cover change, construction/loading, groundwater change, lithology, atmospheric/ionospheric delay, orbit geometry, layover/shadow, temporal decorrelation, speckle, cloud/shadow masking and acquisition-time mismatch.

## Scientific references
- Parcak, S. (2009). *Satellite Remote Sensing for Archaeology*. Routledge.
- Lasaponara, R. & Masini, N. (eds.) (2012). *Satellite Remote Sensing: A New Tool for Archaeology*. Springer.
- Cigna, F. et al. (2024). Exploiting satellite SAR for archaeological prospection and heritage site protection. DOI: 10.1080/10095020.2023.2223603.
- Sommervold, O., Gazzea, M. & Arghandeh, R. (2023). A Survey on SAR and Optical Satellite Image Registration. DOI: 10.3390/rs15030850.
- Ye et al. (2021). Improving Co-Registration for Sentinel-1 SAR and Sentinel-2 Optical Images. DOI: 10.3390/rs13050928.
- Gaber et al. (2013). Near-surface imaging of a buried foundation in the Western Desert, Egypt, using space-borne and ground penetrating radar. DOI: 10.1016/j.jas.2012.12.019.
- Kulshrestha, Chang & Stein (2021). Sinkhole Scanner. DOI: 10.3390/rs13152906.
- Buławka et al. (2026). Multitemporal multisource satellite data and AI for ancient irrigation mapping. DOI: 10.1002/arp.70053.
- Chiricallo et al. (2026). Deep Learning Enables the Automatic Mapping of Tell Sites on Satellite SAR Products. DOI: 10.3390/rs18132255.
- Li et al. (2022). Review of the SBAS InSAR Time-series algorithms, applications, and challenges. DOI: 10.1016/j.geog.2021.09.007.
- Hogenson et al. (2020). HyP3 cloud-native SAR processing infrastructure. DOI: 10.5281/zenodo.4646138.\n- Zhang Yunjun, Fattahi & Amelung (2019). Small baseline InSAR time series analysis: Unwrapping error correction and noise reduction (MintPy). DOI: 10.1016/j.cageo.2019.104331.
- Li et al. (2019). Time-series InSAR ground deformation monitoring: Atmospheric delay modeling and estimating. DOI: 10.1016/j.earscirev.2019.03.008.
- Higgins & Wdowinski (2025). InSAR Detection of Slow Ground Deformation: Taking Advantage of Sentinel-1 Time Series Length in Reducing Error Sources. DOI: 10.3390/rs17142420.
- Hrysiewicz, Wang & Holohan (2023). EZ-InSAR: An easy-to-use open-source toolbox for mapping ground surface deformation using satellite InSAR. DOI: 10.1007/s12145-023-00973-1. This integrates ISCE, StaMPS and MintPy and reports substantial compute requirements in its case studies.
- Copernicus Data Space STAC documentation: https://documentation.dataspace.copernicus.eu/APIs/STAC.html.
- Copernicus Sentinel-1 product definition (IW SLC resolution and pixel spacing): https://sentiwiki.copernicus.eu/__attachments/1673968/S1-RS-MDA-52-7440-Sentinel-1-Product-Definition-2025-2.8.pdf.

The bibliography/RAG registry contains further studies and limitations. Metadata/abstract summaries do not imply full-text ingestion or model fine-tuning.

## Tests
Run: `python -m unittest discover -s tests -p 'test_*.py' -v`
Synthetic fixtures validate software contracts only. They are not training data, labelled ground truth, or detection-performance evidence.


## Evidence-ledger persistence
The temporal persistence step validates the ledger method version and requires the numeric fusion score, cavity probability and depth estimate to remain explicitly null. It then stores the complete ledger JSON as `multimodal_surface_evidence_ledger` in the existing observations table. No duplicate table or migration is needed. The stable key includes the AOI identity and temporal range so reruns update the same ledger record rather than creating duplicate evidence. This stores provenance and quality states; it does not imply that a real AOI acquisition or analysis has already been executed.
