# Scientific Audit — Phase 2: Sentinel-2 Radiometry and Urban Index Heuristics

## Audit status

This is a source-verification report, not an approval to run a geological detector. No production code, thresholds, or training labels are changed in this phase. Findings are classified as:

- `supported_within_scope`: the source supports the stated technical operation.
- `engineering_heuristic_unvalidated`: a configurable screening choice without site-specific calibration evidence.
- `implementation_risk_requires_dataset_check`: source requirements are clear, but actual provider metadata/data must be inspected before deciding whether the implementation violates them.
- `unsupported_do_not_use`: a claim is not supported for the intended use.

## 1. Sentinel-2 L2A reflectance calibration

### Primary-source requirements

The Copernicus Sentinel-2 product documentation states that Processing Baseline 04.00, deployed on 25 January 2022, introduced a band-dependent BOA radiometric offset. For non-zero DN values, L2A surface reflectance is:

`SR_i = (DN_i + BOA_ADD_OFFSET_i) / QUANTIFICATION_VALUE_i`

The offset and quantification value are recorded in product metadata. The Copernicus SentiWiki further identifies DN=0 as NoData and explains the per-band metadata fields. The June 2023 Copernicus Data Quality Report gives the same conversion and notes the offset value used in that baseline family.

Sources:
- Copernicus SentiWiki, Sentinel-2 Products, Level-2A products and PB 04.00 radiometric offset: https://sentiwiki.copernicus.eu/web/s2-products
- Copernicus Sentinel-2 MSI L2A Data Quality Report, June 2023: https://sentinels.copernicus.eu/documents/d/sentinel/ompc-cs-dqr-002-05-2023-i62r0-msi-l2a-dqr-june-2023
- Copernicus Sentinel-2 Products Specification Document, Issue 15.1 (2025): https://sentinels.copernicus.eu/documents/d/sentinel/sentinel-2-products-specification-document-15_1
- Microsoft Planetary Computer STAC/raster metadata conventions should be checked against the actual selected item's asset metadata, not assumed from a generic catalog description.

### Repository trace

- `scripts/ingest-sentinel2-cog-windows.py`, `resolve_reflectance_calibration`: reads `raster:bands[0].scale` and `offset`; if absent, accepts explicit `reflectance_scale_factor` and `reflectance_offset` from AOI configuration.
- The script records whether each value came from `stac_raster_bands` or `explicit_config_fallback`, then applies `data * scale + offset`.
- `scripts/run-sentinel2-multi-aoi-intake.py` propagates optional scale/offset configuration to each ingestion task.
- `data/learning/ADAPTER.md` contains an illustrative `scale_factor: 0.0001` example. That scale-only example is not sufficient as a universal conversion rule for all L2A processing baselines.

### Finding

**Status: `implementation_risk_requires_dataset_check`.**

The ingestion function is structurally capable of applying both scale and offset when those values are present in the STAC raster metadata or explicit configuration. However, the audit has not yet inspected the actual STAC item assets and processing-baseline metadata for every scene used by the pipeline, nor verified that every configured fallback is matched to that scene's baseline.

For PB 04.00 and later products, using scale=0.0001 with offset=0 instead of the product's BOA offset would yield systematically shifted reflectance values (the documented -1000 DN offset corresponds to -0.1 reflectance when QUANTIFICATION_VALUE=10000). This can alter normalized indices and temporal comparisons. This is a conditional risk, not proof that all existing ingested samples are wrong.

**Required verification before any code correction or scientific use:**
1. Retrieve representative actual Sentinel-2 STAC items from the exact collection/provider used by the workflow.
2. Record item ID, processing baseline, asset `raster:bands` scale/offset, nodata and data type for B02/B03/B04/B08.
3. Compare provider asset metadata conversion against the official product metadata equation for the same scene.
4. Test pre-PB04 and PB04+ scenes, including DN=0 handling and negative reflectance cases.
5. Inspect existing NPZ sidecars and frozen dataset manifests to establish which calibration values were applied to historical samples.
6. Do not retrain or combine historical samples until their calibration provenance is verified. Do not retroactively alter frozen dataset versions.

No calibration code has been changed in this audit phase.

## 2. Urban spectral indices

### Formula-level evidence

The index formula families used by the urban-context module are established remote-sensing descriptors:

