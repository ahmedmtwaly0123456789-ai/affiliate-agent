import test from "node:test";
import assert from "node:assert/strict";
import { searchScientificKnowledge, scientificKnowledgeStats } from "../lib/scientific-knowledge.js";

test("scientific knowledge registry exposes an expanded, versioned corpus", () => {
  const stats = scientificKnowledgeStats();
  assert.ok(stats.total_records >= 48);
  assert.ok(stats.total_chunks >= 220);
  assert.equal(stats.schema_version, "2.0");
  assert.ok(stats.policy.retrieval_augmented_reference);
  assert.equal(stats.policy.no_automatic_weight_training, true);
});

test("retrieval ranks desert SAR penetration studies for relevant queries", () => {
  const result = searchScientificKnowledge("L-band desert radar penetration depth", {limit:6});
  assert.equal(result.ok, true);
  assert.ok(result.results.length > 0);
  assert.ok(result.results.some(r => r.id === "zhu-2023-kufra-ml"));
  assert.ok(result.results.every(r => r.url || r.doi));
  assert.ok(result.knowledge_context.includes("Citation:"));
});

test("retrieval exposes Egypt-specific Farafra evidence and its limits", () => {
  const result = searchScientificKnowledge("Farafra Egypt ALOS PALSAR buried geological structures", {limit:8});
  const farafra = result.results.find(r => r.id === "mansour-2024-farafra");
  assert.ok(farafra);
  assert.ok(farafra.limitations.some(x => x.includes("20–25 m")));
  assert.equal(farafra.training_use, "retrieval_only_no_direct_supervised_labels");
});

test("arid satellite sinkhole study is retrievable with its reference-data limitation", () => {
  const result = searchScientificKnowledge("Mangystau Kazakhstan Sentinel-1 Sentinel-2 arid sinkhole vegetation takyr", {limit:8});
  const study = result.results.find(r => r.id === "aigner-2025-kazakhstan-arid-sinkholes");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("reference data")));
  assert.equal(study.operational_satellite_evidence, true);
  assert.equal(study.training_use, "retrieval_only_no_direct_supervised_labels");
});

test("Dead Sea deep-learning study retains its mixed drone and satellite provenance", () => {
  const result = searchScientificKnowledge("Dead Sea Pleiades Neo U-Net satellite sinkhole segmentation drone training", {limit:8});
  const study = result.results.find(r => r.id === "alrabayah-2024-dead-sea-sinkhole-dl");
  assert.ok(study);
  assert.equal(study.operational_satellite_evidence, true);
  assert.ok(study.platform.includes("UAV"));
  assert.ok(study.limitations.some(x => x.includes("mixed-platform")));
});

test("Sentinel-1 wavelet InSAR study is classified as surface deformation, not cavity imaging", () => {
  const result = searchScientificKnowledge("Seoul Sentinel-1 SBAS InSAR wavelet sinkhole time series", {limit:8});
  const study = result.results.find(r => r.id === "choi-2025-wt-sbas-sinkholes");
  assert.ok(study);
  assert.equal(study.evidence_class, "modelled");
  assert.ok(study.limitations.some(x => x.includes("not cavity geometry")));
});

test("2026 Dead Sea U-Net study preserves TerraSAR-X sensor and LiDAR auxiliary roles", () => {
  const result = searchScientificKnowledge("Dead Sea TerraSAR-X X-band LiDAR elevation phase correction U-Net subsidence segmentation", {limit:8});
  const study = result.results.find(r => r.id === "dekel-2026-dead-sea-insar-unet");
  assert.ok(study);
  assert.equal(study.evidence_class, "modelled");
  assert.ok(study.limitations.some(x => x.includes("not a subsurface cavity")));
  assert.ok(study.limitations.some(x => x.includes("false positives")));
  assert.ok(study.sensor.includes("TerraSAR-X"));
  assert.ok(study.methodology.some(x => x.includes("elevation-phase correction")));
  assert.ok(!study.integration_tags.includes("sentinel_insar"));
});

