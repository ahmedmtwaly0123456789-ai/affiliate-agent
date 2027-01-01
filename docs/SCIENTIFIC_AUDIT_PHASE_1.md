# Scientific Audit — Phase 1: Evidence and Claim Traceability

Status: **IN PROGRESS — preliminary audit only**  
Audit date: 2027-01-01  
Repository: `ahmedmtwaly0123456789-ai/affiliate-agent`  
Scope: verify whether existing satellite-research modules make claims that are supported by traceable scientific sources and whether those sources are transferable to the stated target (area <= 100 m²; requested depth 20–25 m; satellite-only; urban/residential settings included).

## 1. Audit rule

No algorithm, threshold, sensor capability, depth claim, probability, training label, or operational workflow is scientifically approved merely because it exists in code or in the literature registry. Approval requires:

1. An identifiable primary paper or authoritative product specification.
2. Verification of the actual paper/specification, not only a title or an unverified abstract summary.
3. A match between the source's sensor, frequency, product, environment, target type, target dimensions/depth, and validation design and the proposed use.
4. Explicit recording of limitations and competing explanations.
5. A status: `supported_within_scope`, `supported_but_not_transferable`, `engineering_heuristic_unvalidated`, `hypothesis_only`, or `unsupported_do_not_use`.

A CI pass establishes software/test consistency only. It is not scientific validation.

## 2. Repository and RAG inventory verified

- Literature registry: `data/research/satellite_literature_registry.json`, schema 2.0, **99 records**.
- Generated corpus: `data/research/scientific_knowledge_chunks.jsonl`, **472 chunks**.
- Chunk distribution: 99 overview, 99 limitations, 99 search-term, 44 methodology, 53 findings, 78 system-application chunks.
- Registry status audit: 45 records are explicitly `metadata_or_abstract_only`; other records have mixed access states, including open-access full text available but not ingested. Therefore record count is not equivalent to full-text review count.
- Retrieval implementation: `lib/scientific-knowledge.js` performs tokenization, a fixed synonym expansion, weighted field-token overlap and lexical ranking. It does **not** implement embedding/vector semantic retrieval, a reranker, or a retrieval-evaluation benchmark. This is a lexical literature lookup/RAG foundation, not evidence that every engineering decision has been grounded in retrieved papers.
- Chunk metadata preserves DOI/URL, evidence class, sensor/platform, target, limitations, and citation-required flag. The current index does not itself demonstrate that a particular code change retrieved and cited a source before implementation.

## 3. Primary-source checks completed in this audit

### 3.1 Sentinel-1 IW GRD resolution versus a 10 m target

**Source:** Copernicus Sentinel-1 product specification / SentiWiki IW GRD detailed characteristics: https://sentiwiki.copernicus.eu/web/s1-products and product-definition document (2025): https://sentinels.copernicus.eu/documents/247904/685211/Sentinel-1

The IW GRD High Resolution product is specified at approximately 20.3–20.5 m range by 22.5–22.6 m azimuth spatial resolution, while pixel spacing is 10 m × 10 m. The 10 m sampling grid must not be represented as 10 m independent spatial resolution.

**Audit result:** the repository's separation of pixel spacing from effective/native resolution is scientifically and technically necessary. Sentinel-1 IW GRD cannot provide within-target spatial resolution for a 10 m × 10 m feature. It can only provide broader surrounding context at that scale. This does not rule out all indirect regional context, but it rules out a claim of resolved target geometry from this product.

**Status:** `supported_within_scope` for the resolution distinction; `unsupported_do_not_use` for any 10 m target-resolution claim based only on 10 m pixel spacing.

### 3.2 Sentinel-2 MSI band resolution

**Source:** Copernicus Data Space Sentinel-2 documentation: https://documentation.dataspace.copernicus.eu/Data/Sentinel2.html ; ESA Sentinel-2 User Handbook: https://sentinels.copernicus.eu/documents/247904/685211/Sentinel-2_User_Handbook.pdf

MSI has 13 bands: four at 10 m, six at 20 m and three at 60 m. The 10 m bands do not resolve sub-pixel features simply because a target has a 10 m equivalent width; geolocation, mixed pixels, point-spread effects and sampling geometry still matter.

**Audit result:** native-grid preservation and disclosure of the original band resolution are required. Resampling SCL or other QA layers for masking does not create spectral resolution. Sentinel-2 optical indices are surface reflectance descriptors, not direct underground observations.

**Status:** `supported_within_scope` for band-resolution metadata and QA-only resampling distinction; `unsupported_do_not_use` for direct cavity/depth claims from optical indices.

### 3.3 Egyptian satellite radar buried-feature case: Gaber et al. (2013)

**Primary paper:** Ahmed Gaber et al., “Near-surface imaging of a buried foundation in the Western Desert, Egypt, using space-borne and ground penetrating radar,” *Journal of Archaeological Science* 40 (2013), 1946–1955. DOI: https://doi.org/10.1016/j.jas.2012.12.019