- NDVI: (NIR - Red) / (NIR + Red), commonly attributed to Rouse et al. (1974).
- McFeeters NDWI: (Green - NIR) / (Green + NIR), introduced for open-water delineation (McFeeters, 1996). This is distinct from Gao's 1996 vegetation-liquid-water NDWI, which uses NIR and SWIR.
- NDBI: (SWIR - NIR) / (SWIR + NIR), introduced for built-up area mapping by Zha, Gao & Ni (2003).
- BSI: the red/SWIR versus NIR/blue normalized contrast is a published bare-soil index family; the exact band convention and source must be fixed in project metadata when adopted.

Sources:
- McFeeters, S.K. (1996), “The use of the Normalized Difference Water Index (NDWI) in the delineation of open water features,” International Journal of Remote Sensing, DOI: https://doi.org/10.1080/01431169608948714
- Gao, B.-C. (1996), “NDWI—A normalized difference water index for remote sensing of vegetation liquid water from space,” Remote Sensing of Environment, DOI: https://doi.org/10.1016/S0034-4257(96)00067-3
- Zha, Y., Gao, J. & Ni, S. (2003), “Use of normalized difference built-up index in automatically mapping urban areas from TM imagery,” International Journal of Remote Sensing, DOI: https://doi.org/10.1080/01431160304987
- Rouse et al. (1974), original NDVI reference: https://ntrs.nasa.gov/citations/19740022614
- Copernicus Sentinel-2 band resolutions and Level-2A processing: https://sentiwiki.copernicus.eu/web/s2-products

### Repository trace and finding

`scripts/urban_context_builder.py` computes NDVI, green-NIR NDWI, NDBI and a BSI-like red/SWIR/NIR/blue expression. It uses fixed screening cutoffs (including NDWI 0.15, NDVI 0.25/0.35, NDBI 0.05 and BSI 0.05) and labels outputs as preliminary candidate classes.

- Formula families: `supported_within_scope` as surface spectral descriptors, subject to exact band mapping and reflectance calibration.
- Exact numeric cutoffs: `engineering_heuristic_unvalidated`. The cited foundational papers establish index definitions/use cases, not universal thresholds for Assiut/Egypt, dense residential surfaces, roofs, concrete, bare soil, shadows, or mixed 10 m pixels.
- Built-up class: not a building-footprint detector. Confusion among roofs, concrete, dry soil, and mixed pixels remains expected.
- None of these indices is direct evidence of a cavity, metal body, underground geometry, or depth.

No thresholds have been changed. The existing requirement for local visual/independent validation must remain.

## 3. SAR coherence cutoff

Repository trace: `scripts/urban_sar_quality_masks.py` defaults `coherence_min=0.35` and uses it as a quality-screening threshold when a co-registered coherence raster is supplied.

**Status: `engineering_heuristic_unvalidated`.**

Coherence depends on acquisition geometry, temporal and perpendicular baselines, land-cover change, processing, window size, noise, and local scattering conditions. The audit has not identified a peer-reviewed source establishing 0.35 as a universal acceptance threshold for the intended urban application. It must remain a configurable exploratory mask threshold, not a scientifically validated quality boundary or subsurface indicator. The script's restrictions against generating coherence from GRD amplitude alone and against claiming underground detection remain appropriate.

## 4. What is not approved by this phase

- No fixed NDVI/NDWI/NDBI/BSI cutoff is approved as a universal land-cover classifier.
- No coherence threshold is approved as universal.
- No Sentinel-2 reflectance conversion is approved solely from acquisition date or a generic scale factor; processing baseline and per-band metadata control the conversion.
- No index, SAR backscatter, or coherence output is evidence of cavity depth or metal detection.
- No model training or dataset versioning should proceed using unverified historical reflectance calibration.

## 5. Next audit actions

1. Inspect actual Planetary Computer STAC items and asset metadata for all selected scenes, including processing baseline and per-band calibration.
2. Audit existing NPZ metadata and dataset versions for calibration provenance and potential PB04 offset omissions.
3. Audit BSI formula provenance and pin the exact intended variant.
4. Review primary studies on urban index threshold transferability and confusion matrices; do not adopt a threshold from a different region without local validation.
5. Audit InSAR coherence, baseline, unwrapping masks, reference-point selection and time-series inversion against ASF documentation and primary methods papers.
6. Continue the claim-to-source-to-code matrix before any implementation correction.

## 6. Audit decision

This phase identifies a specific, testable calibration risk in the Sentinel-2 intake path and confirms that urban-index/coherence cutoffs are heuristic. It does not conclude that existing samples are miscalibrated; that requires scene-level metadata and sidecar inspection. No production code or threshold was modified.
