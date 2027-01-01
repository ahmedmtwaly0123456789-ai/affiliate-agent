import { createHash } from "node:crypto";
import fs from "node:fs";
import { neon } from "@neondatabase/serverless";

import { makeAreaIdentity, bboxPolygon } from "../lib/aoi-identity.js";

function readJson(path) {
  return JSON.parse(fs.readFileSync(path, "utf8"));
}

async function upsertSource(sql, { areaId, sensor, collectionId, itemId, bands, metadata, footprint, resolutionM = null }) {
  const rows = await sql.query(
    `INSERT INTO satellite_research.source_assets
      (provider, collection_id, item_id, sensor, bands, resolution_m, footprint_geojson, asset_metadata, license)
     VALUES ('Copernicus Sentinel Hub Process API',$1,$2,$3,$4::jsonb,$5,$6::jsonb,$7::jsonb,'review_required')
     ON CONFLICT (provider, collection_id, item_id) DO UPDATE SET
      sensor=EXCLUDED.sensor, bands=EXCLUDED.bands, resolution_m=EXCLUDED.resolution_m,
      footprint_geojson=EXCLUDED.footprint_geojson, asset_metadata=EXCLUDED.asset_metadata
     RETURNING asset_id`,
    [collectionId, itemId, sensor, JSON.stringify(bands), resolutionM, JSON.stringify(footprint), JSON.stringify(metadata)]
  );
  if (!rows?.[0]?.asset_id) throw new Error(`Could not persist source asset for ${collectionId}.`);
  return rows[0].asset_id;
}

async function upsertObservation(sql, { areaId, assetId, key, type, value, methodVersion }) {
  await sql.query(
    `INSERT INTO satellite_research.observations
      (area_id, asset_id, indicator_type, value, method_version, observation_key)
     VALUES ($1,$2,$3,$4::jsonb,$5,$6)
     ON CONFLICT (observation_key) DO UPDATE SET
      area_id=EXCLUDED.area_id, asset_id=EXCLUDED.asset_id,
      indicator_type=EXCLUDED.indicator_type, value=EXCLUDED.value,
      method_version=EXCLUDED.method_version, observed_at=NOW()`,
    [areaId, assetId, type, JSON.stringify(value), methodVersion, key]
  );
}

