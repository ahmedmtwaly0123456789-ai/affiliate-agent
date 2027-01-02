# Phase 2 — Urban and Residential Satellite Remote-Sensing RAG

**Status:** implementation candidate; awaiting automated CI and review  
**Scope:** scientific literature retrieval about satellite use in residential and urban environments. This is not a cavity-detection dataset.

## 1. Work completed in this branch

- Expanded the curated research registry from 107 to **120 records** with a globally distributed tranche of additional peer-reviewed studies and data descriptors.
- Rebuilt the citation-preserving retrieval corpus from **520 to 598 chunks** using the repository's deterministic builder logic.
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

## 3. Global expansion tranche

The registry now includes the following additional global evidence families:

- **Informal settlements and complex poverty areas:** Fan et al. (2026), systematic review of 53 peer-reviewed studies; Kraff et al. (2026), manually interpreted satellite-image footprints for 44 poverty areas in 35 cities across Africa, Asia, Europe, North and South America.
- **Global building stock and 3D morphology:** Zhu et al. (2025), GlobalBuildingAtlas; Ma et al. (2024), GEDI plus Landsat/Sentinel global 150 m building-height product; GLAMOUR (2024), Sentinel-derived morphology for 13,189 urban areas.
- **Multi-city land-use mapping:** Zhong et al. (2023), GlobalUrbanNet/GAMMA with 1,846,151 samples and 42 categories across six continents; the article body reports 226 cities while its highlights state 227, and it demonstrates mapping in eight cities.
- **Urban thermal remote sensing:** Diem et al. (2024) and Zhou et al. (2019), reviews of satellite-derived urban heat and surface-temperature methods.
- **Urban surface deformation:** Wang et al. (2026), satellite InSAR assessment across 465 cities.

The new tranche is geographically global but is not a census of every city or paper. Each study retains its actual spatial scale, sensor provenance, date range, validation scope and known geographic gaps. A global product's nominal coverage does not guarantee equal accuracy in every country or neighborhood.

## 4. Urban/residential evidence already present and retained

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

## 5. Domain taxonomy now represented in the corpus

1. Residential morphology: planned/regular vs irregular settlement patterns, formal/informal morphology, building footprints, density, roads, block structure and 3D building stock.
2. Land-cover/use: built-up, impervious surface, vegetation, bare soil and water.
3. Surface deformation: PS-InSAR/SBAS/DInSAR time series, subsidence/uplift, excavation-related deformation and GNSS validation.
4. SAR urban geometry: layover, shadow, double-bounce, coherence changes and building-height scattering.
5. Thermal environment: land-surface temperature and urban heat-island variability.
6. Urban change: multi-temporal optical/SAR change detection and reference-label validation.
7. Contextual indicators: population/social vulnerability proxies, explicitly separated from direct measurements.
8. Global and historical coverage: multi-city benchmarks, long-term building change, global building atlases and geographic sampling bias.

## 6. Methodological rules for later modelling

- Keep native sensor resolution separate from resampled/model-output grid spacing.
- Use Sentinel-2 optical bands for surface land-cover/morphology; do not claim that 10 m pixels resolve every building.
- Use Sentinel-1 time series for coherent surface deformation only where coherence, geometry, atmospheric effects, reference stability and independent validation are adequate.
- Treat dense urban layover/shadow and double-bounce as confounders, not underground signatures.
- Treat thermal anomalies as surface-temperature observations affected by materials, shade, vegetation, weather, acquisition time and urban form.
- Do not infer subsurface cavity depth, size or probability from urban surface proxies.
- Validate Egyptian-city transfer using independent labels and field/geodetic evidence; do not assume global models transfer unchanged to Cairo, the Nile Delta or Assiut.

## 7. Retrieval implementation

The current retrieval engine remains a lightweight lexical RAG with synonym expansion, not a vector database or embedding-based semantic retriever. Phase 2 adds Arabic normalization, dictionary-checked prefix handling, and canonical compound-token matching for urban/residential queries; it does not claim semantic retrieval equivalence. **RAG-first operating rule:** every scientific analysis, feature decision, model choice, interpretation, and generated claim in this project must begin with retrieval from the versioned research corpus. Actions or claims unsupported by retrieved, cited evidence must be blocked or explicitly marked as unknown; external knowledge may be ingested only as a candidate source, validated and registered before it can guide project behavior. Retrieved evidence must carry its limitations into the decision context. The chunk builder preserves source identity, DOI/URL, evidence class, platform, sensor, region and training-use policy in sectioned chunks. Limitations are stored in a separate section linked to the same source document rather than duplicated in every finding or methodology chunk; live retrieval joins those limitations into `knowledge_context` for every returned record.

## 8. Completion gates

