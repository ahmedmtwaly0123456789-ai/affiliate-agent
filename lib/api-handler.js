import { neon } from "@neondatabase/serverless";
import { searchScientificKnowledge, scientificKnowledgeStats } from "./scientific-knowledge.js";
import { isValidRawDimension, validateSmallAoiDimensions } from "./aoi-validation.js";

function send(res, status, payload) {
  res.statusCode = status;
  res.setHeader?.("Content-Type", "application/json; charset=utf-8");
  res.setHeader?.("Cache-Control", "no-store");
  res.setHeader?.("X-Content-Type-Options", "nosniff");
  res.end ? res.end(JSON.stringify(payload)) : res.json?.(payload);
}

const modelRegistry = [
  { id: "prithvi-eo-2.0-tiny-tl", family: "IBM-NASA Earth observation foundation model", modalities: ["HLS multispectral", "temporal", "location"], checkpoint: "https://huggingface.co/ibm-nasa-geospatial/Prithvi-EO-2.0-tiny-TL", license: "Apache-2.0", status: "feature-extractor-implemented-not-run", input: "Four aligned HLS V2 scenes; six bands B02/B03/B04/B05/B06/B07; native 30 m; 224x224 context.", note: "Code is implemented but not run on real HLS inputs. Produces contextual tokens only; 224x224 at 30 m covers about 6.72 km square. Not a cavity detector or depth estimator.", implementation: "scripts/extract-prithvi-features.py" },
  { id: "croma-base", family: "Joint radar-optical foundation model", modalities: ["Sentinel-1 SAR", "Sentinel-2 optical", "joint"], checkpoint: "https://huggingface.co/antofuller/CROMA", license: "MIT repository; checkpoint terms pending", status: "candidate", input: "Two SAR and twelve optical channels; default 120x120 patch.", note: "Contextual representation candidate only; exact preprocessing and checkpoint terms require verification." },
  { id: "satmae", family: "Multispectral satellite representation model", modalities: ["multispectral", "temporal"], checkpoint: "https://github.com/sustainlab-group/SatMAE", license: "pending manual review", status: "candidate", note: "Checkpoint-specific preprocessing and substantial compute may be required; no cavity-specific supervision." }
];

function parseJsonBody(req) {
  if (req.body && typeof req.body === "object") return req.body;
  if (typeof req.body === "string") return JSON.parse(req.body);
  return {};
}

