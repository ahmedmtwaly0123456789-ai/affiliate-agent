import { neon } from "@neondatabase/serverless";

function send(res, status, payload) {
  res.statusCode = status;
  res.setHeader?.("Content-Type", "application/json; charset=utf-8");
  res.setHeader?.("Cache-Control", "no-store");
  res.end ? res.end(JSON.stringify(payload)) : res.json?.(payload);
}

const modelRegistry = [
  {
    id: "prithvi-eo-2.0-100m-tl",
    family: "IBM-NASA Earth observation foundation model",
    modalities: ["multispectral", "temporal", "location"],
    checkpoint: "https://huggingface.co/ibm-nasa-geospatial/Prithvi-EO-2.0-100M-TL",
    license: "Apache-2.0",
    status: "candidate",
    note: "Pretrained on HLS at 30 m; harmonization and resampling are required. Not trained to detect underground cavities."
  },
  {
    id: "croma-base",
    family: "Radar-optical foundation model",
    modalities: ["Sentinel-1 SAR", "Sentinel-2 optical"],
    checkpoint: "https://huggingface.co/antofuller/CROMA",
    license: "pending manual review",
    status: "candidate",
    note: "Pretrained weights exist; requires 2 SAR and 12 optical channels with 120×120-pixel context."
  },
  {
    id: "satmae",
    family: "Multispectral satellite representation model",
    modalities: ["multispectral", "temporal"],
    checkpoint: "https://github.com/sustainlab-group/SatMAE",
    license: "pending manual review",
    status: "candidate",
    note: "Checkpoint-specific preprocessing and substantial compute may be required; no cavity-specific supervision."
  }
];

export default async function handler(req, res) {
  const url = new URL(req.url || "/", "https://satellite-research.invalid");
  const route = (url.searchParams.get("__satellite_route") || url.pathname.replace(/^\/api\/?/, "")).replace(/^\/+|\/+$/g, "");

  if (req.method === "GET" && (route === "" || route === "health")) {
    return send(res, 200, {
      ok: true,
      service: "satellite-intelligence-research",
      status: "foundation-ready",
      databaseConfigured: Boolean(process.env.DATABASE_URL),
      capabilities: ["satellite-catalog", "sentinel2-aoi-acquisition", "optical-surface-indices", "pretrained-model-registry"],
      limitations: ["No direct satellite imaging of deep cavities", "No cavity-specific model has been trained", "No depth estimate is scientifically validated"]
    });
  }

  if (req.method === "GET" && route === "satellite/models") {
    return send(res, 200, { ok: true, models: modelRegistry });
  }

  if (req.method === "GET" && route === "satellite/status") {
    if (!process.env.DATABASE_URL) return send(res, 200, { ok: true, database: "not_configured", schema: "satellite_research" });
    try {
      const sql = neon(process.env.DATABASE_URL);
      const rows = await sql.query("SELECT to_regnamespace('satellite_research') IS NOT NULL AS schema_ready");
      return send(res, 200, { ok: true, database: rows?.[0]?.schema_ready ? "connected" : "schema_pending", schema: "satellite_research" });
    } catch {
      return send(res, 503, { ok: false, error: "Database status unavailable." });
    }
  }

  return send(res, 404, { ok: false, error: "Route not found." });
}