test("2026 cross-sensor fringe study retains metric and target provenance", () => {
  const result = searchScientificKnowledge("TerraSAR-X Sentinel-1 interferogram U-Net CNN-LSTM sinkhole fringe", {limit:8});
  const study = result.results.find(r => r.id === "chang-2026-sar-fringe-deep-learning");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("500 m diameter in the paper describes the sinkhole")));
  assert.ok(study.limitations.some(x => x.includes("maximum test-set scores across 12 interferograms")));
  assert.ok(study.key_findings.some(x => x.includes("0.92, 0.98 and 0.92")));
  assert.ok(study.limitations.some(x => x.includes("calibrated cavity detection probability")));
});

test("2026 Guimaras study is retained as a satellite InSAR negative result", () => {
  const result = searchScientificKnowledge("Guimaras Philippines Sentinel-1 PSI InSAR karst sinkhole detection limitations", {limit:8});
  const study = result.results.find(r => r.id === "aporto-2026-guimaras-insar");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("limitations in sinkhole detection")));
});

test("ground and airborne studies are explicitly marked as context only", () => {
  const result = searchScientificKnowledge("controlled laboratory SAR penetration clay sand", {limit:8});
  const lab = result.results.find(r => r.id === "liu-2026-controlled-ls-penetration");
  assert.ok(lab);
  assert.equal(lab.operational_satellite_evidence, false);
  assert.equal(lab.use_class, "physics_or_validation_context_only");
});


test("2026 Dead Sea D-HTCI study is retrieved as surface-deformation methodology", () => {
  const result = searchScientificKnowledge("Dead Sea D-HTCI Sentinel-1A distributed scatterer InSAR 832000 monitoring points", {limit:12});
  const study = result.results.find(r => r.id === "shi-2026-dhtci-dead-sea-ds-insar");
  assert.ok(study);
  assert.equal(study.evidence_class, "inferred");
  assert.ok(study.limitations.some(x => x.includes("not a subsurface cavity")));
  assert.ok(study.key_findings.some(x => x.includes("832,000")));
});

test("2026 karst systematic review preserves scale and platform limitations", () => {
  const result = searchScientificKnowledge("PRISMA systematic review karst remote sensing 56 studies micro-scale detection", {limit:12});
  const study = result.results.find(r => r.id === "karim-2026-systematic-karst-remote-sensing-review");
  assert.ok(study);
  assert.equal(study.evidence_class, "review");
  assert.ok(study.limitations.some(x => /micro-scale.*detection/i.test(x)));
  assert.ok(study.limitations.some(x => x.includes("LiDAR")));
});

test("Giza VHR chamber claim is explicitly unverified and excluded from training labels", () => {
  const result = searchScientificKnowledge("Giza VHR optical infrared satellite buried underground chamber archaeology", {limit:12});
  const study = result.results.find(r => r.id === "trivero-2026-giza-vhr-archaeological-signatures");
  assert.ok(study);
  assert.equal(study.training_use, "retrieval_only_no_direct_supervised_labels");
  assert.ok(study.limitations.some(x => x.includes("not be treated as independently confirmed")));
  assert.ok(study.use_in_system.some(x => x.includes("Do not use the proposed chamber as a positive training label")));
  assert.equal(study.operational_satellite_evidence, false);
  const satelliteOnly = searchScientificKnowledge("Giza VHR optical infrared satellite buried underground chamber archaeology", {limit:12, includeContext:false});
  assert.ok(!satelliteOnly.results.some(r => r.id === "trivero-2026-giza-vhr-archaeological-signatures"));
});

test("urban residential satellite studies are retrievable with surface-only limitations", () => {
  const result = searchScientificKnowledge("urban residential Sentinel-1 PS-InSAR tunnel subsidence groundwater Giza", {limit:12});
  assert.equal(result.ok, true);
  const ids = new Set(result.results.map(r => r.id));
  assert.ok(ids.has("karunathilake-2024-tokyo-residential-tunnel-insar") ||
            ids.has("ramirez-2022-dangjin-tunnel-psinsar") ||
            ids.has("elfadaly-2024-giza-urban-satellite-change"));
  assert.ok(result.results.some(r => r.limitations?.some(x => /surface|cavity|depth/i.test(x))));
});

test("empty query and result limits are handled safely", () => {
  assert.equal(searchScientificKnowledge("   ").ok, false);
  assert.equal(searchScientificKnowledge("radar", {limit:100}).results.length <= 12, true);
});


