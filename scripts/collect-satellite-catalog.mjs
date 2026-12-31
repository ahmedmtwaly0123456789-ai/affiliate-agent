import { neon } from "@neondatabase/serverless";

const STAC_URL = "https://stac.dataspace.copernicus.eu/v1/search";
const MAX_SIDE_METERS = 100;
const MAX_ITEMS_PER_COLLECTION = 100;
const COLLECTIONS = new Set(["sentinel-1-grd", "sentinel-2-l2a"]);

export function parseBbox(value) {
  const bbox = String(value || "").split(",").map(Number);
  if (bbox.length !== 4 || bbox.some((n) => !Number.isFinite(n))) {
    throw new Error("STAC_BBOX must be west,south,east,north.");
  }
  const [west, south, east, north] = bbox;
  if (west < -180 || east > 180 || south < -90 || north > 90 || west >= east || south >= north) {
    throw new Error("STAC_BBOX coordinates are invalid WGS84 bounds.");
  }
  return bbox;
}

// Build a local square AOI in metres around a WGS84 centre.
// This is a geographic search window, not a claim about sensor ground resolution.
export function squareBboxFromCenter(latitude, longitude, sideMeters = 10) {
  const lat = Number(latitude);
  const lon = Number(longitude);
  const side = Number(sideMeters);
  if (!Number.isFinite(lat) || lat < -90 || lat > 90) throw new Error("CENTER_LAT must be between -90 and 90.");
  if (!Number.isFinite(lon) || lon < -180 || lon > 180) throw new Error("CENTER_LON must be between -180 and 180.");
  if (!Number.isFinite(side) || side < 1 || side > MAX_SIDE_METERS) {
    throw new Error(`SIDE_METERS must be between 1 and ${MAX_SIDE_METERS} metres.`);
  }
  if (Math.abs(lat) >= 89.9) throw new Error("A square AOI is not supported this close to the poles.");
  const half = side / 2;
  const latOffset = half / 111320;
  const lonOffset = half / (111320 * Math.cos(lat * Math.PI / 180));
  return [lon - lonOffset, lat - latOffset, lon + lonOffset, lat + latOffset];
}

function dateRange(start, end) {
  const from = new Date(start);
  const to = new Date(end);
  if (!Number.isFinite(from.getTime()) || !Number.isFinite(to.getTime()) || from > to) {
    throw new Error("STAC_START_DATE and STAC_END_DATE must be valid ordered dates.");
  }
  return `${from.toISOString()}/${to.toISOString()}`;
}

export function normalizeFeature(feature, collectionId) {
  const p = feature.properties || {};
  const assets = Object.entries(feature.assets || {}).map(([key, asset]) => ({
    key, type: asset.type || null, roles: asset.roles || [], title: asset.title || null
  }));
  const sensor = collectionId === "sentinel-1-grd" ? "Sentinel-1 SAR" : "Sentinel-2 MSI";
  return {
    provider: "Copernicus Data Space",
    collection_id: collectionId,
    item_id: feature.id,
    acquisition_time: p.datetime || p["start_datetime"] || null,
    sensor,
    bands: JSON.stringify(assets.map((a) => a.key)),
    resolution_m: Number.isFinite(Number(p["gsd"])) ? Number(p["gsd"]) : null,
    cloud_cover: Number.isFinite(Number(p["eo:cloud_cover"])) ? Number(p["eo:cloud_cover"]) : null,
    footprint_geojson: JSON.stringify(feature.geometry || null),
    asset_metadata: JSON.stringify({
      bbox: feature.bbox || null,
      platform: p.platform || null,
      instruments: p.instruments || [],
      processing_level: p["processing:level"] || null,
      assets,
      stac_version: feature.stac_version || null,
      item_self_link: (feature.links || []).find((link) => link.rel === "self")?.href || null
    })
  };
}

async function searchCollection(collection, bbox, datetime) {
  const response = await fetch(STAC_URL, {
    method: "POST",
    headers: { "content-type": "application/json", accept: "application/geo+json" },
    body: JSON.stringify({ bbox, datetime, collections: [collection], limit: MAX_ITEMS_PER_COLLECTION })
  });
  if (!response.ok) throw new Error(`Copernicus STAC returned HTTP ${response.status} for ${collection}.`);
  const payload = await response.json();
  return Array.isArray(payload.features) ? payload.features : [];
}

async function main() {
  if (!process.env.DATABASE_URL) throw new Error("DATABASE_URL is required.");
  const bbox = squareBboxFromCenter(
    process.env.STAC_CENTER_LAT,
    process.env.STAC_CENTER_LON,
    process.env.STAC_SIDE_METERS || "10"
  );
  const datetime = dateRange(process.env.STAC_START_DATE || "2025-01-01", process.env.STAC_END_DATE || new Date().toISOString().slice(0, 10));
  const requested = (process.env.STAC_COLLECTIONS || "sentinel-1-grd,sentinel-2-l2a").split(",").map((s) => s.trim()).filter(Boolean);
  if (!requested.length || requested.some((id) => !COLLECTIONS.has(id))) throw new Error("STAC_COLLECTIONS may contain sentinel-1-grd and/or sentinel-2-l2a only.");

  const sql = neon(process.env.DATABASE_URL);
  let found = 0;
  let inserted = 0;
  for (const collection of requested) {
    const features = await searchCollection(collection, bbox, datetime);
    found += features.length;
    for (const feature of features) {
      if (!feature.id) continue;
      const item = normalizeFeature(feature, collection);
      const result = await sql.query(
        `INSERT INTO satellite_research.source_assets
          (provider, collection_id, item_id, acquisition_time, sensor, bands, resolution_m, cloud_cover, footprint_geojson, asset_metadata, license)
         VALUES ($1,$2,$3,$4,$5,$6::jsonb,$7,$8,$9::jsonb,$10::jsonb,'review_required')
         ON CONFLICT (provider, collection_id, item_id) DO UPDATE SET
          acquisition_time=EXCLUDED.acquisition_time, sensor=EXCLUDED.sensor, bands=EXCLUDED.bands,
          resolution_m=EXCLUDED.resolution_m, cloud_cover=EXCLUDED.cloud_cover,
          footprint_geojson=EXCLUDED.footprint_geojson, asset_metadata=EXCLUDED.asset_metadata
         RETURNING (xmax = 0) AS was_inserted`,
        [item.provider, item.collection_id, item.item_id, item.acquisition_time, item.sensor,
          item.bands, item.resolution_m, item.cloud_cover, item.footprint_geojson, item.asset_metadata]
      );
      if (result?.[0]?.was_inserted) inserted++;
    }
    console.log(JSON.stringify({ collection, items_found: features.length }));
  }
  console.log(JSON.stringify({
    center: { latitude: Number(process.env.STAC_CENTER_LAT), longitude: Number(process.env.STAC_CENTER_LON) },
    side_meters: Number(process.env.STAC_SIDE_METERS || 10),
    area_m2_approx: Number(process.env.STAC_SIDE_METERS || 10) ** 2,
    bbox, datetime, collections: requested, items_found: found, new_items_inserted: inserted,
    note: "Metadata only; no raster pixels downloaded and no subsurface depth inferred."
  }));
}

if (import.meta.url === `file://${process.argv[1]}`) {
  main().catch((error) => { console.error(error.message); process.exitCode = 1; });
}
