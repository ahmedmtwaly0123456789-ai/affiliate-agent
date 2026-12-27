/**
 * Curriculum store: writes refined (verified) curricula into Neon PostgreSQL.
 *
 * IDs inside curriculum JSON are per-subject ("u1", "l1"), so rows are stored
 * under namespaced keys: units.id = "<subjectId>:<unitId>", lessons.id =
 * "<subjectId>:<lessonId>". Re-publishing a subject replaces its rows atomically.
 *
 * `buildStatements()` is pure (testable without a database); `executeStatements`
 * takes an adapter so the same SQL runs on Neon (HTTP transaction) or any pg.
 */
import { neon } from "@neondatabase/serverless";
import { getDatabaseUrl } from "./database.js";

export const nsId = (subjectId, localId) => `${subjectId}:${localId}`;

/** status: "verified" (came through the pipeline gate) | "seed" (hand/AI-written, no sources) */
export function buildStatements(curriculum, { run = null } = {}) {
  const c = curriculum;
  const prov = c.provenance || null;
  const status = prov?.pipeline ? "verified" : "seed";
  const confidence = prov?.verification?.overallConfidence ?? null;
  const st = [];

  st.push([
    `INSERT INTO subjects (id, name, grade, curriculum, description, status, confidence, provenance, updated_at)
     VALUES ($1,$2,$3,$4,$5,$6,$7,$8::jsonb,NOW())
     ON CONFLICT (id) DO UPDATE SET name=EXCLUDED.name, grade=EXCLUDED.grade, curriculum=EXCLUDED.curriculum,
       description=EXCLUDED.description, status=EXCLUDED.status, confidence=EXCLUDED.confidence,
       provenance=EXCLUDED.provenance, updated_at=NOW()`,
    [c.id, c.name, c.grade, c.curriculum, c.description || null, status, confidence, JSON.stringify(prov || {})]
  ]);

  const unitIds = [];
  const lessonIds = [];
  let questionTotal = 0;

  (c.units || []).forEach((u, ui) => {
    const uid = nsId(c.id, u.id);
    unitIds.push(uid);
    st.push([
      `INSERT INTO units (id, subject_id, title, order_index, verification)
       VALUES ($1,$2,$3,$4,$5::jsonb)
       ON CONFLICT (id) DO UPDATE SET title=EXCLUDED.title, order_index=EXCLUDED.order_index, verification=EXCLUDED.verification`,
      [uid, c.id, u.title, ui, JSON.stringify(u.verification || {})]
    ]);
    (u.lessons || []).forEach((l, li) => {
      const lid = nsId(c.id, l.id);
      lessonIds.push(lid);
      st.push([
        `INSERT INTO lessons (id, unit_id, subject_id, title, summary, content, skills, prerequisites, order_index, source_ids)
         VALUES ($1,$2,$3,$4,$5,$6,$7::text[],$8::text[],$9,$10::int[])
         ON CONFLICT (id) DO UPDATE SET unit_id=EXCLUDED.unit_id, title=EXCLUDED.title, summary=EXCLUDED.summary,
           content=EXCLUDED.content, skills=EXCLUDED.skills, prerequisites=EXCLUDED.prerequisites,
           order_index=EXCLUDED.order_index, source_ids=EXCLUDED.source_ids`,
        [lid, uid, c.id, l.title, l.summary || "", l.content || "", l.skills || [], l.prerequisites || [], li,
         (l.sources || []).map(Number).filter(Number.isInteger)]
      ]);
    });
  });

  // stale rows (lessons/units removed in the new version) — questions cascade
  st.push([`DELETE FROM questions WHERE subject_id=$1`, [c.id]]);
  st.push([`DELETE FROM lessons WHERE subject_id=$1 AND id <> ALL($2::text[])`, [c.id, lessonIds]]);
  st.push([`DELETE FROM units WHERE subject_id=$1 AND id <> ALL($2::text[])`, [c.id, unitIds]]);

  for (const u of c.units || []) {
    for (const l of u.lessons || []) {
      for (const q of l.questions || []) {
        questionTotal += 1;
        st.push([
          `INSERT INTO questions (lesson_id, subject_id, kind, difficulty, prompt, options, answer, explanation, skill)
           VALUES ($1,$2,$3,$4,$5,$6::jsonb,$7,$8,$9)`,
          [nsId(c.id, l.id), c.id, q.kind || "short", Number(q.difficulty) || 1, q.prompt,
           JSON.stringify(q.options || []), String(q.answer), q.explanation || "", q.skill || null]
        ]);
      }
    }
  }

  st.push([
    `INSERT INTO published_curricula (subject_id, name, grade, curriculum, units, lessons, questions, provenance, run_id, published_at)
     VALUES ($1,$2,$3,$4,$5,$6,$7,$8::jsonb,$9,NOW())
     ON CONFLICT (subject_id) DO UPDATE SET name=EXCLUDED.name, grade=EXCLUDED.grade, curriculum=EXCLUDED.curriculum,
       units=EXCLUDED.units, lessons=EXCLUDED.lessons, questions=EXCLUDED.questions,
       provenance=EXCLUDED.provenance, run_id=EXCLUDED.run_id, published_at=NOW()`,
    [c.id, c.name, c.grade, c.curriculum, unitIds.length, lessonIds.length, questionTotal,
     JSON.stringify({ status, ...(prov || {}) }), run?.id || null]
  ]);

  return { statements: st, counts: { units: unitIds.length, lessons: lessonIds.length, questions: questionTotal }, status };
}

export function neonAdapter() {
  const url = getDatabaseUrl();
  if (!url) return null;
  const sql = neon(url);
  return {
    async exec(statements) {
      await sql.transaction(statements.map(([text, params]) => sql.query(text, params)));
    },
    async one(text, params = []) {
      const r = await sql.query(text, params);
      return r[0] ?? null;
    }
  };
}

/** Write one curriculum. Returns null when no database is configured. */
export async function storeCurriculum(curriculum, { adapter = neonAdapter(), run = null } = {}) {
  if (!adapter) return null;
  const { statements, counts, status } = buildStatements(curriculum, { run });
  await adapter.exec(statements);
  return { subjectId: curriculum.id, status, ...counts };
}

/** Audit row for every pipeline run (published, blocked or failed). Returns the run id. */
export async function recordPipelineRun(result, { adapter = neonAdapter(), subjectId = null } = {}) {
  if (!adapter) return null;
  const status = result.published ? "published" : result.ok === false && result.gate ? "blocked" : result.ok ? "approved" : "failed";
  const row = await adapter.one(
    `INSERT INTO pipeline_runs (subject, grade, track, subject_id, status, reason, steps, sources, verification, stats, duration_ms, finished_at)
     VALUES ($1,$2,$3,$4,$5,$6,$7::jsonb,$8::jsonb,$9::jsonb,$10::jsonb,$11,NOW()) RETURNING id`,
    [result.subject || "", result.grade || "", result.track || "general", subjectId, status,
     result.reason || result.gate?.blockers?.join("؛ ") || null,
     JSON.stringify(result.steps || []), JSON.stringify(result.sources || []),
     JSON.stringify({ ...(result.verification?.summary || {}), dropped: result.droppedLessons || [] }),
     JSON.stringify(result.gate?.stats || {}), result.durationMs || null]
  );
  return row?.id || null;
}