The publisher abstract reports ALOS/PALSAR L-band full-polarimetric interpretation of a buried geometric target beneath dry sand; the interpreted enclosing area was about 500 m² and an internal circular feature about 53 m². Optical imagery and field investigation were used to assess surface conditions. The paper explicitly states that radar alone could not determine whether the features were on or below the surface. GPR profiles were used as external validation and showed responses at about 1.5 m depth.

**Audit result:** this is a relevant Egyptian precedent for a *near-surface buried man-made foundation under dry sand*, not evidence for a natural cavity, a 20–25 m depth, an urban target, or satellite-only depth estimation. The 53 m² internal feature must not be reported as a satellite-resolved 53 m² cavity. The GPR validation in the paper is not an operational sensor in this project.

**Status:** `supported_but_not_transferable` to the project's deep-cavity target; useful as a carefully bounded analogue only.

### 3.4 L-band desert penetration: Xiong, Muller & Li (2017)

**Primary paper:** “The Application of ALOS/PALSAR InSAR to Measure Subsurface Penetration Depths in Deserts,” *Remote Sensing* 9(6), 638 (2017). DOI: https://doi.org/10.3390/rs9060638

The study compares ALOS/PALSAR L-band and SRTM C-band products in hyper-arid eastern Sahara conditions. It reports an L-band InSAR DEM approximately 1–2 m lower than the C-band SRTM DEM over sandy-covered areas and interprets this as evidence of penetration. The authors discuss coherence, unwrapping, baseline, atmospheric and external-error limitations.

**Audit result:** this supports a conditional, regional L-band penetration phenomenon in very dry desert cover. It is not a direct measurement of the depth of an isolated cavity, and it provides no evidence of 20–25 m detection through wet clay or typical urban ground.

**Status:** `supported_but_not_transferable` to a 20–25 m cavity claim.

### 3.5 Sinkhole Scanner: Kulshrestha, Chang & Stein (2021)

**Primary paper:** “Sinkhole Scanner: A New Method to Detect Sinkhole-Related Spatio-Temporal Patterns in InSAR Deformation Time Series,” *Remote Sensing* 13(15), 2906 (2021). DOI: https://doi.org/10.3390/rs13152906

The method fits spatio-temporal deformation patterns using coherent scatterers and was tested on simulated data and real Sentinel-1A SLC data in Ireland. The authors state that it is designed to detect large sinkholes with high efficiency and small sinkholes with lower efficiency. It detects deformation patterns associated with sinkhole activity, not the underground cavity itself.

**Audit result:** a possible future surface-deformation research branch, only after the required time-series, coherent-scatterer and independent validation conditions are met. It cannot be treated as a detector of an intact cavity or as a 10 m / 25 m depth method.

**Status:** `supported_but_not_transferable` to direct cavity detection.

### 3.6 Residential tunnel monitoring: Karunathilake et al. (2024)

**Primary paper:** “Tunnel-induced land subsidence assessment in a densely populated residential area using Sentinel-1 PS-InSAR,” *Discover Geoscience* (2024). DOI: https://doi.org/10.1007/s44288-024-00086-2

The study used Sentinel-1 ascending and descending repeat-pass observations and a PS-InSAR time-series/stacking approach at a large tunnel-construction site in Tokyo. It reported surface displacement and compared results with conventional level-survey measurements. The paper explains that single-track InSAR measures only the LOS projection; multiple viewing geometries were used to estimate vertical and east-west components.

**Audit result:** relevant to residential *surface deformation monitoring* when a sufficiently long coherent time series and independent validation exist. It does not image a tunnel or cavity, does not infer cavity depth from the surface signal, and is not evidence that a small isolated 100 m² target can be localized.

**Status:** `supported_within_scope` for an indirect surface-deformation monitoring branch; `unsupported_do_not_use` for direct cavity/depth inference.

### 3.7 HyP3 reference point and LOS interpretation

**Authoritative processing reference:** Alaska Satellite Facility HyP3 InSAR Product Guide: https://hyp3-docs.asf.alaska.edu/guides/insar_product_guide/

The guide states that displacement is relative to a reference point, that the default highest-coherence pixel is not guaranteed to be stable, and that a suitable reference requires site knowledge. It documents subtracting the selected reference-pixel displacement from the LOS map. It also cautions against drawing conclusions from a single interferogram and recommends time-series approaches.

**Audit result:** the mathematical idea behind common-reference subtraction in `scripts/rereference-hyp3-los-stack.py` is documented by the processor guide. However, a user-supplied attestation field is not independent scientific verification by the software. Coherence is not proof of geological stability. The output remains relative LOS displacement. The subsequent time-series workflow still needs a verified common-reference input contract, atmospheric/error treatment, network diagnostics, and independent validation.

