# Verified Project Stage Register

Audit date: 2027-01-01
Repository: `ahmedmtwaly0123456789-ai/affiliate-agent`
Purpose: record implementation evidence separately from data acquisition, scientific validation, and claims about subsurface detection.

## Rules for declaring a stage complete

A stage is not complete because a script or workflow exists, because a unit test passes, or because GitHub Actions is green. Completion requires all relevant gates:
1. **Implementation:** code, configuration, and tests exist.
2. **Execution:** the intended workflow actually ran to completion.
3. **Data evidence:** expected source assets or database records exist and can be counted/verified.
4. **Quality/provenance:** source metadata, native resolution, calibration, QA masks, dates, and processing lineage are preserved.
5. **Scientific validity:** the output is supported for the stated sensor, target, environment, and inference. Software tests do not satisfy this gate.

Use statuses: `verified`, `partially_verified`, `blocked`, `not_run`, and `not_scientifically_established`.

## Why Sentinel-2 is included

Sentinel-2 is an optical surface-observation source. It is included as a baseline source for:
- multi-date surface reflectance and land-cover context;
- vegetation, open-water/moisture-related, built-up and bare-soil spectral descriptors;
- changes in roofs, roads, construction, exposed soil, vegetation and other urban surface conditions;
- cloud/shadow screening and temporal context for interpreting other sensors.

It is **not** included because it can see a cavity or metal body underground. Its four 10 m bands, six 20 m bands and three 60 m bands have native spatial supports that are much larger than many target details. A 100 m² square is only 10 m on each side, so a 10 m band provides approximately one nominal sample across that width, before geolocation error, point-spread/mixed-pixel effects and surrounding materials. It cannot resolve the internal shape of the target. Sentinel-2 observations can only contribute surface-proxy/context evidence and confounder analysis. They cannot establish a 20–25 m depth or prove a void.

Sentinel-2 is therefore one input in a multi-sensor research design, not the principal proof channel. It is useful because it provides repeat optical observations and consistent spectral context, not because its wavelength penetrates to the target.

## Current verified status

| Stage | Implementation evidence | Execution/data evidence | Status |
|---|---|---|---|
| 1. Scientific literature and RAG | Registry and chunk corpus exist; retrieval is lexical token/synonym ranking | Current registry contains 107 records and 472 chunks; 45 records are metadata/abstract-only | `partially_verified` |
| 2. Spatial observability and evidence gates | Observability, cross-sensor comparability, surface anomaly and evidence-gate scripts/docs exist | CI checks software; no target-specific real-product evidence yet | `partially_verified` |
| 3. Sentinel-2 private intake | STAC/COG intake, manifest validation, immutable versioning, Neon persistence, exact native-pixel footprint gate and early spatial feasibility preflight exist; PR #195 and #196 merged | Run 53192983673 validated private configuration/DB access, then correctly rejected the 10 m × 10 m target before schema/catalogue/download/freeze/persistence because it cannot contain nine native 10 m pixel centres | `blocked` |
| 4. Neon schema/connectivity | Idempotent migration and private sample storage scripts exist | Run 53191708492 previously inserted one unlabelled sample row; that sample is not eligible for training under the subsequently enforced nine-native-pixel gate. Run 53192983673 stopped before migration or insertion | `partially_verified` |
| 5. Sentinel-1 SAR / InSAR | Acquisition, SLC discovery, burst planning, quality masks and LOS validation modules/workflows exist | Repository evidence describes plans/candidates; no verified completed target-specific InSAR product or submitted HyP3 processing job is established here | `partially_verified` |
| 6. HLS, Landsat, DEM and other mission context | Discovery/preparation scripts and product-specific documentation exist | No verified end-to-end acquisition and persistence for this AOI established in this audit | `not_run` |
| 7. Synthetic Earth laboratory | Synthetic scene generation and evaluation code exist | No verified benchmark run with archived report and reproducible outputs established here; synthetic labels remain simulation-only | `partially_verified` |
| 8. Dataset QA, splits and immutable releases | Manifest validator, group-based splitting and versioning scripts exist | Intake run skipped validation, freeze and persistence because preflight failed; no eligible real dataset release verified | `blocked` |
| 9. Self-supervised learning | Bounded CPU training script and scheduled/manual workflow exist | No eligible real dataset is currently evidenced; no completed training artifact/metrics verified | `not_run` |
| 10. Prithvi / foundation-model features | Input preparation and feature extraction modules/docs exist | A successful real AOI feature extraction and archived weights/metrics are not established here | `not_run` |
| 11. Task-specific cavity/metal/depth model | Registry and independent-evaluation gates exist | No independent depth-labelled real dataset or geographically held-out test evidence established | `not_scientifically_established` |
| 12. Independent scientific validation | Policies specify independent references, confounders and holdouts | No independent real-world validation package is established | `not_scientifically_established` |

## Recent execution records

- PR #186 was merged as commit `950d0876bab0a916e95e04b283e1bd232834eb87`.
- Satellite Research CI run `53181136437`: completed successfully.
- Private Sentinel-2 intake run `53181136384`: failed at `Validate private AOI JSON before database or catalogue work`.
- Safe diagnostic: `JSONDecodeError`, `invalid_json_syntax`, line 5, column 16; no coordinates were written to logs.
- Downstream steps were skipped: schema migration, scene discovery/COG ingestion, manifest validation, immutable release, and Neon sample persistence.
- A green CI result confirms software checks only. It does not establish data acquisition, scientific observability, subsurface penetration, or detection performance.