test("mixed-platform karst review is context-only, not satellite operational evidence", () => {
  const included = searchScientificKnowledge("PRISMA systematic review karst remote sensing 56 studies", {limit:12});
  const review = included.results.find(r => r.id === "karim-2026-systematic-karst-remote-sensing-review");
  assert.ok(review);
  assert.equal(review.evidence_class, "review");
  assert.equal(review.operational_satellite_evidence, false);
  const satelliteOnly = searchScientificKnowledge("North Andros Bahamas Sentinel-2 GEDI surface karst dissolution holes", {limit:12, includeContext:false});
  assert.ok(!satelliteOnly.results.some(r => r.id === "karim-2026-systematic-karst-remote-sensing-review"));
  assert.ok(satelliteOnly.results.some(r => r.id === "ting-2026-andros-sentinel2-gedi-surface-karst"), "satellite-only retrieval must retain known operational satellite evidence");
});


test("2026 COSMO-SkyMed pre-failure study is satellite surface-deformation evidence, not cavity depth", () => {
  const result = searchScientificKnowledge("COSMO-SkyMed X-band InSAR localized pre-failure deformation sinkhole Kazakhstan", {limit:12});
  const study = result.results.find(r => r.id === "tyan-2026-cosmoskymed-prefailure-subsidence");
  assert.ok(study);
  assert.equal(study.operational_satellite_evidence, true);
  assert.ok(study.limitations.some(x => x.includes("not direct cavity imaging")));
  assert.ok(study.key_findings.some(x => x.includes("21.6 mm")));
});

test("2026 Sentinel-2 and GEDI karst paper is restricted to surficial reconnaissance", () => {
  const result = searchScientificKnowledge("North Andros Bahamas Sentinel-2 GEDI karst dissolution holes SWIR", {limit:12});
  const study = result.results.find(r => r.id === "ting-2026-andros-sentinel2-gedi-surface-karst");
  assert.ok(study);
  assert.equal(study.operational_satellite_evidence, true);
  assert.ok(study.limitations.some(x => x.includes("surficial")));
  assert.ok(study.limitations.some(x => x.includes("GEDI measures canopy")));
});

test("2026 L-band desert penetration result is not misrepresented as cavity depth", () => {
  const result = searchScientificKnowledge("El Hage 2026 TanDEM-X ALOS PALSAR L-band penetration 2.38", {limit:12});
  const study = result.results.find(r => r.id === "elhage-2026-x-l-band-desert-insar-dem-penetration");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("not a direct measurement of a buried cavity depth")));
  assert.ok(study.key_findings.some(x => x.includes("2.38")));
});

test("Siniyah SAR plus GPR study remains context-only", () => {
  const result = searchScientificKnowledge("Siniyah Island L-band SAR tomography GPR 2.0 m", {limit:12});
  const study = result.results.find(r => r.id === "santos-assuncao-2026-siniyah-sar-tomosar-gpr");
  assert.ok(study);
  assert.equal(study.operational_satellite_evidence, false);
  assert.equal(study.use_class, "physics_or_validation_context_only");
});

test("Sarah Parcak methodology is retrievable with its archaeological transfer limits", () => {
  const result = searchScientificKnowledge("Sarah Parcak satellite remote sensing archaeology cropmarks multispectral", {limit:12});
  const study = result.results.find(r => r.id === "parcak-2009-satellite-remote-sensing-archaeology");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("not underground cavity detection")));
  assert.equal(study.training_use, "retrieval_only_no_direct_supervised_labels");
});

test("Lasaponara and Masini multisensor archaeology methods are retrievable", () => {
  const result = searchScientificKnowledge("Lasaponara Masini multitemporal multiscale multisensor satellite archaeology digital processing", {limit:12});
  assert.ok(result.results.some(r => r.id === "lasaponara-masini-2012-satellite-remote-sensing-archaeology-book"));
  assert.ok(result.results.some(r => r.id === "lasaponara-masini-2012-visual-to-digital-processing"));
});

test("SADA 2026 anomaly methods retain UAV versus satellite provenance and validation limits", () => {
  const result = searchScientificKnowledge("SADA 2026 PCA RX Isolation Forest LOF one-class SVM K-means DBSCAN LISA Pléiades", {limit:12});
  const study = result.results.find(r => r.id === "ciccone-2026-sada-anomaly-assistant");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("mixes UAV and satellite")));
  assert.ok(study.limitations.some(x => x.includes("does not automatically detect")));
  assert.ok(study.use_in_system.some(x => x.includes("Pléiades evaluation as satellite precedent")));
});

