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
import { domainTrust } from "./websearch.js";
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

  // Keep an immutable, complete JSON snapshot for every approved publication.
  // The transaction-scoped advisory lock prevents two concurrent runs from
  // assigning the same version number to one subject.
  st.push([
    `SELECT pg_advisory_xact_lock(hashtext($1))`,
    [c.id]
  ]);
  st.push([
    `INSERT INTO curriculum_versions (subject_id, version, status, curriculum, provenance, run_id)
     SELECT $1, COALESCE(MAX(version), 0) + 1, $2, $3::jsonb, $4::jsonb, $5
     FROM curriculum_versions WHERE subject_id = $1`,
    [c.id, status, JSON.stringify(c), JSON.stringify(prov || {}), run?.id || null]
  ]);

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
    },
    async all(text, params = []) {
      return await sql.query(text, params);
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
  const status = result.published ? "published" : result.paused ? "paused_quota" : result.ok === false && result.gate ? "blocked" : result.ok ? "approved" : "failed";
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

/** Rebuild curricula (same shape as data/curricula/*.json) from the database. */
export async function loadCurriculaFromDb({ adapter = neonAdapter() } = {}) {
  if (!adapter) return null;
  const [subjects, units, lessons, questions] = await Promise.all([
    adapter.all(`SELECT id, name, grade, curriculum, description, status, confidence, provenance FROM subjects ORDER BY id`),
    adapter.all(`SELECT id, subject_id, title, verification FROM units ORDER BY subject_id, order_index`),
    adapter.all(`SELECT id, unit_id, subject_id, title, summary, content, skills, prerequisites FROM lessons ORDER BY subject_id, order_index`),
    adapter.all(`SELECT lesson_id, kind, difficulty, prompt, options, answer, explanation, skill FROM questions ORDER BY lesson_id, difficulty, prompt`)
  ]);
  const local = (subjectId, id) => String(id).slice(subjectId.length + 1);
  const qByLesson = new Map();
  for (const q of questions) {
    if (!qByLesson.has(q.lesson_id)) qByLesson.set(q.lesson_id, []);
    qByLesson.get(q.lesson_id).push(q);
  }
  return subjects
    .map((s) => ({
      id: s.id, name: s.name, grade: s.grade, curriculum: s.curriculum, description: s.description || "",
      status: s.status, provenance: s.provenance && Object.keys(s.provenance).length ? s.provenance : undefined,
      units: units.filter((u) => u.subject_id === s.id).map((u) => ({
        id: local(s.id, u.id), title: u.title,
        verification: u.verification && Object.keys(u.verification).length ? u.verification : undefined,
        lessons: lessons.filter((l) => l.unit_id === u.id).map((l) => {
          const lid = local(s.id, l.id);
          return {
            id: lid, title: l.title, summary: l.summary || "", content: l.content || "",
            skills: l.skills || [], prerequisites: l.prerequisites || [],
            questions: (qByLesson.get(l.id) || []).map((q, i) => ({
              id: `${lid}-q${i + 1}`, kind: q.kind, difficulty: Number(q.difficulty), prompt: q.prompt,
              options: q.options || [], answer: q.answer, explanation: q.explanation || "", skill: q.skill
            }))
          };
        })
      }))
    }))
    .filter((c) =>
      c.status === "verified" &&
      Boolean(c.provenance?.pipeline) &&
      !/منهج\s+عينة|sample\s+curriculum/i.test(String(c.description || "")) &&
      c.units.some((u) => u.lessons.length)
    );
}


/** Persist the independent reviewer verdicts against their pipeline run. */
export async function recordCurriculumReviews(runId, subjectId, peerReviews, iteration = 1, { adapter = neonAdapter() } = {}) {
  if (!adapter || !runId || !peerReviews?.reviewers?.length) return 0;
  const statements = peerReviews.reviewers.map((review) => [
    `INSERT INTO curriculum_reviews (run_id, subject_id, reviewer, iteration, status, approved, summary, issues)
     VALUES ($1,$2,$3,$4,$5,$6,$7,$8::jsonb)
     ON CONFLICT (run_id, reviewer, iteration) DO UPDATE SET status=EXCLUDED.status,
       approved=EXCLUDED.approved, summary=EXCLUDED.summary, issues=EXCLUDED.issues`,
    [runId, subjectId || null, review.reviewerId, iteration, review.status, Boolean(review.approved),
     review.summary || "", JSON.stringify(review.issues || [])]
  ]);
  await adapter.exec(statements);
  return statements.length;
}

/** Read-only version history; curriculum snapshots remain immutable. */
export async function listCurriculumVersions(subjectId, limit = 20, { adapter = neonAdapter() } = {}) {
  if (!adapter) return null;
  const safeLimit = Math.min(100, Math.max(1, Number(limit) || 20));
  return adapter.all(
    `SELECT id, subject_id, version, status, curriculum, provenance, run_id, created_at
     FROM curriculum_versions WHERE subject_id=$1 ORDER BY version DESC LIMIT $2`,
    [subjectId, safeLimit]
  );
}

export async function listCurriculumReviews(runId, { adapter = neonAdapter() } = {}) {
  if (!adapter) return null;
  return adapter.all(
    `SELECT reviewer, iteration, status, approved, summary, issues, created_at
     FROM curriculum_reviews WHERE run_id=$1 ORDER BY iteration, reviewer`,
    [runId]
  );
}


/** Finalize a run after the curriculum transaction commits or fails. */
export async function updatePipelineRunStatus(runId, status, reason = null, { adapter = neonAdapter() } = {}) {
  if (!adapter || !runId) return false;
  await adapter.exec([[
    `UPDATE pipeline_runs SET status=$2, reason=$3, finished_at=NOW() WHERE id=$1`,
    [runId, status, reason]
  ]]);
  return true;
}

/* ------------------------- raw source pages (collection stage) ------------------------- */

export async function storeSourcePages(subjectId, pages, { adapter = neonAdapter() } = {}) {
  if (!adapter || !pages?.length) return 0;
  const statements = pages.map((p) => [
    `INSERT INTO source_pages (subject_id, url, title, trust, relevance, text, fetched_at)
     VALUES ($1,$2,$3,$4,$5,$6,NOW())
     ON CONFLICT (subject_id, url) DO UPDATE SET title=EXCLUDED.title, trust=EXCLUDED.trust,
       relevance=EXCLUDED.relevance, text=EXCLUDED.text, fetched_at=NOW()`,
    [subjectId, p.url, p.title || null, p.trust ?? 0.25, p.relevance ?? null, p.text]
  ]);
  await adapter.exec(statements);
  return pages.length;
}

/** Pages collected within the last `maxAgeDays` days, best sources first. */
export async function loadStoredSources(subjectId, { adapter = neonAdapter(), maxAgeDays = 45 } = {}) {
  if (!adapter || !subjectId) return [];
  const rows = await adapter.all(
    `SELECT url, title, trust, relevance, text, fetched_at FROM source_pages
     WHERE subject_id=$1 AND fetched_at > NOW() - ($2::int * INTERVAL '1 day')
     ORDER BY trust DESC, relevance DESC NULLS LAST`,
    [subjectId, maxAgeDays]
  );
  return rows.map((r) => ({ url: r.url, title: r.title, trust: Math.max(Number(r.trust), domainTrust(r.url)), relevance: r.relevance == null ? null : Number(r.relevance), text: r.text, fetchedAt: r.fetched_at }));
}

/* ------------------------- unpublished drafts (admin review only) ------------------------- */

/** Pure: SQL for saving a draft. Drafts never touch the live curriculum tables. */
export function buildDraftStatement(curriculum, { blockers = null, stats = {}, runId = null } = {}) {
  return [
    `INSERT INTO curriculum_drafts (subject_id, curriculum, blockers, stats, run_id, updated_at)
     VALUES ($1,$2::jsonb,$3,$4::jsonb,$5,NOW())
     ON CONFLICT (subject_id) DO UPDATE SET curriculum=EXCLUDED.curriculum, blockers=EXCLUDED.blockers,
       stats=EXCLUDED.stats, run_id=EXCLUDED.run_id, updated_at=NOW()`,
    [curriculum.id, JSON.stringify(curriculum), blockers ? String(blockers).slice(0, 1500) : null, JSON.stringify(stats), runId]
  ];
}

export async function storeDraft(curriculum, opts = {}, { adapter = neonAdapter() } = {}) {
  if (!adapter) return null;
  await adapter.exec([buildDraftStatement(curriculum, opts)]);
  return { subjectId: curriculum.id };
}

export async function listDrafts({ adapter = neonAdapter() } = {}) {
  if (!adapter) return [];
  return adapter.all(`SELECT subject_id, blockers, stats, updated_at,
    jsonb_array_length(curriculum->'units') AS units FROM curriculum_drafts ORDER BY updated_at DESC`);
}

export async function getDraft(subjectId, { adapter = neonAdapter() } = {}) {
  if (!adapter) return null;
  return adapter.one(`SELECT subject_id, curriculum, blockers, stats, updated_at FROM curriculum_drafts WHERE subject_id=$1`, [subjectId]);
}


/** Enabled source catalogue rows used as first-party seeds by the curriculum hunter. */
export async function listCurriculumSourceCatalog(track = "general", { adapter = neonAdapter() } = {}) {
  if (!adapter) return [];
  return adapter.all(
    `SELECT id, name, url, trust, source_kind, notes
     FROM curriculum_source_catalog
     WHERE enabled = TRUE AND (track = 'both' OR track = $1 OR (track = 'general' AND $1 IN ('national','egyptian','egypt')))
     ORDER BY trust DESC, name`,
    [track]
  );
}

export async function deleteDraft(subjectId, { adapter = neonAdapter() } = {}) {
  if (!adapter) return null;
  await adapter.exec([[`DELETE FROM curriculum_drafts WHERE subject_id=$1`, [subjectId]]]);
  return { subjectId };
}
