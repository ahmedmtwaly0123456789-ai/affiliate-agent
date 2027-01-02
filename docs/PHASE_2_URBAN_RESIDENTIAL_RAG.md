# Phase 2 — Global Urban and Residential Satellite RAG

**Status:** implementation candidate; CI passed on the current code state, independent review is pending. PR #213 is open and not merged.

**Scope:** scientific literature and global geospatial products concerning residential morphology, formal/informal settlements, building stock, urban land use, settlement change, surface deformation and urban thermal environments. This corpus is not a dataset of underground cavities.

## 1. Corpus status

- **131 research records**
- **664 citation-preserving RAG chunks**
- Every chunk retains source identity, DOI/URL, year, sensor/platform, region, evidence class, full-text status, training-use policy and limitations.
- The checked-in JSONL chunk index is the live retrieval source. Search results return matched chunk IDs, sections and passages, then link them to the source registry record.
- The corpus includes peer-reviewed studies, systematic reviews, data descriptors and official global datasets. It is a curated, growing collection, not an exhaustive census of every paper or city worldwide.

## 2. Geographic and thematic coverage

### Global residential and urban land use
- Guzder-Williams et al. (2023): Sentinel-2-derived intra-urban land-use maps across 200 cities in 78 countries, including residential morphology and informal-settlement classes. The reported 5 m output is a derived grid, not native Sentinel-2 information.
- Zhong et al. (2023): GlobalUrbanNet/GAMMA with 1,846,151 samples and 42 classes across six continents. The article body reports 226 cities while its highlights state 227; the unexplained continental subtotal is not presented as the global total.
- Xiong et al. (2025): GULU global urban land-use product using Sentinel-2 and POI prompts. Its 10 m output and 84.59% overall accuracy are retained as model/dataset metrics, not building-level accuracy.
- Liu et al. (2024): GURS global urban/rural settlement layers at 100 m for five epochs from 2000–2020. The 2025 author correction, OSM geographic bias and nighttime-light limitations are recorded.

### Informal settlements and Global South
- Fan et al. (2026): review of 53 peer-reviewed studies on remote sensing of informal settlements.
- Kraff et al. (2026): 321,075 manually interpreted building-footprint polygons across 44 poverty areas in 35 cities.
- Büttner et al. (2025): model-derived 10 m slum-probability maps for 529 sub-Saharan African cities in 2016 and 2022.
- Kakooei et al. (2026): annual 10 m Africa urban/rural maps for 2016–2022, validated against DHS. Reported continental accuracy (65%, kappa 0.47) is explicitly treated as moderate.
- He et al. (online 2026): semi-supervised informal-settlement mapping across 12 cities in Asia, Africa and Latin America, with transfer tests in three unseen cities. The sample is not globally exhaustive.

### Building footprints, height and morphology
- Zhu et al. (2025): GlobalBuildingAtlas, with model-derived global building footprints and height/morphology.
- Ma et al. (2024): GEDI plus optical satellite inputs for global building-height estimates at 150 m.
- GLAMOUR (2024): modelled building morphology across 13,189 urban areas; provenance includes Sentinel-1 SAR, Sentinel-2 optical and elevation covariates.
- Oostwegel et al. (2025): OpenBuildingMap, a multi-source global semantic building-footprint product with inferred occupancy, height/story and floorspace; occupancy relies substantially on OSM tags and POIs.
- Pesaresi et al. (2024): GHSL R2023A methodology for global built characteristics, residential/non-residential functional classes and modelled building-height/volume context, integrating EO and population-survey information.
- DLR (2026): WSF Tracker global settlement extent with biannual 10 m outputs from 2016 to 2026, using Sentinel-1/2 and auxiliary elevation/road data.
- Papini et al. (2025): Sentinel-1/2 building-footprint and height/volume prediction for 106 Chinese cities, 2018–2023. The source reports about 31% explained height variation at ~10 m in Shenzhen and over 80% at ~200 m aggregation; the authors advise against unvalidated transfer outside China.

