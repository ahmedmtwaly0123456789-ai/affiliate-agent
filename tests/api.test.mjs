import test from "node:test";
import assert from "node:assert/strict";
import handler from "../api/[...path].js";
import { gradeAnswers, masteryNextStep, analyzeErrors, generateQuiz, assessLevel } from "../lib/agents.js";
import { listSubjects, getSubject, getLesson, lessonQuestions } from "../lib/curriculum.js";
import { repoMode } from "../lib/repository.js";

function makeMockRes() {
  return {
    statusCode: 200,
    headers: {},
    body: null,
    setHeader(k, v) {
      this.headers[k.toLowerCase()] = v;
    },
    status(code) {
      this.statusCode = code;
      return this;
    },
    json(obj) {
      this.body = obj;
      return this;
    }
  };
}

async function callApi(method, path, body = null) {
  const req = {
    method,
    url: `http://localhost/api/${path}`,
    headers: {},
    [Symbol.asyncIterator]() {
      let done = false;
      return {
        next() {
          if (done) return Promise.resolve({ done: true });
          done = true;
          return Promise.resolve({ value: Buffer.from(body ? JSON.stringify(body) : ""), done: false });
        }
      };
    }
  };
  const res = makeMockRes();
  await handler(req, res);
  return res;
}

/* ---------------- curriculum ---------------- */

test("curriculum loads with units, lessons and a computed question bank", () => {
  const subjects = listSubjects();
  assert.ok(subjects.length >= 1, "at least one subject");
  const math = subjects.find((s) => s.id === "math-g6-national");
  assert.ok(math, "sample math subject exists");
  assert.ok(math.unitCount >= 4, "4 units");
  assert.ok(math.lessonCount >= 7, "7 lessons");

  const subject = getSubject("math-g6-national");
  const lesson = subject.units[0].lessons[0];
  assert.ok(lesson.questions.length >= 8, "lesson has a question bank");
  for (const q of lesson.questions) {
    assert.ok(q.prompt && q.answer && q.explanation, "question complete");
    if (q.kind === "mcq") assert.ok(q.options.includes(q.answer), "mcq answer inside options");
    assert.ok([1, 2, 3].includes(q.difficulty), "difficulty 1-3");
  }
});

test("getLesson and lessonQuestions work across units", () => {
  const lesson = getLesson("math-g6-national", "l5");
  assert.equal(lesson.title, "المحيط والمساحة");
  const easy = lessonQuestions("math-g6-national", "l5", { difficulty: 1 });
  assert.ok(easy.length >= 1 && easy.every((q) => q.difficulty === 1));
});

/* ---------------- grading ---------------- */

test("grader: exact, normalized, numeric and blank answers", () => {
  const questions = [
    { id: "q1", kind: "mcq", answer: "3/5", skill: "s1", explanation: "x" },
    { id: "q2", kind: "short", answer: "12", skill: "s2", explanation: "y" },
    { id: "q3", kind: "truefalse", answer: "صح", skill: "s3", explanation: "z" },
    { id: "q4", kind: "short", answer: "المساحة تساوي الطول مضروبا في العرض", skill: "s4", explanation: "w" }
  ];
  const result = gradeAnswers(questions, {
    q1: "3/5", // exact
    q2: " 12 ", // numeric with spaces
    q3: "صـح", // variant spelling
    q4: "الطول مضروبا في العرض المساحة تساوي" // words present (short containment)
  });
  assert.equal(result.correct, 4);
  assert.equal(result.scorePct, 100);

  const partial = gradeAnswers(questions, { q1: "1/2", q2: "", q3: "خطأ", q4: "لا أعرف" });
  assert.equal(partial.correct, 0);
  assert.equal(partial.scorePct, 0);
  assert.ok(partial.weakSkills.length >= 3, "weak skills collected");
});

/* ---------------- mastery loop ---------------- */

test("mastery loop: level up, level down, mastered", async () => {
  const studentId = `test-student-${Date.now()}`;
  // weak score at level 1 → re_explain, stays level 1
  let step = await masteryNextStep({
    studentId, subjectId: "math-g6-national", lessonId: "l1", scorePct: 40, weakSkills: ["جمع الكسور المتشابهة"]
  });
  assert.equal(step.decision, "re_explain");
  assert.equal(step.nextLevel, 1);
  assert.ok(step.needsReExplanation);

  // good score at level 1 → level up to 2
  step = await masteryNextStep({ studentId, subjectId: "math-g6-national", lessonId: "l1", scorePct: 90 });
  assert.equal(step.decision, "level_up");
  assert.equal(step.nextLevel, 2);

  // good score at level 3 → mastered
  step = await masteryNextStep({ studentId, subjectId: "math-g6-national", lessonId: "l1", scorePct: 95 });
  assert.equal(step.nextLevel, 3);
  step = await masteryNextStep({ studentId, subjectId: "math-g6-national", lessonId: "l1", scorePct: 90 });
  assert.equal(step.decision, "mastered");
  assert.ok(step.mastered);
});

