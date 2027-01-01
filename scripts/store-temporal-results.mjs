import { neon } from "@neondatabase/serverless";
import fs from "node:fs";
import { makeAreaIdentity, bboxPolygon } from "../lib/aoi-identity.js";

const report=JSON.parse(fs.readFileSync("temporal-report.json","utf8"));
const quality=JSON.parse(fs.readFileSync("temporal-evidence-quality.json","utf8"));
const evidenceLedger=JSON.parse(fs.readFileSync("multimodal-evidence-ledger.json","utf8"));
if(evidenceLedger.method_version!=="multimodal-satellite-evidence-ledger-v1"||!evidenceLedger.fusion_policy||evidenceLedger.fusion_policy.numeric_fusion_score!==null||evidenceLedger.fusion_policy.cavity_probability!==null||evidenceLedger.fusion_policy.depth_estimate_m!==null) throw new Error("Multimodal evidence ledger is invalid or violates no-fusion scientific policy.");
if(!Number.isInteger(evidenceLedger.evidence_family_count)||evidenceLedger.evidence_family_count<0) throw new Error("Multimodal evidence ledger family count is invalid.");
if(!process.env.DATABASE_URL) throw new Error("DATABASE_URL is required.");
if(!report.aoi?.target_bbox_wgs84||!Array.isArray(report.period_results)||!report.period_results.length) throw new Error("Temporal report is incomplete.");
const country=(process.env.AREA_COUNTRY_CODE||"EG").toUpperCase();
if(!/^[A-Z]{2}$/.test(country)) throw new Error("AREA_COUNTRY_CODE must be ISO-2.");
const identity=makeAreaIdentity(report.aoi.target_bbox_wgs84,Number(report.aoi.target_side_meters),country);
const footprint=bboxPolygon(report.aoi.target_bbox_wgs84);
const sql=neon(process.env.DATABASE_URL);
const areas=await sql.query(
 "INSERT INTO satellite_research.study_areas (name,country_code,geometry_geojson,description) VALUES ($1,$2,$3::jsonb,$4) ON CONFLICT(name) DO UPDATE SET description=EXCLUDED.description RETURNING area_id",
 ["satellite-aoi-"+identity,country,JSON.stringify(footprint),"Multi-temporal Sentinel-1/2 surface indicator study; no subsurface depth inference."]
);
const areaId=areas[0]?.area_id;
if(!areaId) throw new Error("Unable to resolve study area.");
let assetCount=0,observationCount=0;
for(const period of report.period_results){
 const start=period.period.start,end=period.period.end,id=period.period_id;
 const srcs=[
  {sensor:"Sentinel-2 MSI L2A",collection:"sentinel-2-l2a",bands:period.sentinel2_metadata.bands||[],metadata:period.sentinel2_metadata,suffix:"s2"},
  {sensor:"Sentinel-1 IW GRD",collection:"sentinel-1-grd",bands:period.sentinel1_metadata.polarizations||[],metadata:period.sentinel1_metadata,suffix:"s1"}
 ];
 const assetIds={};
 for(const src of srcs){
  const rows=await sql.query(
   "INSERT INTO satellite_research.source_assets (provider,collection_id,item_id,sensor,bands,resolution_m,footprint_geojson,asset_metadata,license) VALUES ('Copernicus Sentinel Hub Process API',$1,$2,$3,$4::jsonb,NULL,$5::jsonb,$6::jsonb,'review_required') ON CONFLICT(provider,collection_id,item_id) DO UPDATE SET asset_metadata=EXCLUDED.asset_metadata RETURNING asset_id",
   [src.collection,id+"-"+src.suffix,src.sensor,JSON.stringify(src.bands),JSON.stringify(footprint),JSON.stringify(src.metadata)]
  );
  assetIds[src.suffix]=rows[0].asset_id;assetCount++;
 }
 const entries=[
  {asset:assetIds.s2,type:"optical_surface_indices",value:period.optical,version:"optical-indices-context-v2"},
  {asset:assetIds.s1,type:"sar_backscatter_context",value:period.radar,version:"sar-backscatter-context-v1"}
 ];
 for(const e of entries){
  await sql.query(
   "INSERT INTO satellite_research.observations (area_id,asset_id,indicator_type,value,method_version,observation_key,observed_at) VALUES ($1,$2,$3,$4::jsonb,$5,$6,$7::timestamptz) ON CONFLICT(observation_key) DO UPDATE SET value=EXCLUDED.value,method_version=EXCLUDED.method_version,observed_at=EXCLUDED.observed_at",
   [areaId,e.asset,e.type,JSON.stringify(e.value),e.version,identity+":"+e.type+":"+start+":"+end,end+"T12:00:00Z"]
  );observationCount++;
 }
 await sql.query(
  "INSERT INTO satellite_research.observations (area_id,indicator_type,value,method_version,observation_key,observed_at) VALUES ($1,'temporal_surface_change',$2::jsonb,$3,$4,$5::timestamptz) ON CONFLICT(observation_key) DO UPDATE SET value=EXCLUDED.value,method_version=EXCLUDED.method_version,observed_at=EXCLUDED.observed_at",
  [areaId,JSON.stringify({period:period.period,period_id:id,optical_target_indices:period.optical.target_indices||{},optical_target_vs_context:period.optical.target_vs_context||{},radar_target_stats:period.radar.target_stats||{},radar_target_vs_context:period.radar.target_vs_context||{},target_sampling:{optical:period.optical.target_sampling_status,radar:period.radar.target_sampling_status},interpretation_status:"exploratory_surface_change_screening"}),report.method_version,identity+":temporal:"+start+":"+end,end+"T12:00:00Z"]
 );observationCount++;
}
const first=report.temporal_design.periods[0],last=report.temporal_design.periods[report.temporal_design.periods.length-1];
await sql.query(
 "INSERT INTO satellite_research.observations (area_id,indicator_type,value,method_version,observation_key) VALUES ($1,'temporal_change_summary',$2::jsonb,$3,$4) ON CONFLICT(observation_key) DO UPDATE SET value=EXCLUDED.value,method_version=EXCLUDED.method_version,observed_at=NOW()",
 [areaId,JSON.stringify({temporal_design:report.temporal_design,between_period_changes:report.between_period_changes,quality_and_interpretation:report.quality_and_interpretation,temporal_evidence_quality:quality}),report.method_version,identity+":temporal-summary:"+first.start+":"+last.end]
);
observationCount++;

