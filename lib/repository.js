/**
 * Unified repository for Smart Tutor Cloud.
 * Storage priority:
 *   1. Neon PostgreSQL (DATABASE_URL)  — persistent, recommended
 *   2. Upstash Redis / Vercel KV       — persistent key-value fallback
 *   3. In-memory maps                  — ephemeral, so demos work with zero setup
 *
 * Every API route reads/writes through this module so the app behaves the
 * same locally, on Vercel with KV, and with a full Neon database.
 */
import { databaseQuery, getDatabaseUrl, queryRows } from "./database.js";
import { kvGetJson, kvSetJson, kvListJson, getStorageMode } from "./storage.js";

const MEM = {
  students: new Map(),
  mastery: new Map(), // `${studentId}|${lessonId}` -> row
  attempts: new Map(),
  tests: new Map(),
  chat: [],
  plans: new Map(),
  factory: [],
  agentRuns: [],
  guardians: new Map()
};

export function repoMode() {
  if (getDatabaseUrl()) return "neon";
  if (getStorageMode() !== "none") return "kv";
  const production = process.env.NODE_ENV === "production" || process.env.VERCEL === "1";
  if (production) {
    throw new Error("Persistent storage is not configured. Set DATABASE_URL or complete KV credentials; refusing ephemeral production storage.");
  }
  return "memory";
}

const num = (v) => (v == null ? null : Number(v));
const row = (r) => (r && typeof r === "object" ? r : null);

/* ----------------------------- helpers ----------------------------- */

/** Lesson ids ("l1") repeat across subjects, so progress is keyed "<subjectId>:<lessonId>". */
export function lessonKey(subjectId, lessonId) {
  if (!lessonId) return null;
  return subjectId && !String(lessonId).includes(":") ? `${subjectId}:${lessonId}` : String(lessonId);
}

export function splitLessonKey(key) {
  const k = String(key || "");
  const i = k.indexOf(":");
  return i < 0 ? { subject_id: null, lesson_id: k } : { subject_id: k.slice(0, i), lesson_id: k.slice(i + 1) };
}

function memMasteryKey(studentId, lessonId) {
  return `${studentId}|${lessonId}`;
}

function nowIso() {
  return new Date().toISOString();
}

/* ----------------------------- students ----------------------------- */

export async function listStudents() {
  if (getDatabaseUrl()) {
    const res = await databaseQuery(
      `SELECT s.id, s.name, s.grade, s.curriculum, s.guardian_id, s.created_at
       FROM students s ORDER BY s.created_at DESC`
    );
    return queryRows(res).map((r) => ({ ...r, guardian_id: r.guardian_id }));
  }
  if (repoMode() === "kv") {
    return (await kvListJson("student:")) || [];
  }
  return [...MEM.students.values()];
}

export async function getStudent(id) {
  if (getDatabaseUrl()) {
    const res = await databaseQuery(
      `SELECT id, name, grade, curriculum, guardian_id, created_at FROM students WHERE id = $1`,
      [id]
    );
    return row(queryRows(res)[0]);
  }
  if (repoMode() === "kv") {
    return (await kvGetJson(`student:${id}`)) || null;
  }
  return MEM.students.get(id) || null;
}

export async function createStudent({ name, grade, curriculum, guardianId }) {
  const created = { name, grade, curriculum, guardianId };
  if (getDatabaseUrl()) {
    const res = await databaseQuery(
      `INSERT INTO students (name, grade, curriculum, guardian_id)
       VALUES ($1, $2, $3, $4)
       RETURNING id, name, grade, curriculum, guardian_id, created_at`,
      [name, grade, curriculum || "national", guardianId || null]
    );
    return queryRows(res)[0];
  }
  if (repoMode() === "kv") {
    const id = crypto.randomUUID();
    const student = { id, ...created, created_at: nowIso() };
    await kvSetJson(`student:${id}`, student);
    return student;
  }
  const id = crypto.randomUUID();
  const student = { id, ...created, created_at: nowIso() };
  MEM.students.set(id, student);
  return student;
}

/* ----------------------------- mastery ----------------------------- */

