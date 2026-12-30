import { neon } from "@neondatabase/serverless";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const databaseUrl = process.env.DATABASE_URL;
if (!databaseUrl) throw new Error("DATABASE_URL is required.");
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const catalog = JSON.parse(fs.readFileSync(path.join(root, "data/claimfinder/sources.json"), "utf8"));
const sql = neon(databaseUrl);

await sql.query("CREATE SCHEMA IF NOT EXISTS claimfinder");
await sql.query(`
  CREATE TABLE IF NOT EXISTS claimfinder.official_sources (
    source_id TEXT PRIMARY KEY,
    country_code CHAR(2) NOT NULL CHECK (country_code IN ('US','AU','CA','GB')),
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    role TEXT NOT NULL,
    access_mode TEXT NOT NULL,
    automation_status TEXT NOT NULL DEFAULT 'not_approved',
    coverage JSONB NOT NULL DEFAULT '[]'::jsonb,
    limitations TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
  )
`);
await sql.query(`
  CREATE INDEX IF NOT EXISTS official_sources_country_idx
  ON claimfinder.official_sources(country_code)
`);

for (const country of catalog.countries) {
  for (const source of country.sources) {
    await sql.query(
      `INSERT INTO claimfinder.official_sources
        (source_id,country_code,name,url,role,access_mode,automation_status,coverage,limitations,updated_at)
       VALUES ($1,$2,$3,$4,$5,$6,$7,$8::jsonb,$9,NOW())
       ON CONFLICT (source_id) DO UPDATE SET
        country_code=EXCLUDED.country_code,name=EXCLUDED.name,url=EXCLUDED.url,
        role=EXCLUDED.role,access_mode=EXCLUDED.access_mode,
        automation_status=EXCLUDED.automation_status,coverage=EXCLUDED.coverage,
        limitations=EXCLUDED.limitations,updated_at=NOW()`,
      [source.id,country.code,source.name,source.url,source.role,source.access,source.automation,
       JSON.stringify(source.coverage||[]),source.notes||""]
    );
  }
}
const result=await sql.query("SELECT country_code, COUNT(*)::int AS sources FROM claimfinder.official_sources GROUP BY country_code ORDER BY country_code");
console.log("ClaimFinder source registry migration complete:",JSON.stringify(result));
