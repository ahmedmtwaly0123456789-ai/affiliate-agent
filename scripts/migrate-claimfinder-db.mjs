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
    country_code CHAR(2) NOT NULL CHECK (country_code IN ('US','AU','CA','GB','NZ','SG','FR','ZA')),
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
await sql.query("ALTER TABLE claimfinder.official_sources DROP CONSTRAINT IF EXISTS official_sources_country_code_check");
await sql.query("ALTER TABLE claimfinder.official_sources ADD CONSTRAINT official_sources_country_code_check CHECK (country_code IN ('US','AU','CA','GB','NZ','SG','FR','ZA'))");

await sql.query(`
  CREATE INDEX IF NOT EXISTS official_sources_country_idx
  ON claimfinder.official_sources(country_code)
`);

const additiveColumns = [
  "ALTER TABLE claimfinder.official_sources ADD COLUMN IF NOT EXISTS authority TEXT NOT NULL DEFAULT ''",
  "ALTER TABLE claimfinder.official_sources ADD COLUMN IF NOT EXISTS link_status TEXT NOT NULL DEFAULT 'not_checked' CHECK (link_status IN ('not_checked','reachable','redirect','forbidden','timeout','invalid','network_error','http_error'))",
  "ALTER TABLE claimfinder.official_sources ADD COLUMN IF NOT EXISTS link_checked_at TIMESTAMPTZ",
  "ALTER TABLE claimfinder.official_sources ADD COLUMN IF NOT EXISTS content_verification_status TEXT NOT NULL DEFAULT 'not_reviewed' CHECK (content_verification_status IN ('not_reviewed','needs_review','verified','rejected'))",
  "ALTER TABLE claimfinder.official_sources ADD COLUMN IF NOT EXISTS content_verified_at TIMESTAMPTZ",
  "ALTER TABLE claimfinder.official_sources ADD COLUMN IF NOT EXISTS evidence_url TEXT",
  "ALTER TABLE claimfinder.official_sources ADD COLUMN IF NOT EXISTS verification_note TEXT NOT NULL DEFAULT ''"
];
for (const statement of additiveColumns) await sql.query(statement);

await sql.query(`
  CREATE TABLE IF NOT EXISTS claimfinder.source_audit_events (
    event_id BIGSERIAL PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES claimfinder.official_sources(source_id),
    audit_kind TEXT NOT NULL CHECK (audit_kind IN ('link','content')),
    link_status TEXT CHECK (link_status IN ('reachable','redirect','forbidden','timeout','invalid','network_error','http_error')),
    content_verification_status TEXT CHECK (content_verification_status IN ('needs_review','verified','rejected')),
    http_status INTEGER,
    evidence_url TEXT,
    note TEXT NOT NULL DEFAULT '',
    checked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (
      (audit_kind = 'link' AND link_status IS NOT NULL AND content_verification_status IS NULL)
      OR
      (audit_kind = 'content' AND content_verification_status IS NOT NULL AND link_status IS NULL)
    )
  )
`);
await sql.query("CREATE INDEX IF NOT EXISTS source_audit_events_source_time_idx ON claimfinder.source_audit_events(source_id, checked_at DESC)");
await sql.query("CREATE INDEX IF NOT EXISTS source_audit_events_kind_time_idx ON claimfinder.source_audit_events(audit_kind, checked_at DESC)");

for (const country of catalog.countries) {
  for (const source of country.sources) {
    await sql.query(
      `INSERT INTO claimfinder.official_sources
        (source_id,country_code,name,authority,url,role,access_mode,automation_status,coverage,limitations,updated_at)
       VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9::jsonb,$10,NOW())
       ON CONFLICT (source_id) DO UPDATE SET
        country_code=EXCLUDED.country_code,name=EXCLUDED.name,authority=EXCLUDED.authority,url=EXCLUDED.url,
        role=EXCLUDED.role,access_mode=EXCLUDED.access_mode,
        automation_status=EXCLUDED.automation_status,coverage=EXCLUDED.coverage,
        limitations=EXCLUDED.limitations,updated_at=NOW()`,
      [source.id,country.code,source.name,source.authority || source.name,source.url,source.role,source.access,source.automation,
       JSON.stringify(source.coverage||[]),source.notes||""]
    );
  }
}
const result = await sql.query(`
  SELECT country_code, COUNT(*)::int AS sources,
         COUNT(*) FILTER (WHERE content_verification_status = 'verified')::int AS content_verified,
         COUNT(*) FILTER (WHERE content_verification_status = 'not_reviewed')::int AS not_reviewed
  FROM claimfinder.official_sources
  GROUP BY country_code ORDER BY country_code
`);
const totals = await sql.query(`SELECT COUNT(*)::int AS total_sources, COUNT(DISTINCT country_code)::int AS countries FROM claimfinder.official_sources`);
console.log("ClaimFinder additive source audit schema and registry sync complete:", JSON.stringify({ totals, byCountry: result }));