async function main() {
  if (!process.env.DATABASE_URL) throw new Error("DATABASE_URL is required.");
  const s2meta = readJson("sentinel2-context.tif.json");
  const s1meta = readJson("sentinel1-context.tif.json");
  const optical = readJson("optical-indicators.json");
  const radar = readJson("radar-indicators.json");
  const urbanContext = readJson("urban-context-summary.json");
  const urbanSarQuality = readJson("urban-sar-quality-summary.json");
  const targetBbox = s2meta.target_bbox_wgs84;
  const contextBbox = s2meta.context_bbox_wgs84;
  if (!Array.isArray(targetBbox) || targetBbox.length !== 4 || !Array.isArray(contextBbox)) {
    throw new Error("Acquisition metadata is missing valid AOI bounds.");
  }
  if (JSON.stringify(targetBbox) !== JSON.stringify(s1meta.target_bbox_wgs84)) {
    throw new Error("Optical and radar target bounds do not match.");
  }
  const countryCode = (process.env.AREA_COUNTRY_CODE || "EG").toUpperCase();
  if (!/^[A-Z]{2}$/.test(countryCode)) throw new Error("AREA_COUNTRY_CODE must be a two-letter ISO country code.");
  const sideMeters = Number(s2meta.target_side_meters);
  const areaHash = makeAreaIdentity(targetBbox, sideMeters, countryCode);
  const areaName = `satellite-aoi-${areaHash}`;
  const footprint = bboxPolygon(targetBbox);
  const sql = neon(process.env.DATABASE_URL);

  const areaRows = await sql.query(
    `INSERT INTO satellite_research.study_areas (name, country_code, geometry_geojson, description)
     VALUES ($1,$2,$3::jsonb,$4)
     ON CONFLICT (name) DO UPDATE SET
      country_code=EXCLUDED.country_code, geometry_geojson=EXCLUDED.geometry_geojson,
      description=EXCLUDED.description
     RETURNING area_id`,
    [areaName, countryCode, JSON.stringify(footprint), `Target area ${sideMeters}m square; surface-indicator research only.`]
  );
  const areaId = areaRows?.[0]?.area_id;
  if (!areaId) throw new Error("Could not persist study area.");

  const startDate = s2meta.acquisition_window?.[0] || "unknown";
  const endDate = s2meta.acquisition_window?.[1] || "unknown";
  const itemId = `process-${areaHash}-${startDate}-${endDate}`;
  const opticalAssetId = await upsertSource(sql, {
    areaId, sensor: "Sentinel-2 MSI L2A", collectionId: "sentinel-2-l2a",
    itemId: itemId + "-s2", bands: s2meta.bands || [],
    metadata: { ...s2meta, local_raster: "sentinel2-context.tif", context_bbox: contextBbox },
    resolutionM: null, // Mixed native band resolutions; see native_resolution_by_band_m.
    footprint
  });
  const radarAssetId = await upsertSource(sql, {
    areaId, sensor: "Sentinel-1 IW GRD", collectionId: "sentinel-1-grd",
    itemId: itemId + "-s1", bands: s1meta.polarizations || [],
    metadata: { ...s1meta, local_raster: "sentinel1-context.tif", context_bbox: s1meta.context_bbox_wgs84 },
    resolutionM: null, // Beam-dependent range/azimuth resolution is not one scalar; retain it in metadata.
    footprint
  });

  await upsertObservation(sql, {
    areaId, assetId: opticalAssetId, key: `${areaHash}:optical:${startDate}:${endDate}`,
    type: "optical_surface_indices", value: optical, methodVersion: "optical-indices-context-v2"
  });
  await upsertObservation(sql, {
    areaId, assetId: radarAssetId, key: `${areaHash}:radar:${startDate}:${endDate}`,
    type: "sar_backscatter_context", value: radar, methodVersion: "sar-backscatter-context-v1"
  });

  await upsertObservation(sql, {
    areaId, assetId: opticalAssetId, key: `${areaHash}:urban-context:${startDate}:${endDate}`,
    type: "urban_surface_context_classes", value: urbanContext, methodVersion: "urban-context-builder-v1"
  });
  await upsertObservation(sql, {
    areaId, assetId: radarAssetId, key: `${areaHash}:urban-sar-quality:${startDate}:${endDate}`,
    type: "urban_sar_surface_quality", value: urbanSarQuality, methodVersion: "urban-sar-quality-masks-v1"
  });

  const timeSeriesManifest = readJson("sentinel2-timeseries/manifest.json");
  const timeSeriesSummary = readJson("sentinel2-timeseries/historical-urban-timeseries.json");
  let timeSeriesAssets = 0;
  for (const scene of timeSeriesManifest.scenes || []) {
    const sceneAssetId = await upsertSource(sql, {
      areaId, sensor: "Sentinel-2 MSI L2A", collectionId: "sentinel-2-l2a",
      itemId: scene.catalog_item_id, bands: ["B02", "B03", "B04", "B08", "B11", "SCL"],
      metadata: {
        catalog_item_id: scene.catalog_item_id, acquisition_datetime_utc: scene.datetime,
        mgrs_tile: scene.mgrs_tile, scene_cloud_cover_percent: scene.cloud_cover_percent,
        local_raster: scene.raster, source_manifest: "sentinel2-timeseries/manifest.json"
      }, resolutionM: null, footprint
    });
    await upsertObservation(sql, {
      areaId, assetId: sceneAssetId, key: `${areaHash}:s2-urban-date:${scene.date}:${scene.catalog_item_id}`,
      type: "urban_surface_context_multitemporal", value: scene.summary,
      methodVersion: "sentinel2-multitemporal-urban-change-v1"
    });
    timeSeriesAssets += 1;
  }
  await upsertObservation(sql, {
    areaId, assetId: opticalAssetId, key: `${areaHash}:s2-urban-change:${startDate}:${endDate}`,
    type: "urban_surface_change_timeseries", value: timeSeriesSummary,
    methodVersion: "sentinel2-multitemporal-urban-change-v1"
  });

  console.log(JSON.stringify({
    ok: true, area_id: areaId, area_key: areaName,
    source_assets_upserted: 2 + timeSeriesAssets, observations_upserted: 5 + timeSeriesAssets,
    stored: ["optical_surface_indices", "sar_backscatter_context", "urban_surface_context_classes", "urban_sar_surface_quality", "urban_surface_context_multitemporal", "urban_surface_change_timeseries"],
    note: "Surface observations and quality metadata only; no cavity confirmation or depth estimate."
  }));
}

main().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