test("RX anomaly review is retrievable with hyperspectral-to-multispectral transfer limits", () => {
  const result = searchScientificKnowledge("Racetin Krtalic RX anomaly PCA hyperspectral background false alarms", {limit:12});
  const study = result.results.find(r => r.id === "racetin-krtalic-2021-hyperspectral-anomaly-review");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("Sentinel-2 is multispectral")));
});

test("Landsat surface anomaly study retrieves OCSVM, Isolation Forest and LOF precedent", () => {
  const result = searchScientificKnowledge("Biskra Landsat desertification One-Class SVM Isolation Forest LOF", {limit:12});
  const study = result.results.find(r => r.id === "biskra-2024-landsat-desertification-anomaly");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("not archaeology or cavities")));
});

test("PCA and LISA methodological paper is retrievable without cavity claims", () => {
  const result = searchScientificKnowledge("Goovaerts PCA geostatistics local indicator spatial autocorrelation hyperspectral", {limit:12});
  const study = result.results.find(r => r.id === "goovaerts-2005-hyperspectral-local-cluster-anomaly");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("No underground cavity")));
});

test("PCA K-means change-detection precedent preserves very-high-resolution transfer limits", () => {
  const result = searchScientificKnowledge("Leichtle PCA K-means unsupervised very high resolution satellite change detection", {limit:12});
  const study = result.results.find(r => r.id === "leichtle-2017-unsupervised-vhr-change-clustering");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("not comparable to Sentinel-1/2")));
});

test("Landsat RX gas-flaring precedent is retained with false-positive caveat", () => {
  const result = searchScientificKnowledge("Landsat OLI SWIR Reed-Xiaoli RX gas flaring false positives", {limit:12});
  const study = result.results.find(r => r.id === "landsat-oli-2023-rx-gas-flaring");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("False positives")));
});

test("SBAS InSAR review is retrievable as a time-series methodology reference", () => {
  const result = searchScientificKnowledge("SBAS InSAR time-series algorithms applications coherence deformation", {limit:12});
  const study = result.results.find(r => r.id === "li-2022-sbas-insar-time-series-review");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("not cavity geometry or depth")));
  assert.equal(study.operational_satellite_evidence, false);
});

test("MintPy paper is retrievable with phase-unwrapping and network-redundancy limits", () => {
  const result = searchScientificKnowledge("Zhang Yunjun Fattahi Amelung MintPy SBAS phase unwrapping GPS", {limit:12});
  const study = result.results.find(r => r.id === "small-baseline-insar-mintpy-2019-time-series");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("not buried cavities")));
});

test("Sentinel-1 long time-series study preserves atmospheric and unwrapping error caveats", () => {
  const result = searchScientificKnowledge("Higgins Wdowinski Sentinel-1 long time series atmospheric phase unwrapping", {limit:12});
  const study = result.results.find(r => r.id === "higgins-wdowinski-2025-sentinel1-insar-error-sources");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("Tropospheric delay")));
});

test("InSAR atmospheric delay review is retrievable with its error-model role", () => {
  const result = searchScientificKnowledge("Li 2019 time series InSAR atmospheric tropospheric delay modeling", {limit:12});
  const study = result.results.find(r => r.id === "li-2019-insar-atmospheric-delay-review");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("Residual atmospheric phase")));
  assert.equal(study.operational_satellite_evidence, false);
});

test("EZ-InSAR paper is retrievable with processing-chain and compute-cost limitations", () => {
  const result = searchScientificKnowledge("Hrysiewicz Wang Holohan EZ-InSAR ISCE StaMPS MintPy PSI SBAS", {limit:12});
  const study = result.results.find(r => r.id === "hrysiewicz-2023-ez-insar-open-source-processing");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("64-core, 1-TB-RAM")));
  assert.ok(study.limitations.some(x => x.includes("not 1–10 m targets")));
});

test("HLS V2 dataset paper retrieves native-grid and separate Fmask QA requirements", () => {
  const result = searchScientificKnowledge("Ju Zhou HLS V2 30m L30 S30 separate COG Fmask quality layer", {limit:12});
  const study = result.results.find(r => r.id === "ju-et-al-2025-hls-v2-surface-reflectance");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("S30 red-edge")));
});

