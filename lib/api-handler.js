import { neon } from "@neondatabase/serverless";

function send(res, status, payload) {
  res.statusCode = status;
  res.setHeader?.("Content-Type", "application/json; charset=utf-8");
  res.setHeader?.("Cache-Control", "no-store");
  res.end ? res.end(JSON.stringify(payload)) : res.json?.(payload);
}

const modelRegistry = [
  { id: "prithvi-eo", family: "Earth observation foundation model", modalities: ["multispectral"], status: "candidate", note: "Requires license, checkpoint and task suitability review." },
  { id: "croma", family: "Remote sensing foundation model", modalities: ["optical", "sar"], status: "candidate", note: "Evaluate optical/SAR representations and checkpoint availability." },
  { id: "satmae", family: "Self-supervised satellite representation model", modalities: ["multispectral"], status: "candidate", note: "Candidate for feature extraction and transfer learning." }
];

export default async function handler(req, res) {
  const url = new URL(req.url || "/", "https://satellite-research.invalid");
  const route = (url.searchParams.get("__satellite_route") || url.pathname.replace(/^\\/api\\/?/, "")).replace(/^\\/+|\\/+$/g, "");

  if (req.method === "GET" && (route === "" || route === "health")) {
    return send(res, 200, {
      ok: true,
      service: "satellite-intelligence-research",
      status: "foundation-ready",
      databaseConfigured: Boolean(process.env.DATABASE_URL),
      capabilities: ["satellite-catalog", "research-registry", "probabilistic-mapping"],
      limitations: ["No direct satellite imaging of deep cavities", "No model training has been run yet"]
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
