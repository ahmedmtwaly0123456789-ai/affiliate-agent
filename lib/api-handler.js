import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { neon } from "@neondatabase/serverless";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

function send(res, status, payload) {
  res.statusCode = status;
  res.setHeader?.("Content-Type", "application/json; charset=utf-8");
  res.setHeader?.("Cache-Control", "no-store");
  res.end ? res.end(JSON.stringify(payload)) : res.json?.(payload);
}

function readBundledCatalog() {
  const file = path.join(ROOT, "data", "claimfinder", "sources.json");
  return JSON.parse(fs.readFileSync(file, "utf8"));
}

async function readCatalog() {
  const bundled = readBundledCatalog();
  if (!process.env.DATABASE_URL) return { catalog: bundled, source: "bundled" };

  try {
    const sql = neon(process.env.DATABASE_URL);
    const result = await sql.query(`
      SELECT source_id, country_code, name, url, role, access_mode,
             automation_status, coverage, limitations
      FROM claimfinder.official_sources
      ORDER BY country_code, source_id
    `);
    const rows = Array.isArray(result) ? result : (result?.rows || []);
    if (!rows.length) return { catalog: bundled, source: "bundled" };

    const countries = bundled.countries.map((country) => ({
      ...country,
      sources: rows.filter((row) => row.country_code === country.code).map((row) => ({
        id: row.source_id,
        name: row.name,
        url: row.url,
        role: row.role,
        access: row.access_mode,
        automation: row.automation_status,
        coverage: Array.isArray(row.coverage) ? row.coverage : [],
        notes: row.limitations || ""
      }))
    }));
    return { catalog: { ...bundled, countries }, source: "database" };
  } catch {
    // The bundled catalogue keeps the public directory available during a DB outage.
    return { catalog: bundled, source: "bundled" };
  }
}

export default async function handler(req, res) {
  const url = new URL(req.url || "/", "https://claimfinder.invalid");
  const routed = url.searchParams.get("__claimfinder_route");
  const route = (routed || url.pathname.replace(/^\/api\/?/, "")).replace(/^\/+|\/+$/g, "");

  if (req.method === "GET" && (route === "" || route === "health")) {
    return send(res, 200, {
      ok: true,
      service: "claimfinder",
      status: "research-foundation",
      countries: ["US", "AU", "CA", "GB"]
    });
  }

  if (req.method === "GET" && route === "claimfinder/sources") {
    try {
      const { catalog, source } = await readCatalog();
      res.setHeader?.("Cache-Control", "public, max-age=3600, stale-while-revalidate=86400");
      return send(res, 200, { ok: true, catalog, source });
    } catch {
      return send(res, 503, { ok: false, error: "Official source directory is temporarily unavailable." });
    }
  }

  return send(res, 404, { ok: false, error: "Route not found." });
}