/* ---------------- error analyzer ---------------- */

test("error analyzer classifies wrong answers", async () => {
  const perQuestion = [
    { qid: "a", correct: false, given: "5/6", expected: "4/6", skill: "s1", explanation: "e" },
    { qid: "b", correct: false, given: null, expected: "12", skill: "s2", explanation: "e" }
  ];
  const analysis = await analyzeErrors({ subjectId: "math-g6-national", lessonId: "l1", perQuestion, questions: [] });
  assert.ok(analysis.hasErrors);
  assert.equal(analysis.errors.length, 2);
  const blank = analysis.errors.find((e) => e.qid === "b");
  assert.equal(blank.errorType, "translation", "blank answer → question-comprehension error");
  assert.ok(analysis.weakSkills.includes("s2"));
});

/* ---------------- quiz generator ---------------- */

test("quiz generator serves the bank at requested difficulty and count", async () => {
  const quiz = await generateQuiz({ subjectId: "math-g6-national", lessonId: "l1", difficulty: 1, count: 4 });
  assert.equal(quiz.questions.length, 4);
  assert.ok(quiz.questions.every((q) => q.difficulty === 1 || quiz.source !== "bank"));
  assert.ok(quiz.answerKey.length === quiz.questions.length, "server-side answer key returned");
  // answers must not leak into client questions
  for (const q of quiz.questions) assert.equal(q.answer, undefined);
});

test("quiz generator falls back to other difficulties when bank is thin", async () => {
  const quiz = await generateQuiz({ subjectId: "math-g6-national", lessonId: "l1", difficulty: 1, count: 20 });
  assert.ok(quiz.questions.length >= 8, "bank has at least 8 questions for the lesson");
});

/* ---------------- level assessor ---------------- */

test("level assessor starts beginners at level 1", async () => {
  const assessed = await assessLevel({ studentId: `fresh-${Date.now()}`, subjectId: "math-g6-national" });
  assert.equal(assessed.level, 1);
  assert.ok(assessed.reason);
});

/* ---------------- API routing ---------------- */

test("API: rewritten multi-segment route reaches the shared handler", async () => {
  const res = await callApi("GET", "index?__smart_tutor_route=subjects%2Fmath-g6-national");
  assert.equal(res.statusCode, 200);
  assert.equal(res.body.subject.id, "math-g6-national");
  assert.ok(res.body.subject.units.length > 0);
});

/* ---------------- API end-to-end (in-memory mode) ---------------- */