const ancillary=report.ancillary_sources||{};
if(ancillary.dem_metadata){
 const demRows=await sql.query(
  "INSERT INTO satellite_research.source_assets (provider,collection_id,item_id,sensor,bands,resolution_m,footprint_geojson,asset_metadata,license) VALUES ('Copernicus Sentinel Hub Process API','copernicus-dem-glo90','dem-' || $1,'Copernicus DEM GLO-90',$2::jsonb,90,$3::jsonb,$4::jsonb,'Copernicus DEM GLO-90 free and open; attribution required') ON CONFLICT(provider,collection_id,item_id) DO UPDATE SET asset_metadata=EXCLUDED.asset_metadata RETURNING asset_id",
  [identity,JSON.stringify(["DEM","dataMask"]),JSON.stringify(footprint),JSON.stringify(ancillary.dem_metadata)]
 );
 await sql.query(
  "INSERT INTO satellite_research.observations (area_id,asset_id,indicator_type,value,method_version,observation_key) VALUES ($1,$2,'regional_terrain_context',$3::jsonb,'copernicus-dem-glo90-terrain-v1',$4) ON CONFLICT(observation_key) DO UPDATE SET value=EXCLUDED.value,method_version=EXCLUDED.method_version,observed_at=NOW()",
  [areaId,demRows[0].asset_id,JSON.stringify(ancillary.terrain||{}),identity+":terrain-context"]
 );
 assetCount++;observationCount++;
}
if(ancillary.landsat_catalog){
 await sql.query(
  "INSERT INTO satellite_research.observations (area_id,indicator_type,value,method_version,observation_key) VALUES ($1,'landsat_catalog_discovery',$2::jsonb,'cdse-stac-landsat-discovery-v1',$3) ON CONFLICT(observation_key) DO UPDATE SET value=EXCLUDED.value,method_version=EXCLUDED.method_version,observed_at=NOW()",
  [areaId,JSON.stringify(ancillary.landsat_catalog),identity+":landsat-catalog:"+report.temporal_design.periods[0].start+":"+report.temporal_design.periods[report.temporal_design.periods.length-1].end]
 );
 observationCount++;
}

const ledgerFirst=report.temporal_design.periods[0],ledgerLast=report.temporal_design.periods[report.temporal_design.periods.length-1];
await sql.query(
 "INSERT INTO satellite_research.observations (area_id,indicator_type,value,method_version,observation_key,observed_at) VALUES ($1,$2,$3::jsonb,$4,$5,NOW()) ON CONFLICT(observation_key) DO UPDATE SET value=EXCLUDED.value,method_version=EXCLUDED.method_version,observed_at=NOW()",
 [areaId,"multimodal_surface_evidence_ledger",JSON.stringify(evidenceLedger),evidenceLedger.method_version,identity+":multimodal-ledger:"+ledgerFirst.start+":"+ledgerLast.end]
);
observationCount++;
console.log(JSON.stringify({ok:true,area_id:areaId,periods:report.period_results.length,source_assets_upserted:assetCount,observations_upserted:observationCount,multimodal_ledger_persisted:true,interpretation:"surface indicators only; no cavity detection or depth estimate"}));