### Thermal, deformation and comparative methodology
- Diem et al. (2024) and Zhou et al. (2019): reviews of satellite-derived urban heat and surface-temperature methods.
- Wang et al. (2026): satellite InSAR assessment of urban surface subsidence across 465 cities.
- Chakraborty et al. (2024): global comparison showing that urban-land estimates disagree across products because of differences in scale, urban definitions and methods.
- Chen et al. (2024): multi-city review spanning eight urban remote-sensing fields, including land use, vertical structure, urban heat islands, hazards, energy, air quality, carbon and green space.

### Regional evidence retained separately
The existing corpus also includes East Cairo Sentinel-1 PSI with GNSS comparison, Port Said ALOS/PALSAR SBAS-DInSAR, Nile Delta Sentinel-1/GPS deformation work, Greater Cairo SAR/thermal studies, and the Qinghai–Tibetan Plateau multitemporal settlement case. Regional findings and reported accuracies are not generalized to other countries.

## 3. Retrieval and evidence controls

- The live retriever searches the versioned JSONL chunks, not whole-record registry metadata.
- Question-derived substantive terms are mandatory. Background study context may enrich retrieval but cannot create relevance or displace question-relevant evidence before the result limit.
- Exact named-dataset aliases (e.g. GlobalBuildingAtlas, GBA, GLAMOUR, GURS, GHSL and WSF Tracker) receive priority only when the source is named in the research question itself; background-context mentions cannot override the requested source. Alias-only questions return the source overview passage and citation.
- Generic English/Arabic scaffolding, negation and generic data words cannot satisfy the evidence gate.
- Arabic query handling normalizes diacritics and recognized attached articles/conjunctions, and supports city/country aliases. Accented sensor names such as Pléiades are normalized.
- Mixed-source products that use population surveys, OSM or road-network data (GURS, GHSL R2023A and WSF Tracker) remain available as contextual RAG evidence but are excluded from `include_context=false` satellite-only results.
- If no relevant, citable evidence exists, the scientific analysis path stops before any external model provider call.
- A deterministic 13-query top-12 regression set checks retrieval of major global residential, settlement, African, Global South and Chinese morphology sources. This is targeted regression coverage, not a full retrieval-quality benchmark.

## 4. Phase 1 foundational corrections included in this PR

Phase 2 review identified two Phase 1 RAG gaps:

1. The JSONL chunk corpus had been generated, but live search still ranked whole registry records rather than retrieving the stored passages.
2. The analysis gate searched a combined question/background query and could accept incidental generic-word matches or let unrelated context displace question-relevant sources.

Both corrections are included here:
- JSONL chunks are now the operational retrieval index, with matched passage IDs, sections and text.
- Question relevance is filtered before result limiting.
- No relevant citable passage means no model call.
- Named dataset priority, mixed-source eligibility, Arabic morphology and accented sensor-name handling are tested.
- Global building-height/morphology predictions are classified as modelled, not measured.
- GLAMOUR platform provenance and GlobalUrbanNet's city-count discrepancy are corrected and preserved.
- This follow-up is appended to the Phase 1 audit without rewriting its historical snapshot.

## 5. Scientific boundaries

- Native sensor resolution is distinct from resampled/model-output grid spacing. A 10 m product grid does not prove every 10 m cell is an independent native sensor measurement.
- Building footprints, residential morphology, land-use classes, thermal patterns and surface deformation are above-ground or surface indicators. They do not directly observe underground cavities.
- No cavity depth, size, probability or detection claim may be inferred from these urban proxies.
- Modelled labels, validation samples, survey references and measured observations remain separate evidence classes.
- Literature ingestion is retrieval/context material, not cavity ground truth and not automatic supervised training data.
- Transfer to Egypt, Cairo, the Nile Delta or Assiut requires local independent validation; Chinese, African or other global models are not assumed to transfer unchanged.

## 6. Verification and completion gates

- Current corpus: **131 records / 664 chunks**.
- Latest verified CI run: **111 Node tests passed; 470 Python tests passed; zero failures** (run 53310615321).
- PR #213: open, unmerged, mergeable. CodeRabbit and Devin review must finish; any new actionable findings must be addressed and re-tested before merge.
- Registry/chunk ID coverage and citations must remain consistent.
- The project must not claim exhaustive global literature coverage. Additional studies and datasets should continue to be ingested with source provenance, regional coverage, validation scope and limitations.