test("API: health, subjects, lesson, student, quiz, grade flow", async () => {
  // health
  let res = await callApi("GET", "health");
  assert.equal(res.statusCode, 200);
  assert.equal(res.body.ok, true);
  assert.equal(res.body.agents, 8);

  // agents registry
  res = await callApi("GET", "agents");
  assert.equal(res.body.agents.length, 8);
  assert.ok(res.body.agents.every((a) => a.id && a.name && a.role));

  // subjects
  res = await callApi("GET", "subjects");
  assert.ok(res.body.subjects.length >= 1);

  // single lesson
  res = await callApi("GET", "subjects/math-g6-national/lessons/l1");
  assert.equal(res.body.lesson.title, "جمع الكسور وطرحها");

  // create student
  res = await callApi("POST", "students", { name: "طالب اختبار", grade: "grade6", curriculum: "national" });
  assert.equal(res.statusCode, 200);
  const studentId = res.body.student.id;

  // overview
  res = await callApi("GET", `students/${studentId}/overview`);
  assert.equal(res.statusCode, 200);
  assert.deepEqual(res.body.mastery, []);

  // explain (template fallback without AI keys)
  res = await callApi("POST", "explain", { subjectId: "math-g6-national", lessonId: "l1", style: "simple" });
  assert.equal(res.statusCode, 200);
  assert.ok(res.body.explanation.length > 20);

  // re-explain
  res = await callApi("POST", "reexplain", {
    subjectId: "math-g6-national", lessonId: "l1", weakSkills: ["توحيد المقامات"]
  });
  assert.equal(res.statusCode, 200);
  assert.ok(res.body.reExplanation);

  // quiz
  res = await callApi("POST", "quiz", {
    subjectId: "math-g6-national", lessonId: "l1", studentId, count: 5
  });
  assert.equal(res.statusCode, 200);
  assert.ok(res.body.testId);
  assert.equal(res.body.questions.length, 5);
  assert.ok(!("answerKey" in res.body), "answer key never sent to client");
  const testId = res.body.testId;
  const firstQ = res.body.questions[0];

  // grade with a wrong answer → error analysis + mastery step
  res = await callApi("POST", "quiz/grade", {
    testId, studentId, answers: { [firstQ.id]: "إجابة خاطئة تماماً" }
  });
  assert.equal(res.statusCode, 200);
  assert.ok(res.body.scorePct < 100);
  assert.ok(res.body.errorAnalysis);
  assert.ok(res.body.nextStep);

  // study plan
  res = await callApi("GET", `students/${studentId}/plan/math-g6-national`);
  assert.equal(res.statusCode, 200);
  assert.equal(res.body.plan.length, 7);
  assert.ok(res.body.plan.every((p) => p.action && p.reason));

  // admin students
  res = await callApi("GET", "admin/students");
  assert.equal(res.statusCode, 200);
  assert.ok(res.body.students.some((s) => s.id === studentId));

  // admin report
  res = await callApi("GET", `admin/students/${studentId}/report?subjectId=math-g6-national`);
  assert.equal(res.statusCode, 200);
  assert.ok(res.body.report.overview);
  assert.ok(Array.isArray(res.body.report.perLesson));

  // admin create test
  res = await callApi("POST", "admin/tests", {
    subjectId: "math-g6-national", lessonIds: ["l1", "l2"], count: 6, isAssignment: true
  });
  assert.equal(res.statusCode, 200);
  assert.ok(res.body.testId);

  // factory: worksheet
  res = await callApi("POST", "factory/produce", { kind: "worksheet", subjectId: "math-g6-national", lessonIds: ["l1"], count: 5 });
  assert.equal(res.statusCode, 200);
  assert.equal(res.body.document.kind, "worksheet");
  assert.ok(res.body.document.sections[0].items.length >= 1);

  // factory: exam + answer key
  res = await callApi("POST", "factory/produce", { kind: "exam", subjectId: "math-g6-national", lessonIds: ["l1", "l3"], count: 8 });
  assert.equal(res.statusCode, 200);
  assert.ok(res.body.answerKey.items.length >= 1);

  // factory: drills
  res = await callApi("POST", "factory/produce", { kind: "drills", subjectId: "math-g6-national", lessonIds: ["l5"], count: 9 });
  assert.equal(res.statusCode, 200);
  assert.equal(res.body.document.sections.length, 3, "graded drill levels");

  // factory: explanation
  res = await callApi("POST", "factory/produce", { kind: "explanation", subjectId: "math-g6-national", lessonIds: ["l2"], style: "visual" });
  assert.equal(res.statusCode, 200);
  assert.ok(res.body.document.body.length > 20);

  // factory: diagnostic
  res = await callApi("POST", "factory/produce", { kind: "diagnostic", subjectId: "math-g6-national", studentId });
  assert.equal(res.statusCode, 200);
  assert.ok(res.body.document.overview);

  // factory outputs list
  res = await callApi("GET", "factory/outputs");
  assert.ok(res.body.outputs.length >= 4);

  // unknown route
  res = await callApi("GET", "nope");
  assert.equal(res.statusCode, 404);
});

test("API: chat requires student and message", async () => {
  let res = await callApi("POST", "chat", { message: "" });
  assert.equal(res.statusCode, 400);
  res = await callApi("POST", "chat", { message: "مرحبا" });
  assert.equal(res.statusCode, 400);
});

test("repository mode is memory in tests", () => {
  assert.equal(repoMode(), "memory");
});