## Higher-resolution free imagery investigation (2027-01-01)

A separate evidence review was added at `docs/FREE_HIGH_RESOLUTION_IMAGERY_ACCESS_REVIEW.md`.

- Best free candidate found: Satellogic archive sample through SkyFi, publicly announced as 99 cm native GSD with up to 50 free scenes for non-commercial use. Exact private-AOI coverage and licence/download eligibility are not yet verified.
- Secondary candidate: Planet Education & Research Basic, free by application for university-affiliated users. PlanetScope native GSD is approximately 3.7–4.2 m; a 3 m delivered grid is not native resolution, so nine-centre feasibility depends on exact native grid alignment and QA.
- Brown University U-2 Egypt imagery is a historical 1959 contextual candidate only; exact AOI coverage is unverified.
- NASA CSDA commercial data is authorization/EULA-controlled and is not presumed open to a researcher without qualifying funding.
- No high-resolution scene has been downloaded or inserted into Neon. The current status is `free_candidate_identified_exact_AOI_unverified`.
- Critical extra gate: high native GSD does not guarantee positional accuracy. Product-specific geolocation and co-registration must be evaluated; some Satellogic distributor specifications report about 10 m CE90, comparable to the target width.
- The AOI dimensions and nine-native-pixel gate remain unchanged. No paid order/tasking is authorized.

## Free high-resolution archive search automation

- PR #197 merged the evidence review of free imagery options.
- A metadata-only SkyFi search adapter and manual GitHub Actions workflow are being added. They search only provider SATELLOGIC with openData=true, require zero listed price and reported GSD <=1.5 m, and do not place orders, task satellites or download imagery.
- The workflow requires a new repository secret SKYFI_API_KEY from a free SkyFi account. The key must be stored only in GitHub Actions Secrets; it must never be pasted into chat or committed.
- The separate SkyFi announcement of up to 50 free Satellogic sample scenes may not appear in the ordinary openData catalogue. If the API search returns no result, request sample access from SkyFi and do not buy or order imagery.
- Exact AOI coverage remains unverified until the private workflow has actually run and its report has been reviewed. Even a matching archive scene is not eligible until native grid, nine-pixel, geolocation, calibration, QA and licence gates pass.

## Mandatory gates before advancing

### Gate A — unlock actual Sentinel-2 sample intake
- Correct the private `SATELLITE_AOI_CONFIG_JSON` syntax in GitHub Secrets; never place the value in chat, Git, issue comments, or logs.
- Rerun the private intake and require successful preflight, catalogue discovery, bounded COG reads, manifest validation, immutable release creation, and Neon persistence.
- Verify sample count, independent site/group count, asset hashes, acquisition dates, processing baseline, per-band scale/offset, native grid/resolution, nodata and QA provenance.
- If no eligible scenes or insufficient valid pixels exist, record `not_ready` or `insufficient_spatial_sampling`; do not manufacture samples.

### Gate B — verify each sensor independently before fusion
- Preserve native effective resolution separately from pixel spacing.
- Validate product mode, geometry, radiometry, geolocation, registration, temporal separation and quality masks.
- Do not count correlated bands/indices from one acquisition as independent confirmations.
- Keep Sentinel-1 GRD, SLC/InSAR, HLS, optical, thermal and DEM evidence in separate provenance tracks until comparability gates pass.

### Gate C — only then build learning releases
- Freeze only validated manifests with complete provenance.
- Split by independent site/acquisition group, never random pixels.
- Keep real unlabelled samples, synthetic simulation samples and independent labels in distinct classes.
- Do not start task-specific cavity/metal/depth training without independent real labels and independent geographic test groups.

### Gate D — scientific conclusion
The research objective of a satellite-only detection of a target at or below 100 m² and around 20–25 m depth remains a hypothesis to test, not an established capability. A surface anomaly, optical index, SAR backscatter change, InSAR deformation, model embedding or synthetic result is not proof of a cavity, metal body, or depth. If observability or independent validation is insufficient, the correct result is `not observable` or `insufficient evidence`.

## Next action

The immediate blocker is the private JSON secret, not Sentinel-2 science or the database schema. After the secret is corrected, repeat the intake and verify every downstream gate from run logs, manifests, immutable release metadata and database records before declaring Stage 3 complete.


## Historical CORONA and U-2 intake implementation (2027-01-01)

- Added a manual private workflow and source adapter in PR branch `feat/automated-corona-u2-historical-intake`.
- CORONA discovery reads CAST WMS GetCapabilities, uses layer bounds only for candidate selection, then requires non-zero GetFeatureInfo pixels at the private target centre. A WCS GeoTIFF download is attempted only after that pixel check and retained only after TIFF signature validation.
- Brown U-2 discovery uses the published geolocated image-footprint GeoJSON and Brown Digital Repository item API. Flight paths and archaeological site points are not accepted as coverage evidence.
- The workflow uses the existing `SATELLITE_AOI_CONFIG_JSON` secret; no new API keys are required. Coordinates are not written to logs or report JSON. Reports and verified TIFFs are short-retention Actions artifacts. No Neon writes occur.
- Historical imagery is isolated from modern sensor datasets and current training releases. Successful download does not establish orthorectification, positional accuracy, calibration, or target pixel eligibility.
- Implementation status remains `partially_verified` until the workflow is run and source-specific assets, checksums, dates, licensing, georeferencing and quality are reviewed. No claim of AOI coverage or successful download is made by code presence alone.
