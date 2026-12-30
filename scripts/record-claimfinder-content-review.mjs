import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { neon } from "@neondatabase/serverless";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const catalog = JSON.parse(fs.readFileSync(path.join(root, "data/claimfinder/sources.json"), "utf8"));
const review = JSON.parse(fs.readFileSync(path.join(root, "data/claimfinder/source-verification.json"), "utf8"));
const databaseUrl = process.env.DATABASE_URL;
if (!databaseUrl) throw new Error("DATABASE_URL is required.");

const catalogSources = catalog.countries.flatMap(country => country.sources.map(source => source.id));
const reviewIds = review.entries.map(entry => entry.sourceId);
if (catalogSources.length === 0 || review.entries.length !== catalogSources.length) {
  throw new Error("Review entry count must match the current catalog source count.");
}
if (new Set(reviewIds).size !== reviewIds.length ||
    catalogSources.some(id => !reviewIds.includes(id)) ||
    reviewIds.some(id => !catalogSources.includes(id))) {
  throw new Error("Review entries must match the catalog source IDs exactly once.");
}
for (const entry of review.entries) {
  const evidence = new URL(entry.evidenceUrl);
  if (evidence.protocol !== "https:" || entry.status !== "verified" || !entry.note.trim()) {
    throw new Error("Invalid review entry: " + entry.sourceId);
  }
}
const sql = neon(databaseUrl);
let updated = 0;
let eventsInserted = 0;
for (const entry of review.entries) {
  const source = catalog.countries.flatMap(country => country.sources).find(item => item.id === entry.sourceId);
  const authority = source.authority || source.name;
  const update = await sql.query(
    `UPDATE claimfinder.official_sources
     SET authority=$2, content_verification_status=$3, content_verified_at=$4,
         evidence_url=$5, verification_note=$6
     WHERE source_id=$1
     RETURNING source_id`,
    [entry.sourceId, authority, entry.status, review.reviewedAt, entry.evidenceUrl, entry.note]
  );
  if (update.length !== 1) throw new Error("Expected one DB source row for " + entry.sourceId);
  updated += 1;
  const existing = await sql.query(
    `SELECT event_id FROM claimfinder.source_audit_events
     WHERE source_id=$1 AND audit_kind='content'
       AND content_verification_status=$2 AND evidence_url=$3 AND note=$4
     LIMIT 1`,
    [entry.sourceId, entry.status, entry.evidenceUrl, entry.note]
  );
  if (existing.length === 0) {
    await sql.query(
      `INSERT INTO claimfinder.source_audit_events
       (source_id,audit_kind,content_verification_status,evidence_url,note,checked_at)
       VALUES ($1,'content',$2,$3,$4,$5)`,
      [entry.sourceId, entry.status, entry.evidenceUrl, entry.note, review.reviewedAt]
    );
    eventsInserted += 1;
  }
}
const summary = await sql.query(
  `SELECT country_code, COUNT(*)::int AS sources,
          COUNT(*) FILTER (WHERE content_verification_status='verified')::int AS verified,
          COUNT(*) FILTER (WHERE content_verification_status='needs_review')::int AS needs_review
   FROM claimfinder.official_sources
   GROUP BY country_code ORDER BY country_code`
);
console.log(JSON.stringify({updated,eventsInserted,reviewedAt:review.reviewedAt,summary},null,2));