export default async function handler(req, res) {
  const url = new URL(req.url || "/", "https://satellite-research.invalid");
  const route = (url.searchParams.get("__satellite_route") || url.pathname.replace(/^\/api\/?/, "")).replace(/^\/+|\/+$/g, "");

  if (req.method === "GET" && (route === "" || route === "health")) {
    return send(res, 200, {
      ok: true, service: "satellite-intelligence-research", status: "foundation-ready",
      databaseConfigured: Boolean(process.env.DATABASE_URL),
      capabilities: ["satellite-catalog", "sentinel1-aoi-acquisition", "sentinel2-aoi-acquisition", "optical-surface-indices", "sar-surface-indicators", "device-geolocation", "research-dashboard", "landsat-catalog-discovery", "copernicus-dem-glo90-terrain-context", "multi-sensor-evidence", "prithvi-contextual-feature-extraction", "scientific-literature-rag", "cited-research-retrieval"],
      limitations: ["No direct satellite imaging of deep cavities", "No cavity-specific model has been trained", "No depth estimate is scientifically validated"]
    });
  }

  if (req.method === "GET" && route === "satellite/models") return send(res, 200, { ok: true, models: modelRegistry });

  if (req.method === "GET" && route === "satellite/knowledge") {
    return send(res, 200, { ok: true, knowledge_base: scientificKnowledgeStats(),
      usage: { search_endpoint: "/api/satellite/knowledge/search?q=desert+radar+penetration", max_results: 12,
        note: "Retrieval-augmented scientific references; not model-weight training or ground truth." } });
  }

  if (req.method === "POST" && route === "satellite/analysis/run") {
    let body;
    try { body = parseJsonBody(req); }
    catch { return send(res, 400, { ok: false, error: "Request body must be valid JSON." }); }
    try {
      const { runScientificAnalysis } = await import("./scientific-analysis-agent.js");
      return send(res, 200, await runScientificAnalysis(body, req.headers || {}));
    } catch (error) {
      const status = Number.isInteger(error.statusCode) ? error.statusCode :
        (error instanceof RangeError || error instanceof TypeError ? 400 : 500);
      return send(res, status, { ok: false, error: error.message || "Unable to run scientific analysis." });
    }
  }

  if (req.method === "POST" && route === "satellite/analysis/context") {
    let body;
    try { body = parseJsonBody(req); }
    catch { return send(res, 400, { ok: false, error: "Request body must be valid JSON." }); }
    try {
      const { buildScientificAnalysisContext } = await import("./scientific-analysis-context.js");
      return send(res, 200, buildScientificAnalysisContext(body));
    } catch (error) {
      const status = error instanceof RangeError || error instanceof TypeError ? 400 : 500;
      return send(res, status, { ok: false, error: error.message || "Unable to build scientific analysis context." });
    }
  }

  if (req.method === "GET" && route === "satellite/knowledge/search") {
    const query = (url.searchParams.get("q") || "").trim();
    if (!query) return send(res, 400, { ok: false, error: "Query parameter q is required." });
    if (query.length > 500) return send(res, 400, { ok: false, error: "Query must be 500 characters or fewer." });
    const requestedLimit = Number(url.searchParams.get("limit") || 6);
    if (!Number.isInteger(requestedLimit) || requestedLimit < 1 || requestedLimit > 12) {
      return send(res, 400, { ok: false, error: "limit must be an integer from 1 to 12." });
    }
    const includeContext = url.searchParams.get("include_context") !== "false";
    return send(res, 200, searchScientificKnowledge(query, { limit: requestedLimit, includeContext }));
  }

  if (!process.env.DATABASE_URL && ["satellite/status", "satellite/overview", "satellite/areas"].includes(route)) {
    return send(res, 503, { ok: false, database: "not_configured", error: "Research database is not configured." });
  }

  if (req.method === "GET" && route === "satellite/status") {
    try {
      const sql = neon(process.env.DATABASE_URL);
      const rows = await sql.query("SELECT to_regnamespace('satellite_research') IS NOT NULL AS schema_ready");
      return send(res, 200, { ok: true, database: rows?.[0]?.schema_ready ? "connected" : "schema_pending", schema: "satellite_research" });
    } catch { return send(res, 503, { ok: false, error: "Database status unavailable." }); }
  }

  if (req.method === "POST" && route === "satellite/areas") {
    let body;
    try { body = parseJsonBody(req); } catch { return send(res, 400, { ok: false, error: "Request body must be valid JSON." }); }
    const latitude = Number(body.latitude), longitude = Number(body.longitude);
    if (!isValidRawDimension(body.side_meters) || !isValidRawDimension(body.buffer_meters)) {
      return send(res, 400, { ok: false, error: "Target side and context buffer must be provided as numeric values; an explicit zero buffer is allowed." });
    }
    const side = Number(body.side_meters), buffer = Number(body.buffer_meters);
    const country = String(body.country_code || "EG").toUpperCase();
    if (!Number.isFinite(latitude) || latitude < -90 || latitude > 90 || !Number.isFinite(longitude) || longitude < -180 || longitude > 180) {
      return send(res, 400, { ok: false, error: "Valid WGS84 latitude and longitude are required." });
    }
    if (!validateSmallAoiDimensions(side, buffer) || !/^[A-Z]{2}$/.test(country)) {
      return send(res, 400, { ok: false, error: "Target side must be 1–30 metres (maximum 900 m²) and context buffer 0–1000 metres per side; country code must be ISO-2." });
    }
    const accuracy = body.location_accuracy_m == null ? null : Number(body.location_accuracy_m);
    if (accuracy !== null && (!Number.isFinite(accuracy) || accuracy < 0 || accuracy > 100000)) return send(res, 400, { ok: false, error: "Location accuracy must be a non-negative value in metres." });
    const locationMethod = body.location_method === "device_geolocation" ? "device_geolocation" : "manual";
    const name = "Phone GPS study " + new Date().toISOString() + " " + latitude.toFixed(5) + "," + longitude.toFixed(5);
    const geometry = { type: "Point", coordinates: [longitude, latitude], properties: { target_side_meters: side, context_buffer_meters: buffer, location_accuracy_m: accuracy, location_timestamp: body.location_timestamp || null, location_method: locationMethod } };
    try {
      const sql = neon(process.env.DATABASE_URL);
      const rows = await sql.query(
        "INSERT INTO satellite_research.study_areas (name, country_code, geometry_geojson, description) VALUES ($1, $2, $3::jsonb, $4) RETURNING area_id, name, country_code, geometry_geojson, created_at",
        [name, country, JSON.stringify(geometry), "Target " + side + "m square; context buffer " + buffer + "m per side; location method " + locationMethod + "; reported horizontal accuracy " + (accuracy === null ? "unknown" : accuracy + "m") + "."]
      );
      return send(res, 201, { ok: true, area: rows[0] });
    } catch (error) {
      return send(res, 503, { ok: false, error: "Unable to save study area. Check database migration and connection.", detail: process.env.NODE_ENV === "development" ? String(error.message || error) : undefined });
    }
  }

  if (req.method === "GET" && route === "satellite/overview") {
    try {
      const sql = neon(process.env.DATABASE_URL);
      const [schemaRows] = await Promise.all([sql.query("SELECT to_regnamespace('satellite_research') IS NOT NULL AS schema_ready")]);
      if (!schemaRows?.[0]?.schema_ready) return send(res, 200, { ok: true, database: "schema_pending", counts: {}, areas: [], observations: [], candidates: [] });
      const [counts, areas, observations, candidates] = await Promise.all([
        sql.query("SELECT (SELECT COUNT(*)::int FROM satellite_research.study_areas) AS study_areas, (SELECT COUNT(*)::int FROM satellite_research.source_assets) AS source_assets, (SELECT COUNT(*)::int FROM satellite_research.observations) AS observations, (SELECT COUNT(*)::int FROM satellite_research.candidate_sites) AS candidate_sites, (SELECT COUNT(*)::int FROM satellite_research.reference_samples WHERE depth_verified = TRUE) AS verified_depth_references"),
        sql.query("SELECT area_id, name, country_code, geometry_geojson, created_at FROM satellite_research.study_areas ORDER BY created_at DESC LIMIT 100"),
        sql.query("SELECT o.observation_id, o.area_id, a.name AS area_name, o.indicator_type, o.value, o.confidence, o.method_version, o.observed_at FROM satellite_research.observations o LEFT JOIN satellite_research.study_areas a ON a.area_id = o.area_id ORDER BY o.observed_at DESC LIMIT 100"),
        sql.query("SELECT c.candidate_id, c.area_id, a.name AS area_name, c.indicator_score, c.uncertainty, c.depth_estimate_m, c.depth_validation_status, c.status, c.evidence, c.created_at FROM satellite_research.candidate_sites c LEFT JOIN satellite_research.study_areas a ON a.area_id = c.area_id ORDER BY c.created_at DESC LIMIT 100")
      ]);
      return send(res, 200, { ok: true, database: "connected", counts: counts[0], areas, observations, candidates, models: modelRegistry });
    } catch {
      return send(res, 503, { ok: false, database: "error", error: "Unable to load research dashboard data." });
    }
  }

  return send(res, 404, { ok: false, error: "Route not found." });
}