export async function getMastery(studentId, lessonId, subjectId = null) {
  lessonId = lessonKey(subjectId, lessonId);
  if (getDatabaseUrl()) {
    const res = await databaseQuery(
      `SELECT student_id, lesson_id, level, score_pct, attempts, mastered_at, updated_at
       FROM mastery WHERE student_id = $1 AND lesson_id = $2`,
      [studentId, lessonId]
    );
    return row(queryRows(res)[0]);
  }
  if (repoMode() === "kv") {
    return (await kvGetJson(`mastery:${studentId}:${lessonId}`)) || null;
  }
  return MEM.mastery.get(memMasteryKey(studentId, lessonId)) || null;
}

export async function listMastery(studentId) {
  if (getDatabaseUrl()) {
    const res = await databaseQuery(
      `SELECT student_id, lesson_id, level, score_pct, attempts, mastered_at, updated_at
       FROM mastery WHERE student_id = $1`,
      [studentId]
    );
    return queryRows(res);
  }
  if (repoMode() === "kv") {
    return (await kvListJson(`mastery:${studentId}:`)) || [];
  }
  return [...MEM.mastery.values()].filter((m) => m.student_id === studentId);
}

export async function upsertMastery(m) {
  if (getDatabaseUrl()) {
    const res = await databaseQuery(
      `INSERT INTO mastery (student_id, lesson_id, level, score_pct, attempts, mastered_at, updated_at)
       VALUES ($1, $2, $3, $4, $5, $6, NOW())
       ON CONFLICT (student_id, lesson_id) DO UPDATE SET
         level = EXCLUDED.level, score_pct = EXCLUDED.score_pct, attempts = EXCLUDED.attempts,
         mastered_at = EXCLUDED.mastered_at, updated_at = NOW()
       RETURNING student_id, lesson_id, level, score_pct, attempts, mastered_at, updated_at`,
      [m.student_id, m.lesson_id, m.level, m.score_pct, m.attempts, m.mastered_at || null]
    );
    return queryRows(res)[0];
  }
  if (repoMode() === "kv") {
    await kvSetJson(`mastery:${m.student_id}:${m.lesson_id}`, { ...m, updated_at: nowIso() });
    return m;
  }
  MEM.mastery.set(memMasteryKey(m.student_id, m.lesson_id), { ...m, updated_at: nowIso() });
  return m;
}

/* ----------------------------- tests & attempts ----------------------------- */

export async function saveTest(test) {
  if (getDatabaseUrl()) {
    const res = await databaseNeonSaveTest(test);
    return res;
  }
  if (repoMode() === "kv") {
    await kvSetJson(`test:${test.id}`, test);
    return test;
  }
  MEM.tests.set(test.id, test);
  return test;
}

async function databaseNeonSaveTest(test) {
  const res = await databaseQuery(
    `INSERT INTO tests (id, created_by, subject_id, title, lesson_ids, difficulty, question_count, questions, answer_key, is_assignment, assigned_to, created_at)
     VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11, NOW())
     ON CONFLICT (id) DO UPDATE SET
       questions = EXCLUDED.questions, answer_key = EXCLUDED.answer_key,
       is_assignment = EXCLUDED.is_assignment, assigned_to = EXCLUDED.assigned_to
     RETURNING id, title, subject_id, difficulty, question_count, is_assignment, assigned_to, lesson_ids, created_at`,
    [
      test.id,
      test.createdBy || null,
      test.subjectId,
      test.title,
      test.lessonIds || [],
      test.difficulty,
      test.questionCount,
      JSON.stringify(test.questions || []),
      JSON.stringify(test.answerKey || []),
      Boolean(test.isAssignment),
      test.assignedTo || []
    ]
  );
  return queryRows(res)[0];
}

export async function getTest(id) {
  if (getDatabaseUrl()) {
    const res = await databaseQuery(
      `SELECT id, title, subject_id, difficulty, question_count, questions, answer_key,
              is_assignment, assigned_to, lesson_ids, created_at
       FROM tests WHERE id = $1`,
      [id]
    );
    return row(queryRows(res)[0]);
  }
  if (repoMode() === "kv") {
    return (await kvGetJson(`test:${id}`)) || null;
  }
  return MEM.tests.get(id) || null;
}

export async function listTests(limit = 50) {
  if (getDatabaseUrl()) {
    const res = await databaseQuery(
      `SELECT id, title, subject_id, difficulty, question_count, is_assignment, assigned_to, lesson_ids, created_at
       FROM tests ORDER BY created_at DESC LIMIT $1`,
      [limit]
    );
    return queryRows(res);
  }
  if (repoMode() === "kv") {
    return ((await kvListJson("test:")) || []).slice(0, limit);
  }
  return [...MEM.tests.values()].sort((a, b) => (a.created_at < b.created_at ? 1 : -1)).slice(0, limit);
}

