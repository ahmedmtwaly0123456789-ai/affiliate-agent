#!/usr/bin/env node
import { neon } from "@neondatabase/serverless";

const databaseUrl = String(process.env.DATABASE_URL || "").trim();
let base = String(process.env.SMOKE_URL || "");
while (base.endsWith("/")) base = base.slice(0, -1);
if (!databaseUrl) throw new Error("DATABASE_URL is required");
const sql = neon(databaseUrl);

async function rows(query) {
  const result = await sql.query(query);
  return Array.isArray(result) ? result : result.rows || [];
}

const [subjectStatus, subjectRows, sourceRows, runRows, versionRows] = await Promise.all([
  rows("SELECT status, COUNT(*)::int AS count FROM subjects GROUP BY status ORDER BY status"),
  rows("SELECT id, name, grade, curriculum, status, COALESCE(provenance->>'pipeline','') AS pipeline, confidence, (SELECT COUNT(*)::int FROM units u WHERE u.subject_id=s.id) AS units, (SELECT COUNT(*)::int FROM lessons l WHERE l.subject_id=s.id) AS lessons FROM subjects s ORDER BY id"),
  rows("SELECT subject_id, url, title, trust, relevance, LENGTH(text)::int AS chars, LEFT(text, 500) AS preview, fetched_at FROM source_pages WHERE subject_id IN ('math-g6-national','math-g7-national','math-g9-national','nahw-g6-azhar') ORDER BY subject_id, trust DESC, relevance DESC NULLS LAST"),
  rows("SELECT status, COUNT(*)::int AS count FROM pipeline_runs GROUP BY status ORDER BY status"),
  rows("SELECT subject_id, MAX(version)::int AS latest_version, MAX(status) AS latest_status FROM curriculum_versions GROUP BY subject_id ORDER BY subject_id")
]);

console.log("=== NEON CURRICULUM DIAGNOSTICS (metadata only) ===");
console.log(JSON.stringify({ subjectStatus, subjects: subjectRows, sourcePages: sourceRows, pipelineRuns: runRows, versions: versionRows }, null, 2));

if (base) {
  for (const route of ["health", "subjects", "pipeline/status"]) {
    try {
      const response = await fetch(`${base}/api/${route}`, { headers: { accept: "application/json" } });
      const raw = await response.text();
      let body = {};
      try { body = raw ? JSON.parse(raw) : {}; } catch {}
      console.log(JSON.stringify({ route, httpStatus: response.status, ok: body.ok, service: body.service, subjectCount: Array.isArray(body.subjects) ? body.subjects.length : undefined, curriculumCount: Array.isArray(body.curricula) ? body.curricula.length : undefined, curriculaSource: body.curriculaSource, databaseBacked: body.databaseBacked, error: body.error }));
    } catch (error) {
      console.log(JSON.stringify({ route, error: String(error?.message || error) }));
    }
  }
}