Phase 2 can be declared complete only after:
- Registry and checked-in chunk index match exactly. Current target after this tranche: **120 records and 664 citation-preserving chunks**.
- New urban records have unique IDs and traceable DOI/URL.
- Arabic and English urban/residential queries retrieve relevant records, including diacritic/prefix variants and compound phrases, without unrelated place matches.\n- Every scientific project operation is retrieval-gated: source citations and limitations are present, and unsupported claims/actions are rejected or marked unknown.
- Existing scientific-knowledge tests and full CI pass.
- PR review is resolved and merged.
- No operational claim is made from literature ingestion alone.


## Phase 1 foundational correction included in this PR

The Phase 2 independent review exposed a Phase 1 gap: the analysis-context builder could retrieve by a combined question/background query and then accept incidental generic-word matches. This could allow an unrelated paper into a model context, or allow background context to displace a question-relevant paper before the result limit.

The correction is included here because Phase 2 depends on the Phase 1 RAG foundation:
- Question-derived substantive terms are now mandatory; study context and observations can enrich retrieval but cannot create relevance.
- Candidate filtering happens before the result limit, so unrelated background terms cannot crowd out relevant evidence.
- Generic English scaffolding, negation and generic data words are excluded from the evidence gate; Arabic question scaffolding is also excluded while Arabic scientific terms are expanded.
- If no relevant citable record exists, analysis stops before any external model request.
- Global building-height and morphology predictions are classified as modelled, not measured; GLAMOUR's SAR, optical and elevation inputs are represented consistently.
- GlobalUrbanNet's unresolved city-count discrepancy is retained without presenting the unexplained continental subtotal as the global total.

This is a corrective extension to the Phase 1 evidence-control foundation, not a claim that the entire literature universe has been exhaustively collected.


## Additional global and regional evidence

- **Global urban-rural settlement (Liu et al., 2024):** GURS provides 100 m urban and rural settlement layers for five epochs from 2000–2020, with 44,474 independent validation samples. Its author correction is recorded.
- **Cross-product consistency (Chakraborty et al., 2024):** a global comparison documents disagreements among urban-land products due to resolution, definitions and methods; this prevents unsafe fusion of incompatible global products.
- **Regional long-term mapping (Li et al., 2025):** the Qinghai–Tibetan Plateau study adds a 1985–2020 multi-source time series, retained as regional evidence only; resampled Sentinel-1 outputs are not treated as native 30 m information.

 
- **OpenBuildingMap (Oostwegel et al., 2025):** a 2.7-billion-building multi-source global footprint dataset with inferred occupancy, height/story and floorspace attributes; occupancy relies substantially on OSM tags and POIs, with limited cadastral validation.
- **GHSL R2023A (Pesaresi et al., 2024):** global 10 m built characteristics, residential/non-residential functional classes and modelled building-height/volume context, integrating EO and population-survey information.
- **WSF Tracker (DLR, 2026):** global 10 m settlement extent with biannual updates from 2016 to 2026, combining Sentinel-1, Sentinel-2, elevation and road-network data. Settlement extent is not equivalent to residential occupancy.


## Retrieval regression coverage

A deterministic thirteen-query top-12 regression set now checks retrieval of global urban/rural settlement layers, urban-product comparisons, WSF Tracker, OpenBuildingMap, GHSL, GlobalBuildingAtlas, informal-settlement review literature, global Sentinel-2 residential land-use mapping and multi-city urban remote-sensing synthesis. This is a targeted regression suite, not a comprehensive retrieval-quality benchmark or proof of exhaustive global literature coverage.


## African and Global South residential evidence

- **Büttner et al. (2025):** 10 m model-derived slum-probability maps for 529 sub-Saharan African cities in 2016 and 2022, including urban-periphery growth analysis.
- **Kakooei et al. (2026):** annual 10 m urban/rural outputs for Africa from 2016–2022, validated against DHS; continental accuracy (65%, kappa 0.47) is recorded as moderate, not high-confidence truth.
- **He et al. (online 2026):** semi-supervised informal-settlement mapping across 12 cities in Asia, Africa and Latin America, with transfer tests in three unseen cities. The limited city sample and model-derived labels remain explicit.


- **Evolving Cityscape (Papini et al., 2025):** a 2018–2023 Sentinel-1/Sentinel-2 building-footprint and height/volume prediction panel for 106 Chinese cities. The source reports only about 31% explained building-height variation at ~10 m in Shenzhen, rising above 80% at ~200 m aggregation; the model is explicitly not transferable outside China without validation.


## Source identity and satellite-only filtering

Exact named-dataset aliases (for example GlobalBuildingAtlas, GURS, GHSL and WSF Tracker) receive priority when explicitly named in a research question, so generic method terms cannot displace the requested source. Products that combine satellite inputs with population surveys, OpenStreetMap or road-network ancillary data (GURS, GHSL R2023A and WSF Tracker) remain available as contextual RAG evidence but are excluded from `include_context=false` satellite-only results.