test("Fmask 4.0 paper is retrieved as cloud-mask context, not underground evidence", () => {
  const result = searchScientificKnowledge("Qiu Zhu He Fmask 4 cloud shadow Landsat Sentinel-2", {limit:12});
  const study = result.results.find(r => r.id === "qiu-et-al-2019-fmask-4-cloud-shadow");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("not validate underground targets")));
});

test("HLS V2 dataset paper retrieves native-grid and separate Fmask QA requirements", () => {
  const result = searchScientificKnowledge("Ju Zhou HLS V2 30m L30 S30 separate COG Fmask quality layer", {limit:12});
  const study = result.results.find(r => r.id === "ju-et-al-2025-hls-v2-surface-reflectance");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("S30 red-edge")));
});

test("Fmask 4.0 paper is retrieved as cloud-mask context, not underground evidence", () => {
  const result = searchScientificKnowledge("Qiu Zhu He Fmask 4 cloud shadow Landsat Sentinel-2", {limit:12});
  const study = result.results.find(r => r.id === "qiu-et-al-2019-fmask-4-cloud-shadow");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("not validate underground targets")));
});

test("Prithvi-EO-2.0 paper retrieves its HLS 30 m and no-cavity-validation limitations", () => {
  const result = searchScientificKnowledge("Szwarcman Roy Prithvi EO 2.0 4.2 million HLS time series temporal location embeddings", {limit:12});
  const study = result.results.find(r => r.id === "szwarcman-2026-prithvi-eo-2-foundation-model");
  assert.ok(study);
  assert.ok(study.limitations.some(x => x.includes("not underground cavity detection")));
  assert.ok(study.limitations.some(x => x.includes("30 m")));
});


test("HyP3 cloud processing reference preserves authentication, public-job and resolution limits", () => {
  const result = searchScientificKnowledge("HyP3 ASF cloud SAR processing Sentinel-1 SLC Earthdata public job visibility free monthly credits", {limit:12});
  const study = result.results.find(r => r.id === "hogenson-2020-hyp3-cloud-native-sar-processing");
  assert.ok(study);
  assert.equal(study.operational_satellite_evidence, false);
  assert.ok(study.limitations.some(x => x.includes("publicly visible")));
  assert.ok(study.limitations.some(x => x.includes("80 m output resolution")));
  assert.ok(study.use_in_system.some(x => x.includes("explicit opt-in")));
});

test("urban residential expansion corpus retrieves Tehran collapse and East Cairo deformation evidence", () => {
  const collapse = searchScientificKnowledge("Tehran urban collapse Sentinel-1 TerraSAR-X SBAS PSI residential", {limit:12});
  assert.ok(collapse.results.some(r => r.id === "alizadeh-2024-tehran-urban-collapse-insar"));
  const cairo = searchScientificKnowledge("East Cairo Sentinel-1 PSI GNSS urban subsidence", {limit:12});
  assert.ok(cairo.results.some(r => r.id === "nabil-2024-east-cairo-urban-psi-gnss"));
  const geometry = searchScientificKnowledge("urban SAR layover shadow building scattering built-up", {limit:12});
  assert.ok(geometry.results.some(r => r.id === "gamba-2003-insar-builtup-layover-shadow"));
  assert.ok(geometry.results.some(r => r.limitations?.some(x => /not.*subsurface|not.*cavity/i.test(x))));
});


test("Arabic residential query expands to English urban literature", () => {
  const result = searchScientificKnowledge("المناطق السكنية والمباني في القاهرة", {limit:12});
  assert.equal(result.ok, true);
  assert.ok(result.results.length > 0);
  assert.ok(result.results.some(r => r.id === "guzder-williams-2023-global-intraurban-residential-landuse" ||
    r.id === "nabil-2024-east-cairo-urban-psi-gnss" ||
    r.id === "elfadaly-2024-giza-urban-satellite-change"));
});

test("new global residential land-use study retains output-resolution caveat", () => {
  const result = searchScientificKnowledge("Sentinel-2 global intra-urban residential informal settlement morphology 200 cities", {limit:12});
  const study = result.results.find(r => r.id === "guzder-williams-2023-global-intraurban-residential-landuse");
  assert.ok(study);
  assert.ok(study.limitations.some(x => /does not create 5 m native information/i.test(x)));
  assert.equal(study.training_use, "retrieval_only_no_direct_subsurface_supervised_labels");
});