test("API: production admin routes fail closed and reject query credentials", async () => {
  const previousNodeEnv = process.env.NODE_ENV;
  const previousVercel = process.env.VERCEL;
  const previousSecret = process.env.ADMIN_SECRET;
  const previousLegacy = process.env.CRM_ADMIN_SECRET;
  try {
    process.env.NODE_ENV = "production";
    delete process.env.VERCEL;
    delete process.env.ADMIN_SECRET;
    delete process.env.CRM_ADMIN_SECRET;
    let res = await callApi("GET", "admin/students");
    assert.equal(res.statusCode, 401, "no configured secret must not expose admin routes");

    process.env.ADMIN_SECRET = "test-secret-value";
    res = await callApi("GET", "admin/students?secret=test-secret-value");
    assert.equal(res.statusCode, 401, "query-string secrets must be ignored");

    const req = {
      method: "GET",
      url: "http://localhost/api/admin/students",
      headers: { authorization: "Bearer test-secret-value" },
      [Symbol.asyncIterator]() { return { next: () => Promise.resolve({ done: true }) }; }
    };
    const mock = makeMockRes();
    await handler(req, mock);
    assert.notEqual(mock.statusCode, 401, "valid bearer credential must pass authentication");
    assert.equal(mock.statusCode, 500, "missing persistent storage must fail closed after authentication");
    assert.equal(mock.headers["cache-control"], "no-store");
  } finally {
    if (previousNodeEnv === undefined) delete process.env.NODE_ENV; else process.env.NODE_ENV = previousNodeEnv;
    if (previousVercel === undefined) delete process.env.VERCEL; else process.env.VERCEL = previousVercel;
    if (previousSecret === undefined) delete process.env.ADMIN_SECRET; else process.env.ADMIN_SECRET = previousSecret;
    if (previousLegacy === undefined) delete process.env.CRM_ADMIN_SECRET; else process.env.CRM_ADMIN_SECRET = previousLegacy;
  }
});


test("repository refuses ephemeral memory storage in production", () => {
  const previousNodeEnv = process.env.NODE_ENV;
  const previousVercel = process.env.VERCEL;
  const previousDatabaseUrl = process.env.DATABASE_URL;
  const previousKvUrl = process.env.KV_REST_API_URL;
  const previousKvToken = process.env.KV_REST_API_TOKEN;
  const previousUpstashUrl = process.env.UPSTASH_REDIS_REST_URL;
  const previousUpstashToken = process.env.UPSTASH_REDIS_REST_TOKEN;
  const previousCfAccount = process.env.CF_ACCOUNT_ID;
  const previousCfToken = process.env.CF_API_TOKEN;
  const previousCfChat = process.env.CF_CHAT_KV_ID;
  const previousCfCatalog = process.env.CF_CATALOG_KV_ID;
  try {
    process.env.NODE_ENV = "production";
    delete process.env.VERCEL;
    for (const key of ["DATABASE_URL","KV_REST_API_URL","KV_REST_API_TOKEN","UPSTASH_REDIS_REST_URL","UPSTASH_REDIS_REST_TOKEN","CF_ACCOUNT_ID","CF_API_TOKEN","CF_CHAT_KV_ID","CF_CATALOG_KV_ID"]) delete process.env[key];
    assert.throws(() => repoMode(), /Persistent storage is not configured/);
  } finally {
    const restore = (key, value) => value === undefined ? delete process.env[key] : process.env[key] = value;
    restore("NODE_ENV", previousNodeEnv);
    restore("VERCEL", previousVercel);
    restore("DATABASE_URL", previousDatabaseUrl);
    restore("KV_REST_API_URL", previousKvUrl);
    restore("KV_REST_API_TOKEN", previousKvToken);
    restore("UPSTASH_REDIS_REST_URL", previousUpstashUrl);
    restore("UPSTASH_REDIS_REST_TOKEN", previousUpstashToken);
    restore("CF_ACCOUNT_ID", previousCfAccount);
    restore("CF_API_TOKEN", previousCfToken);
    restore("CF_CHAT_KV_ID", previousCfChat);
    restore("CF_CATALOG_KV_ID", previousCfCatalog);
  }
});


test("API: ClaimFinder source directory is public, official-link-only metadata", async () => {
  const res = await callApi("GET", "claimfinder/sources");
  assert.equal(res.statusCode, 200);
  assert.equal(res.body.ok, true);
  const catalog = res.body.catalog;
  assert.equal(catalog.product, "ClaimFinder");
  assert.deepEqual(catalog.countries.map((country) => country.code), ["US", "AU", "CA", "GB"]);
  assert.equal(catalog.policy.bulkPersonalDataCollection, false);
  assert.equal(catalog.policy.storeIdentityDocuments, false);
  assert.equal(catalog.policy.submitClaimsForUsers, false);
  for (const country of catalog.countries) {
    assert.ok(country.sources.length > 0);
    for (const source of country.sources) {
      assert.match(source.url, /^https:\/\//);
      assert.equal(source.automation, "not_approved");
    }
  }
});