**Status:** `supported_within_scope` for relative re-referencing as a processing operation; not sufficient for a validated deformation time series.

## 4. Preliminary implementation findings — no scientific approval implied

| Component | Observed implementation | Preliminary audit status |
|---|---|---|
| `satellite-evidence-gate.py` | Uses square-equivalent side = sqrt(area), then a native-resolution limit of side/3 | `engineering_heuristic_unvalidated`: no primary source has yet been identified that validates this one-third rule as a detectability law. It must not be presented as a physical detection criterion. |
| `temporal-evidence-quality.py` | Defaults to 4 periods, 3 recurrent periods and robust-z threshold 2.0; rejects overlapping intervals | `engineering_heuristic_unvalidated`: these numerical thresholds have not yet been tied to a peer-reviewed calibration study. Non-overlapping date ranges alone do not establish statistical independence or remove temporal autocorrelation. |
| `urban_context_builder.py` | NDVI/NDWI/NDBI/BSI rule-based classes with fixed thresholds 0.15, 0.25, 0.35, 0.05 | `engineering_heuristic_unvalidated`: the index formula families are established, but these exact thresholds are not yet locally validated for the study environment. The code itself correctly labels classes as candidates and requires local validation. |
| `urban_sar_quality_masks.py` | Optional coherence threshold defaults to 0.35; layover/shadow are reported as unavailable/approximations without geometry | `engineering_heuristic_unvalidated` for the default threshold; geometry limitation is appropriately disclosed. |
| `rereference-hyp3-los-stack.py` | Subtracts LOS at operator-supplied common reference point | Processing equation supported by ASF guide; stability remains operator-attested, not independently proven by the script. |
| `validate-hyp3-los-stack.py` | Checks raw HyP3 products and requires compatible grids/reference metadata; does not invert time series | Compatibility validation only. Its current input contract must be audited against the separate common-reference corrected outputs before it is used downstream. |

## 5. Immediate scientific stop conditions

Until later audit stages establish appropriate evidence, the following claims/actions are prohibited:

- No claim that Sentinel-1 IW GRD 10 m pixel spacing resolves a 10 m target.
- No claim that Sentinel-2 indices reveal an underground cavity or determine its depth.
- No transfer of hyper-arid desert L-band penetration to wet clay, urban fill, or a 25 m-deep target.
- No transfer of a tunnel-induced surface deformation model into direct cavity detection.
- No cavity labels or depth labels generated from surface proxies, synthetic-only examples, or Prithvi embeddings.
- No numeric cavity probability or 20–25 m depth estimate from the current satellite evidence ledger.
- No weakening of spatial/temporal evidence gates merely to make the target appear observable.
- No real HyP3 submission, paid processing, or data acquisition without the required explicit authorization.

## 6. Remaining audit work

This is not the completed audit. The next audit passes must inspect every production script, workflow, threshold, data adapter, RAG record and persistence path, and build a claim-to-source-to-code matrix. Priority items:

1. Verify all registry records against publisher/DOI metadata and classify full-text versus abstract-only evidence.
2. Audit every sensor-specific product/resolution/calibration assumption, including Sentinel-1 SLC/GRD, Sentinel-2 L2A/SCL, HLS and DEM.
3. Audit all statistical thresholds and spatial sampling rules against primary literature; replace unsupported numbers only after validation evidence exists.
4. Audit the InSAR pair-network, common-reference correction and time-series inversion design against ASF/MintPy and peer-reviewed InSAR literature.
5. Audit urban SAR geometry, thermal and optical confounders with primary sources.
6. Audit synthetic data and self-supervised learning claims, data splits, leakage controls and sim-to-real validation.
7. Audit Prithvi input normalization, band order, temporal embeddings and pooling against the model paper and official model implementation.
8. Audit RAG retrieval quality, source provenance, citation enforcement and evaluation.
9. Only after the audit identifies a source-supported correction should code be changed; every correction must cite its scientific basis in the PR.

## 7. Verified sources

- Copernicus Sentinel-1 product characteristics: https://sentiwiki.copernicus.eu/web/s1-products
- Sentinel-1 product definition: https://sentinels.copernicus.eu/documents/247904/685211/Sentinel-1
- Copernicus Sentinel-2 documentation: https://documentation.dataspace.copernicus.eu/Data/Sentinel2.html
- ESA Sentinel-2 User Handbook: https://sentinels.copernicus.eu/documents/247904/685211/Sentinel-2_User_Handbook.pdf
- Gaber et al. (2013): https://doi.org/10.1016/j.jas.2012.12.019
- Xiong et al. (2017): https://doi.org/10.3390/rs9060638
- Kulshrestha et al. (2021): https://doi.org/10.3390/rs13152906
- Karunathilake et al. (2024): https://doi.org/10.1007/s44288-024-00086-2
- ASF HyP3 InSAR Product Guide: https://hyp3-docs.asf.alaska.edu/guides/insar_product_guide/