test("Arabic diacritics, definite articles and attached conjunctions preserve retrieval", () => {
  for (const query of ["الرادار", "السَّكنية", "والسكنية", "المباني والتوسع العمراني"]) {
    const result = searchScientificKnowledge(query, {limit:12});
    assert.equal(result.ok, true, query);
    assert.ok(result.results.length > 0, query);
  }
  const radar = searchScientificKnowledge("الرادار", {limit:12});
  assert.ok(radar.results.some(r => /radar|sar|insar/i.test([r.title,r.sensor,r.platform].join(" "))));
});
test("Egyptian place aliases do not broaden to unrelated generic urban studies", () => {
  const cairo = searchScientificKnowledge("القاهرة", {limit:12});
  assert.ok(cairo.results.some(r => /cairo/i.test([r.title,r.region,r.target,r.abstract_summary].join(" "))));
  assert.ok(!cairo.results.some(r => /italian cities/i.test(r.title)));
  const egypt = searchScientificKnowledge("مصر", {limit:12});
  assert.ok(egypt.results.some(r => /egypt|cairo|nile|farafra|sinai|port said/i.test([r.title,r.region,r.target,r.abstract_summary].join(" "))));
});
test("compound land-use and built-up aliases match canonical phrases", () => {
  for (const query of ["التغير العمراني", "land-use", "land use", "built-up", "built_up"]) {
    const result = searchScientificKnowledge(query, {limit:12});
    assert.equal(result.ok, true, query);
    assert.ok(result.results.length > 0, query);
  }
  const landUse = searchScientificKnowledge("land use", {limit:12});
  assert.ok(landUse.results.some(r => /land.?use/i.test([r.title,r.target,r.abstract_summary].join(" "))));
});


test("global residential evidence tranche is indexed with provenance and limits", () => {
  const informal = searchScientificKnowledge("global informal settlements satellite remote sensing systematic review", {limit:12});
  assert.ok(informal.results.some(r => r.id === "fan-2026-global-informal-settlement-remote-sensing-review"));
  const footprints = searchScientificKnowledge("321075 footprints 44 poverty areas 35 cities manual satellite", {limit:12});
  assert.ok(footprints.results.some(r => r.id === "kraff-2026-global-poverty-area-building-footprints"));
  const buildings = searchScientificKnowledge("GlobalBuildingAtlas global building polygons height PlanetScope", {limit:12});
  assert.ok(buildings.results.some(r => r.id === "zhu-2025-globalbuildingatlas"));
  const morphology = searchScientificKnowledge("GLAMOUR global building morphology Sentinel urban height", {limit:12});
  assert.ok(morphology.results.some(r => r.id === "glamour-2024-global-building-morphology"));
  const subsidence = searchScientificKnowledge("465 cities global urban InSAR land subsidence", {limit:12});
  const study = subsidence.results.find(r => r.id === "wang-2026-global-urban-subsidence-465-cities");
  assert.ok(study);
  assert.ok(study.limitations.some(x => /not.*cavity|no direct evidence/i.test(x)));
  const thermal = searchScientificKnowledge("global satellite urban heat island thermal review", {limit:12});
  assert.ok(thermal.results.some(r => r.id === "diem-2024-global-urban-heat-remote-sensing-review" || r.id === "zhou-2019-global-surface-urban-heat-review"));
});

test("global urban benchmark preserves city-count discrepancy and geographic scope", () => {
  const result = searchScientificKnowledge("GlobalUrbanNet GUN 42 land use categories six continents 226 227 cities", {limit:12});
  const study = result.results.find(r => r.id === "zhong-2023-global-urban-landuse-227-cities");
  assert.ok(study);
  assert.ok(study.limitations.some(x => /226-versus-227/.test(x)));
  assert.ok(study.key_findings.some(x => /eight megacity/i.test(x)));
});


test("scientific search retrieves traceable passages from the versioned chunk index", () => {
  const result = searchScientificKnowledge("GlobalBuildingAtlas PlanetScope building height RMSE", { limit: 8 });
  const study = result.results.find(r => r.id === "zhu-2025-globalbuildingatlas");
  assert.ok(study);
  assert.ok(study.matched_chunks.length > 0);
  assert.ok(study.matched_chunks.every(chunk => chunk.chunk_id.startsWith(study.id + ":")));
  assert.ok(study.matched_sections.includes("findings") || study.matched_sections.includes("methodology"));
  assert.equal(result.total_chunks, 664);
  assert.equal(scientificKnowledgeStats().total_chunks, 664);
  assert.equal(scientificKnowledgeStats().registry_coverage, 131);
});


