/**
 * Resumable progress per subject, stored in Neon (`pipeline_progress`).
 * The expensive early stages (agreed outline, each built unit) are checkpointed so a
 * run that stops on exhausted AI quota continues from where it stopped next time.
 */
import { neonAdapter } from "./curriculum-store.js";

const MAX_AGE_DAYS = 21;

export async function loadProgress(subjectId, { adapter = neonAdapter() } = {}) {
  if (!adapter || !subjectId) return null;
  const row = await adapter.one(
    `SELECT state, status, attempts, last_reason, updated_at FROM pipeline_progress
     WHERE subject_id=$1 AND updated_at > NOW() - ($2::int * INTERVAL '1 day')`,
    [subjectId, MAX_AGE_DAYS]
  );
  return row ? { state: row.state || {}, status: row.status, attempts: row.attempts, reason: row.last_reason } : null;
}

export async function saveProgress(subjectId, { state, status = "in_progress", reason = null, bumpAttempt = false }, { adapter = neonAdapter() } = {}) {
  if (!adapter || !subjectId) return false;
  await adapter.exec([[
    `INSERT INTO pipeline_progress (subject_id, state, status, attempts, last_reason, updated_at)
     VALUES ($1,$2::jsonb,$3,$4,$5,NOW())
     ON CONFLICT (subject_id) DO UPDATE SET state=EXCLUDED.state, status=EXCLUDED.status,
       attempts=pipeline_progress.attempts + $4, last_reason=EXCLUDED.last_reason, updated_at=NOW()`,
    [subjectId, JSON.stringify(state || {}), status, bumpAttempt ? 1 : 0, reason]
  ]]);
  return true;
}

/** subject ids currently in a non-final state, oldest-resumable first. */
export async function listProgress({ adapter = neonAdapter() } = {}) {
  if (!adapter) return [];
  return await adapter.all(`SELECT subject_id, status, attempts, last_reason, updated_at, state FROM pipeline_progress ORDER BY updated_at`);
}

export async function listPublishedIds({ adapter = neonAdapter() } = {}) {
  if (!adapter) return new Set();
  const rows = await adapter.all(`SELECT subject_id FROM published_curricula`);
  return new Set(rows.map((r) => r.subject_id));
}