export async function saveAttempt(attempt) {
  if (getDatabaseUrl()) {
    const res = await databaseQuery(
      `INSERT INTO attempts (test_id, student_id, lesson_id, answers, score_pct, per_question, weak_skills, duration_seconds, finished_at)
       VALUES ($1,$2,$3,$4,$5,$6,$7,$8, NOW())
       RETURNING id, test_id, student_id, lesson_id, answers, score_pct, per_question, weak_skills, duration_seconds, finished_at`,
      [
        attempt.test_id,
        attempt.student_id,
        attempt.lesson_id || null,
        JSON.stringify(attempt.answers || []),
        attempt.score_pct,
        JSON.stringify(attempt.per_question || []),
        attempt.weak_skills || [],
        attempt.duration_seconds ?? null
      ]
    );
    return queryRows(res)[0];
  }
  if (repoMode() === "kv") {
    await kvSetJson(`attempt:${attempt.id}`, attempt);
    await kvSetJson(`attempt:${attempt.student_id}:${attempt.id}`, { student_id: attempt.student_id, id: attempt.id });
    return attempt;
  }
  MEM.attempts.set(attempt.id, attempt);
  return attempt;
}

export async function listAttempts(studentId, limit = 100) {
  if (getDatabaseUrl()) {
    const res = await databaseQuery(
      `SELECT id, test_id, student_id, lesson_id, answers, score_pct, per_question, weak_skills, duration_seconds, finished_at
       FROM attempts WHERE student_id = $1 ORDER BY finished_at DESC LIMIT $2`,
      [studentId, limit]
    );
    return queryRows(res);
  }
  if (repoMode() === "kv") {
    const index = (await kvListJson(`attempt:${studentId}:`)) || [];
    const out = [];
    for (const meta of index.slice(0, limit)) {
      const a = await kvGetJson(`attempt:${meta.id}`);
      if (a) out.push(a);
    }
    return out;
  }
  return [...MEM.attempts.values()]
    .filter((a) => a.student_id === studentId)
    .sort((a, b) => ((a.finished_at || "") < (b.finished_at || "") ? 1 : -1))
    .slice(0, limit);
}

/* ----------------------------- chat ----------------------------- */

export async function saveChatMessage(msg) {
  if (getDatabaseUrl()) {
    const res = await databaseQuery(
      `INSERT INTO chat_messages (student_id, lesson_id, role, content, error_type)
       VALUES ($1,$2,$3,$4,$5)
       RETURNING id, student_id, lesson_id, role, content, error_type, created_at`,
      [msg.student_id, msg.lesson_id || null, msg.role, msg.content, msg.error_type || null]
    );
    return queryRows(res)[0];
  }
  if (repoMode() === "kv") {
    const id = crypto.randomUUID();
    const saved = { id, ...msg, created_at: nowIso() };
    await kvSetJson(`chat:${msg.student_id}:${id}`, saved);
    return saved;
  }
  const id = crypto.randomUUID();
  const saved = { id, ...msg, created_at: nowIso() };
  MEM.chat.push(saved);
  return saved;
}

export async function listChat(studentId, limit = 50) {
  if (getDatabaseUrl()) {
    const res = await databaseQuery(
      `SELECT id, student_id, lesson_id, role, content, error_type, created_at
       FROM chat_messages WHERE student_id = $1 ORDER BY created_at DESC LIMIT $2`,
      [studentId, limit]
    );
    return queryRows(res).reverse();
  }
  if (repoMode() === "kv") {
    const rows = (await kvListJson(`chat:${studentId}:`)) || [];
    return rows
      .sort((a, b) => ((a.created_at || "") < (b.created_at || "") ? -1 : 1))
      .slice(-limit);
  }
  return MEM.chat.filter((c) => c.student_id === studentId).slice(-limit);
}

/* ----------------------------- study plans ----------------------------- */