test("global settlement datasets and scale-comparison evidence are searchable", () => {
  const gurs = searchScientificKnowledge("GURS global urban rural settlements 100m VIIRS OpenStreetMap", {limit:12});
  assert.ok(gurs.results.some(r => r.id === "liu-2024-global-urban-rural-settlement-gurs"));
  const disagreement = searchScientificKnowledge("global urban land product disagreements scale resolution definitions", {limit:12});
  assert.ok(disagreement.results.some(r => r.id === "chakraborty-2024-global-urban-land-product-disagreement"));
  const plateau = searchScientificKnowledge("Qinghai Tibetan Plateau CCDC Sentinel-1 Landsat 1985 2020 settlements", {limit:12});
  const study = plateau.results.find(r => r.id === "li-2025-multisource-multitemporal-urban-rural-settlements-qinghai-tibet");
  assert.ok(study);
  assert.ok(study.limitations.some(x => /resampled to 30 m/i.test(x)));
});

 
test("global building-height and morphology predictions remain classified as modelled", () => {
  const cases = [
    ["GlobalBuildingAtlas PlanetScope predicted building heights", "zhu-2025-globalbuildingatlas"],
    ["GEDI 150 m global urban building height random forest", "ma-2024-global-urban-building-height-gedi"],
    ["GLAMOUR Sentinel-1 Sentinel-2 global building morphology", "glamour-2024-global-building-morphology"]
  ];
  for (const [query,id] of cases) {
    const result = searchScientificKnowledge(query, {limit:12});
    const study = result.results.find(r => r.id === id);
    assert.ok(study);
    assert.equal(study.evidence_class, "modelled");
  }
});

test("GURS retrieval retains global sampling, OSM and nighttime-light limitations", () => {
  const result = searchScientificKnowledge("GURS global urban rural settlement OSM Global North nighttime light bias correction", {limit:12});
  const study = result.results.find(r => r.id === "liu-2024-global-urban-rural-settlement-gurs");
  assert.ok(study);
  assert.ok(study.limitations.some(x => /Global North/i.test(x)));
  assert.ok(study.limitations.some(x => /lights switched off/i.test(x)));
  assert.equal(study.correction_doi, "10.1038/s41597-025-04499-7");
});

 
test("global building-function and settlement monitoring sources are retrievable", () => {
  const obm = searchScientificKnowledge("OpenBuildingMap global residential occupancy 2.7 billion OSM Google Microsoft", {limit:12});
  const obmStudy = obm.results.find(r => r.id === "oostwegel-2025-openbuildingmap-global-semantic-footprints");
  assert.ok(obmStudy);
  assert.ok(obmStudy.limitations.some(x => /OSM tags/i.test(x)));
  const ghsl = searchScientificKnowledge("GHSL R2023A 10m residential non-residential built characteristics", {limit:12});
  assert.ok(ghsl.results.some(r => r.id === "pesaresi-2024-ghsl-earth-observation-population-survey"));
  const wsf = searchScientificKnowledge("WSF Tracker global Sentinel-1 Sentinel-2 biannual 10m 2016 2026", {limit:12});
  const wsfStudy = wsf.results.find(r => r.id === "dlr-2026-world-settlement-footprint-tracker-global");
  assert.ok(wsfStudy);
  assert.ok(wsfStudy.limitations.some(x => /not residential occupancy/i.test(x)));
});

 
test("global residential RAG regression benchmark retrieves expected sources within top 12", () => {
  const cases = [
    ["GURS global urban rural settlements 100m VIIRS OpenStreetMap", "liu-2024-global-urban-rural-settlement-gurs"],
    ["global urban land product disagreement resolution definitions", "chakraborty-2024-global-urban-land-product-disagreement"],
    ["WSF Tracker global Sentinel-1 Sentinel-2 biannual 10m", "dlr-2026-world-settlement-footprint-tracker-global"],
    ["OpenBuildingMap global residential occupancy 2.7 billion OSM Google Microsoft", "oostwegel-2025-openbuildingmap-global-semantic-footprints"],
    ["GHSL R2023A 10m residential non-residential built characteristics", "pesaresi-2024-ghsl-earth-observation-population-survey"],
    ["GlobalBuildingAtlas PlanetScope predicted building heights", "zhu-2025-globalbuildingatlas"],
    ["global informal settlements satellite remote sensing review", "fan-2026-global-informal-settlement-remote-sensing-review"],
    ["global Sentinel-2 urban residential land use mapping cities", "guzder-williams-2023-global-intraurban-residential-landuse"],
    ["multi-city remote sensing diverse urban environments urban heat islands transferability", "chen-2024-multicity-urban-remote-sensing-review"],
    ["sub Saharan Africa slum mapping 529 cities 10m 2016 2022", "buttner-2025-sub-saharan-africa-slum-mapping-529-cities"],
    ["Africa 10m urban rural settlement map Landsat VIIRS DHS 2016 2022", "kakooei-2026-africa-high-resolution-urban-rural-settlement-map"],
    ["Global South informal settlement 12 cities DINOv2 teacher student mIoU", "he-2026-global-south-label-efficient-informal-settlement-mapping"],
    ["China 106 cities Sentinel-1 Sentinel-2 building height volume 2018 2023", "papini-2025-evolving-cityscape-china-building-volume-panel"]
  ];
  const misses = [];
  for (const [query,expectedId] of cases) {
    const result = searchScientificKnowledge(query, {limit:12});
    if (!result.results.some(record => record.id === expectedId)) misses.push({query,expectedId});
  }
  assert.deepEqual(misses, []);
});


