# Phase 2 — Urban and Residential Satellite Remote-Sensing RAG

**Status:** implementation candidate; awaiting automated CI and review  
**Scope:** scientific literature retrieval about satellite use in residential and urban environments. This is not a cavity-detection dataset.

## 1. Work completed in this branch

- Expanded the curated research registry from 107 to **111 records** with four additional peer-reviewed records.
- Rebuilt the citation-preserving retrieval corpus from **520 to 544 chunks** using the repository's deterministic builder logic.
- Added Arabic-to-English query expansion for common urban/residential terms (سكنية، سكني، مساكن، مباني، عمراني، القاهرة، مصر، هبوط، تشوه، حراري، رادار، تغير، توسع).
- Added this domain-specific review and an automated regression test for the new evidence tranche.
- Preserved the evidence policy: citations required; reviews and contextual sources are not converted to labels; no surface proxy may produce a cavity depth or cavity probability.

## 2. Added peer-reviewed literature

| Record | Main contribution | Evidence boundary |
|---|---|---|
| Guzder-Williams et al. (2023), DOI: 10.1016/j.compenvurbsys.2022.101917 | Hierarchical intra-urban land-use classification from Sentinel-2 mosaics across 200 cities; includes residential morphology and informal-settlement classes. | Reported 5 m maps are derived products, not native Sentinel-2 resolution. Accuracy is class- and region-dependent; no subsurface labels. |
| Phiri et al. (2020), DOI: 10.3390/rs12142291 | Review of Sentinel-2 land-cover/use applications, including urban expansion, informal settlements, green space and surface water. | Review-level synthesis; 10 m bands do not guarantee individual-building resolution. |
| Wentz et al. (2014), DOI: 10.3390/rs6053879 | Urban mapping, land cover/use, population proxies, temperature, air quality, urban indices and modelling. | Mixed pixels, scale and local class definitions limit transferability; socioeconomic estimates need independent reference data. |
| Patino & Duque (2013), DOI: 10.1016/j.compenvurbsys.2012.06.003 | Urban satellite applications for growth, population, deprivation and social vulnerability proxies. | Contextual proxies, not direct measurement of social conditions or underground structures. |

## 3. Urban/residential evidence already present and retained

The existing registry already includes Egyptian and international urban studies, including:
- East Cairo Sentinel-1 PSI with GNSS comparison (2015–2021).
- Port Said ALOS/PALSAR SBAS-DInSAR with field-calibrated DEM/GCP support.
- Nile Delta Sentinel-1/GPS subsidence analysis.
- Residential tunnel-induced deformation studies.
- Greater Cairo urban SAR double-bounce/layover confounders.
- Greater Cairo day/night thermal-island studies.
- Urban change detection using Sentinel-1/Sentinel-2 and validation-oriented records.
- Building layover, excavation deformation, and urban vulnerability studies.

These records remain separately classified by evidence type and platform. A review, airborne/ground study, or urban-building scattering paper is not promoted to operational evidence for deep underground targets.

## 4. Domain taxonomy now represented in the corpus

1. Residential morphology: planned/regular vs irregular settlement patterns, built-up density, roads and block structure.
2. Land-cover/use: built-up, impervious surface, vegetation, bare soil and water.
3. Surface deformation: PS-InSAR/SBAS/DInSAR time series, subsidence/uplift, excavation-related deformation and GNSS validation.
4. SAR urban geometry: layover, shadow, double-bounce, coherence changes and building-height scattering.
5. Thermal environment: land-surface temperature and urban heat-island variability.
6. Urban change: multi-temporal optical/SAR change detection and reference-label validation.
7. Contextual indicators: population/social vulnerability proxies, explicitly separated from direct measurements.

## 5. Methodological rules for later modelling

- Keep native sensor resolution separate from resampled/model-output grid spacing.
- Use Sentinel-2 optical bands for surface land-cover/morphology; do not claim that 10 m pixels resolve every building.
- Use Sentinel-1 time series for coherent surface deformation only where coherence, geometry, atmospheric effects, reference stability and independent validation are adequate.
- Treat dense urban layover/shadow and double-bounce as confounders, not underground signatures.
- Treat thermal anomalies as surface-temperature observations affected by materials, shade, vegetation, weather, acquisition time and urban form.
- Do not infer subsurface cavity depth, size or probability from urban surface proxies.
- Validate Egyptian-city transfer using independent labels and field/geodetic evidence; do not assume global models transfer unchanged to Cairo, the Nile Delta or Assiut.

## 6. Retrieval implementation

The current retrieval engine remains a lightweight lexical RAG with synonym expansion, not a vector database or embedding-based semantic retriever. Phase 2 adds Arabic normalization, dictionary-checked prefix handling, and canonical compound-token matching for urban/residential queries; it does not claim semantic retrieval equivalence. **RAG-first operating rule:** every scientific analysis, feature decision, model choice, interpretation, and generated claim in this project must begin with retrieval from the versioned research corpus. Actions or claims unsupported by retrieved, cited evidence must be blocked or explicitly marked as unknown; external knowledge may be ingested only as a candidate source, validated and registered before it can guide project behavior. Retrieved evidence must carry its limitations into the decision context. The chunk builder preserves source identity, DOI/URL, evidence class, platform, sensor, region and training-use policy in sectioned chunks. Limitations are stored in a separate section linked to the same source document rather than duplicated in every finding or methodology chunk; live retrieval joins those limitations into `knowledge_context` for every returned record.

## 7. Completion gates

Phase 2 can be declared complete only after:
- Registry and checked-in chunk index match exactly.
- New urban records have unique IDs and traceable DOI/URL.
- Arabic and English urban/residential queries retrieve relevant records, including diacritic/prefix variants and compound phrases, without unrelated place matches.\n- Every scientific project operation is retrieval-gated: source citations and limitations are present, and unsupported claims/actions are rejected or marked unknown.
- Existing scientific-knowledge tests and full CI pass.
- PR review is resolved and merged.
- No operational claim is made from literature ingestion alone.