export async function savePlan(studentId, plan) {
  if (getDatabaseUrl()) {
    const res = await databaseQuery(
      `INSERT INTO study_plans (student_id, plan) VALUES ($1, $2)
       RETURNING id, student_id, plan, created_at`,
      [studentId, JSON.stringify(plan)]
    );
    return queryRows(res)[0];
  }
  if (repoMode() === "kv") {
    const id = crypto.randomUUID();
    const saved = { id, student_id: studentId, plan, created_at: nowIso() };
    await kvSetJson(`plan:${studentId}:${id}`, saved);
    return saved;
  }
  const id = crypto.randomUUID();
  const saved = { id, student_id: studentId, plan, created_at: nowIso() };
  MEM.plans.set(id, saved);
  return saved;
}

export async function listPlans(studentId, limit = 10) {
  if (getDatabaseUrl()) {
    const res = await databaseQuery(
      `SELECT id, student_id, plan, created_at FROM study_plans
       WHERE student_id = $1 ORDER BY created_at DESC LIMIT $2`,
      [studentId, limit]
    );
    return queryRows(res);
  }
  if (repoMode() === "kv") {
    const rows = (await kvListJson(`plan:${studentId}:`)) || [];
    return rows.sort((a, b) => ((a.created_at || "") < (b.created_at || "") ? 1 : -1)).slice(0, limit);
  }
  return [...MEM.plans.values()]
    .filter((p) => p.student_id === studentId)
    .sort((a, b) => ((a.created_at || "") < (b.created_at || "") ? 1 : -1))
    .slice(0, limit);
}

/* ----------------------------- factory outputs ----------------------------- */

export async function saveFactoryOutput(output) {
  if (getDatabaseUrl()) {
    const res = await databaseQuery(
      `INSERT INTO factory_outputs (kind, subject_id, lesson_ids, spec, document, created_by)
       VALUES ($1,$2,$3,$4,$5,$6)
       RETURNING id, kind, subject_id, lesson_ids, spec, document, created_by, created_at`,
      [
        output.kind,
        output.subject_id || null,
        output.lesson_ids || [],
        JSON.stringify(output.spec || {}),
        JSON.stringify(output.document || {}),
        output.created_by || null
      ]
    );
    return queryRows(res)[0];
  }
  if (repoMode() === "kv") {
    const id = crypto.randomUUID();
    const saved = { id, ...output, created_at: nowIso() };
    await kvSetJson(`factory:${id}`, saved);
    return saved;
  }
  const id = crypto.randomUUID();
  const saved = { id, ...output, created_at: nowIso() };
  MEM.factory.push(saved);
  return saved;
}

export async function listFactoryOutputs(kind, limit = 30) {
  if (getDatabaseUrl()) {
    if (kind) {
      const res = await databaseQuery(
        `SELECT id, kind, subject_id, lesson_ids, spec, document, created_at
         FROM factory_outputs WHERE kind = $1 ORDER BY created_at DESC LIMIT $2`,
        [kind, limit]
      );
      return queryRows(res);
    }
    const res = await databaseQuery(
      `SELECT id, kind, subject_id, lesson_ids, spec, document, created_at
       FROM factory_outputs ORDER BY created_at DESC LIMIT $1`,
      [limit]
    );
    return queryRows(res);
  }
  if (repoMode() === "kv") {
    const rows = (await kvListJson("factory:")) || [];
    return rows
      .filter((r) => !kind || r.kind === kind)
      .sort((a, b) => ((a.created_at || "") < (b.created_at || "") ? 1 : -1))
      .slice(0, limit);
  }
  return MEM.factory
    .filter((r) => !kind || r.kind === kind)
    .sort((a, b) => ((a.created_at || "") < (b.created_at || "") ? 1 : -1))
    .slice(0, limit);
}

/* ----------------------------- agent runs ----------------------------- */

export async function recordAgentRun(agent, input, output, status, durationMs) {
  const entry = { agent, input, output, status, durationMs, created_at: nowIso() };
  if (getDatabaseUrl()) {
    try {
      const res = await databaseQuery(
        `INSERT INTO agent_runs (agent, student_id, input, output, status, duration_ms)
         VALUES ($1,$2,$3,$4,$5,$6)
         RETURNING id, agent, student_id, input, output, status, duration_ms, created_at`,
        [
          agent,
          input?.studentId || null,
          JSON.stringify(input || {}),
          JSON.stringify(output || {}),
          status || "ok",
          durationMs ?? null
        ]
      );
      return queryRows(res)[0];
    } catch {
      // audit trail must never break the request
      return entry;
    }
  }
  MEM.agentRuns.push(entry);
  return entry;
}

export function listAgentRunsMemory() {
  return [...MEM.agentRuns].slice(-100);
}
