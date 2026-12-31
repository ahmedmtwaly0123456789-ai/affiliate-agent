import { createHash } from "node:crypto";
import fs from "node:fs";
import { neon } from "@neondatabase/serverless";

export function makeAreaIdentity(targetBbox, sideMeters, countryCode = "EG") {
  const canonical = JSON.stringify({ targetBbox: targetBbox.map((n) => Number(n)), sideMeters: Number(sideMeters), countryCode });
  return createHash("sha256").update(canonical).digest("hex").slice(0, 20);
}

export function bboxPolygon(bbox) {
  const [west, south, east, north] = bbox.map(Number);
  return {
    type: "Polygon",
    coordinates: [[[west, south], [east, south], [east, north], [west, north], [west, south]]]
  };
}

function readJson(path) {
  return JSON.parse(fs.readFileSync(path, "utf8"));
}

async function upsertSource(sql, { areaId, sensor, collectionId, itemId, bands, metadata, footprint }) {
  const rows = await sql.query(
    `INSERT INTO satellite_research.source_assets
      (provider, collection_id, item_id, sensor, bands, resolution_m, footprint_geojson, asset_metadata, license)
     VALUES ('Copernicus Sentinel Hub Process API',$1,$2,$3,$4::jsonb,10,$5::jsonb,$6::jsonb,'review_required')
     ON CONFLICT (provider, collection_id, item_id) DO UPDATE SET
      sensor=EXCLUDED.sensor, bands=EXCLUDED.bands, resolution_m=EXCLUDED.resolution_m,
      footprint_geojson=EXCLUDED.footprint_geojson, asset_metadata=EXCLUDED.asset_metadata
     RETURNING asset_id`,
    [collectionId, itemId, sensor, JSON.stringify(bands), JSON.stringify(footprint), JSON.stringify(metadata)]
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
    footprint
  });
  const radarAssetId = await upsertSource(sql, {
    areaId, sensor: "Sentinel-1 IW GRD", collectionId: "sentinel-1-grd",
    itemId: itemId + "-s1", bands: s1meta.polarizations || [],
    metadata: { ...s1meta, local_raster: "sentinel1-context.tif", context_bbox: s1meta.context_bbox_wgs84 },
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

  console.log(JSON.stringify({
    ok: true, area_id: areaId, area_key: areaName,
    source_assets_upserted: 2, observations_upserted: 2,
    stored: ["optical_surface_indices", "sar_backscatter_context"],
    note: "Surface observations only; no cavity confirmation or depth estimate."
  }));
}

if (import.meta.url === `file://${process.argv[1]}`) {
  main().catch((error) => {
    console.error(error.message);
    process.exitCode = 1;
  });
}