test("Arabic clitics, diacritics, place names and accented sensor names normalize safely", () => {
  const radar = searchScientificKnowledge("الرادار", {limit:8});
  assert.ok(radar.results.length > 0);
  const residential = searchScientificKnowledge("السَّكنية", {limit:8});
  assert.ok(residential.results.some(r => r.id === "guzder-williams-2023-global-intraurban-residential-landuse"));
  const attached = searchScientificKnowledge("وبالمباني", {limit:8});
  assert.ok(attached.results.length > 0);
  const cairo = searchScientificKnowledge("القاهرة", {limit:8});
  assert.ok(cairo.results.some(r => /cairo/i.test([r.title,r.region].join(" "))));
  assert.ok(!cairo.results.some(r => r.id === "lenardon-2024-italian-cities-urban-vulnerability-psinsar"));
  const egypt = searchScientificKnowledge("مصر", {limit:8});
  assert.ok(egypt.results.some(r => /egypt|cairo/i.test([r.title,r.region].join(" "))));
  assert.ok(!egypt.results.some(r => r.id === "lenardon-2024-italian-cities-urban-vulnerability-psinsar"));
  const pleiades = searchScientificKnowledge("Pléiades", {limit:8});
  assert.ok(pleiades.results.some(r => r.id === "alrabayah-2024-dead-sea-sinkhole-dl" || r.id === "stewart-2018-qasrawet"));
});


test("named global datasets rank first for exact-name questions", () => {
  const result = searchScientificKnowledge("What is GlobalBuildingAtlas and how does it predict building height?", {limit:1});
  assert.equal(result.results[0]?.id, "zhu-2025-globalbuildingatlas");
  assert.equal(result.results[0]?.named_source_match, true);
});

test("mixed-source settlement products are context-only, not satellite-only evidence", () => {
  for (const [query,id] of [
    ["GURS global urban rural settlement", "liu-2024-global-urban-rural-settlement-gurs"],
    ["GHSL R2023A residential non-residential", "pesaresi-2024-ghsl-earth-observation-population-survey"],
    ["WSF Tracker global settlement extent", "dlr-2026-world-settlement-footprint-tracker-global"]
  ]) {
    const withContext = searchScientificKnowledge(query, {limit:12,includeContext:true});
    assert.ok(withContext.results.some(r => r.id === id));
    const satelliteOnly = searchScientificKnowledge(query, {limit:12,includeContext:false});
    assert.ok(!satelliteOnly.results.some(r => r.id === id));
  }
});


test("acronym-only named dataset search resolves the cited source", () => {
  const result = searchScientificKnowledge("GBA", {limit:1});
  assert.equal(result.results[0]?.id, "zhu-2025-globalbuildingatlas");
  assert.equal(result.results[0]?.named_source_match, true);
});
