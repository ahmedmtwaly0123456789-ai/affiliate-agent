#!/usr/bin/env node
/**
 * Production API smoke test. Verifies the live curriculum and student learning
 * flow, then removes its temporary student/test records from Neon.
 */
import { neon } from "@neondatabase/serverless";

const base = String(process.env.SMOKE_URL || "").replace(/\/+$/, "");
const databaseUrl = String(process.env.DATABASE_URL || "").trim();
if (!base || !databaseUrl) throw new Error("SMOKE_URL and DATABASE_URL are required.");

const sql = neon(databaseUrl);
const assert = (condition, message) => {
  if (!condition) throw new Error(message);
};
const request = async (path, options = {}) => {
  const response = await fetch(`${base}/api/${path}`, {
    ...options,
    headers: { "content-type": "application/json", ...(options.headers || {}) }
  });
  const raw = await response.text();
  let data = {};
  try { data = raw ? JSON.parse(raw) : {}; } catch { data = {}; }
  if (!response.ok || data.ok === false) {
    throw new Error(`API ${path} failed (HTTP ${response.status}): ${data.error || raw.slice(0, 300) || "empty response"}`);
  }
  return data;
};

let studentId = null;
let testId = null;
const marker = `CI_SMOKE_${Date.now()}`;
try {
  // Wait briefly for the schema/seed workflow, which runs alongside deployment.
  let subjectCount = 0;
  for (let attempt = 0; attempt < 30; attempt += 1) {
    const rows = await sql.query("SELECT COUNT(*)::int AS count FROM subjects");
    const row = Array.isArray(rows) ? rows[0] : rows.rows?.[0];
    subjectCount = Number(row?.count || 0);
    if (subjectCount > 0) break;
    await new Promise((resolve) => setTimeout(resolve, 2000));
  }
  assert(subjectCount > 0, "Neon has no published subjects after initial seed.");

  const health = await request("health");
  assert(health.service === "smart-tutor-cloud", "Health endpoint returned the wrong service.");

  const catalog = await request("subjects");
  assert(Array.isArray(catalog.subjects), "GET /subjects did not return a subjects array.");

  // An empty student catalog is an expected safe state while every stored
  // curriculum is still seed/unverified. Do not turn this into a false CI
  // failure, and never bypass the publication gate just to exercise student APIs.
  if (catalog.subjects.length === 0) {
    console.log(JSON.stringify({
      ok: true,
      databaseSubjects: subjectCount,
      apiSubjects: 0,
      safeEmptyCatalog: true,
      studentLearningFlow: "deferred_until_verified_curriculum"
    }));
    return;
  }

  const selectedSubject = catalog.subjects.find((subject) => subject.id === "math-g6-national") || catalog.subjects[0];
  const subjectId = selectedSubject.id;

  const tree = await request(`subjects/${encodeURIComponent(subjectId)}`);
  assert(tree.subject?.id === subjectId, "Subject detail did not return the selected subject.");
  const firstUnit = tree.subject.units?.find((unit) => unit.lessons?.length);
  const firstLesson = firstUnit?.lessons?.[0];
  assert(firstLesson?.id && firstLesson.title, "Selected subject has no usable lessons.");

  const lesson = await request(`subjects/${encodeURIComponent(subjectId)}/lessons/${encodeURIComponent(firstLesson.id)}`);
  assert(lesson.lesson?.title === firstLesson.title, "Lesson endpoint did not return the expected lesson.");

  const created = await request("students", {
    method: "POST",
    body: JSON.stringify({ name: marker, grade: String(selectedSubject.grade || "grade6"), curriculum: String(selectedSubject.curriculum || "national") })
  });
  studentId = created.student?.id;
  assert(studentId, "Student creation did not return an ID.");

  const overview = await request(`students/${studentId}/overview`);
  assert(overview.student?.id === studentId && Array.isArray(overview.mastery), "Student overview did not load from persistent storage.");

  const quiz = await request("quiz", {
    method: "POST",
    body: JSON.stringify({ subjectId, lessonId: firstLesson.id, studentId, count: 3 })
  });
  testId = quiz.testId;
  assert(testId && Array.isArray(quiz.questions) && quiz.questions.length > 0, "Quiz generation did not return questions.");

  const firstQuestion = quiz.questions[0];
  const graded = await request("quiz/grade", {
    method: "POST",
    body: JSON.stringify({ testId, studentId, answers: { [firstQuestion.id]: "__ci_smoke_wrong_answer__" } })
  });
  assert(typeof graded.scorePct === "number" && graded.errorAnalysis && graded.nextStep, "Quiz grading/mastery flow did not complete.");

  const plan = await request(`students/${studentId}/plan/${encodeURIComponent(subjectId)}`);
  assert(Array.isArray(plan.plan), "Student study plan endpoint did not return a plan.");

  console.log(JSON.stringify({
    ok: true,
    databaseSubjects: subjectCount,
    apiSubjects: catalog.subjects.length,
    testedSubject: subjectId,
    testedLesson: firstLesson.id,
    studentCreateAndOverview: true,
    quizAndGrading: true,
    studyPlan: true
  }));
} finally {
  try {
    if (testId) await sql.query("DELETE FROM tests WHERE id = $1", [testId]);
  } finally {
    if (studentId) await sql.query("DELETE FROM students WHERE id = $1 AND name = $2", [studentId, marker]);
  }
}
