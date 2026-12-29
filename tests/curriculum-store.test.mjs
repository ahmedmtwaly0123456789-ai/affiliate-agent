import test from "node:test";
import assert from "node:assert/strict";
import { buildStatements, storeCurriculum, nsId } from "../lib/curriculum-store.js";
import { curriculumStatusSnapshot } from "../lib/curriculum.js";
import { groundLessons, groundedRatio, questionProblem, verifier, normalizeAr, pageRelevance } from "../lib/pipeline.js";

const curriculum = {
  id: "science-g5-national", name: "العلوم", grade: "g5", curriculum: "national",
  provenance: { pipeline: "v1", verification: { overallConfidence: 0.82 }, sources: [] },
  units: [{ id: "u1", title: "الماء", verification: { confidence: 0.8 }, lessons: [
    { id: "l1", title: "دورة الماء", summary: "s", content: "c", skills: ["a"], sources: [1, 2],
      questions: [{ kind: "mcq", difficulty: 1, prompt: "ما أول مرحلة في دورة الماء؟", options: ["التبخر", "التكثف", "الهطول"], answer: "التبخر" }] }
  ] }]
};

test("buildStatements namespaces ids and marks pipeline output verified", () => {
  const { statements, counts, status } = buildStatements(curriculum);
  assert.equal(status, "verified");
  assert.deepEqual(counts, { units: 1, lessons: 1, questions: 1 });
  const lessonInsert = statements.find(([t]) => t.startsWith("INSERT INTO lessons"));
  assert.equal(lessonInsert[1][0], nsId("science-g5-national", "l1"));
  assert.equal(buildStatements({ ...curriculum, provenance: undefined }).status, "seed");
});

test("storeCurriculum returns null without a database and runs statements with an adapter", async () => {
  assert.equal(await storeCurriculum(curriculum, { adapter: null }), null);
  let n = 0;
  const r = await storeCurriculum(curriculum, { adapter: { exec: async (st) => { n = st.length; } } });
  assert.equal(r.lessons, 1);
  assert.ok(n >= 7);
});

test("grounding accepts only lessons with exact, semantically relevant source quotations", () => {
  const quote = "تحدث دورة الماء في الطبيعة عندما تتبخر المياه بفعل حرارة الشمس ثم يتكاثف بخار الماء ويهطل مطرا.";
  const pages = [
    { url: "https://a.com", text: `الوحدة الأولى: ${quote}` },
    { url: "https://b.com", text: "شرح مبسط لأجزاء النبات ووظائف الجذر والساق والأوراق." }
  ];
  const { units, dropped } = groundLessons(
    [{ id: "u1", title: "الماء", lessons: [
      { id: "l1", title: "دورة الماء", evidence: [{ source: 1, quote }] },
      { id: "l2", title: "الكواكب الغازية العملاقة" }
    ] }], pages);
  assert.equal(units[0].lessons.length, 1);
  assert.deepEqual(units[0].lessons[0].sources, [1]);
  assert.equal(units[0].lessons[0].evidence[0].quote, quote);
  assert.equal(dropped.length, 1);
  assert.match(dropped[0].reason, /لم يقدم المحلل اقتباساً/);
  assert.ok(groundedRatio("الألوان", "نص عن الماء") < 0.5);
  assert.equal(normalizeAr("الْمَاءُ"), "الماء");
});

test("verifier trusts validated quotations, not the model's claimed sources", async () => {
  const quote = "تحدث دورة الماء في الطبيعة عندما تتبخر المياه بفعل حرارة الشمس ثم يتكاثف بخار الماء ويهطل مطرا.";
  const pages = [
    { url: "https://ekb.moe.gov.eg/1", text: quote, trust: 1 },
    { url: "https://other.com/1", text: "هذا النص يتناول أجزاء النبات ووظائف الجذر والساق والأوراق.", trust: 0.65 }
  ];
  const units = [{ id: "u1", title: "الماء", sources: [1, 2], lessons: [
    { id: "l1", title: "دورة الماء", evidence: [{ source: 1, quote }] }
  ] }];
  const out = await verifier({ subject: "s", grade: "g", track: "general", units, pages });
  assert.equal(out.unitReports[0].sources, 1, "only the page with validated lesson evidence counts");
});

test("question quality rules", () => {
  assert.equal(questionProblem(curriculum.units[0].lessons[0].questions[0]), null);
  assert.match(questionProblem({ kind: "mcq", difficulty: 1, prompt: "سؤال طويل كفاية؟", options: ["أ", "ب", "ج"], answer: "د" }), /الخيارات/);
  assert.match(questionProblem({ kind: "mcq", difficulty: 1, prompt: "سؤال طويل كفاية؟", options: ["أ", "أ", "ج"], answer: "أ" }), /مكررة/);
  assert.match(questionProblem({ kind: "short", difficulty: 5, prompt: "سؤال طويل كفاية؟", answer: "x" }), /صعوبة/);
});

import { masteryNextStep } from "../lib/agents.js";
import { listMastery, getMastery, lessonKey, splitLessonKey } from "../lib/repository.js";

test("student progress does not collide between subjects sharing lesson ids", async () => {
  const sid = "00000000-0000-4000-8000-000000000001";
  await masteryNextStep({ studentId: sid, subjectId: "math-g6-national", lessonId: "l1", scorePct: 95 });
  assert.equal((await getMastery(sid, "l1", "math-g6-national")).attempts, 1);
  assert.equal(await getMastery(sid, "l1", "science-g6-national"), null);
  await masteryNextStep({ studentId: sid, subjectId: "science-g6-national", lessonId: "l1", scorePct: 40 });
  const rows = (await listMastery(sid)).map((m) => splitLessonKey(m.lesson_id));
  assert.equal(rows.length, 2);
  assert.equal(lessonKey("a", "l1"), "a:l1");
  assert.equal(lessonKey("a", "a:l1"), "a:l1");
});


test("pipeline status hides unverified seed curricula and lists verified Neon curricula", () => {
  const fileCurricula = [{ id: "math-g6-national", name: "رياضيات", grade: "g6", curriculum: "national", units: [
    { lessons: [{ questions: [{}, {}] }] }
  ] }];
  const emptyDb = curriculumStatusSnapshot([], fileCurricula);
  assert.equal(emptyDb.source, "files-fallback");
  assert.equal(emptyDb.curricula.length, 0, "unverified file fixtures are not presented as live curricula");

  const verified = {
    ...fileCurricula[0],
    name: "نسخة Neon",
    status: "verified",
    provenance: { pipeline: "v1" }
  };
  const dbCurricula = curriculumStatusSnapshot([verified], fileCurricula);
  assert.equal(dbCurricula.source, "neon");
  assert.equal(dbCurricula.curricula.length, 1);
  assert.equal(dbCurricula.curricula[0].name, "نسخة Neon");
  assert.equal(dbCurricula.curricula[0].provenance, "pipeline");
});

test("draft statement writes only to curriculum_drafts and is idempotent", async () => {
  const { buildDraftStatement } = await import("../lib/curriculum-store.js");
  const [sql, params] = buildDraftStatement({ id: "math-g5-general", units: [] }, { blockers: "x", stats: { a: 1 }, runId: null });
  assert.match(sql, /INSERT INTO curriculum_drafts/);
  assert.match(sql, /ON CONFLICT \(subject_id\) DO UPDATE/);
  assert.doesNotMatch(sql, /subjects|lessons|units/);
  assert.equal(params[0], "math-g5-general");
});


test("sample curriculum marker is detected with Arabic whitespace", async () => {
  const { isVerifiedCurriculum } = await import("../lib/curriculum.js");
  assert.equal(isVerifiedCurriculum({ status: "verified", description: "منهج عينة محسوبة", provenance: { pipeline: "v1" } }), false);
});


test("page relevance requires the requested subject and grade, not generic curriculum markers", () => {
  const unrelatedArabic = "اللغة العربية للصف السادس الابتدائي الفصل الدراسي الاول الوحدة الأولى الدرس الأول القراءة والقواعد النحوية";
  assert.equal(pageRelevance(unrelatedArabic, "الرياضيات", "الصف السادس الابتدائي"), 0);
  const mathPage = "كتاب الرياضيات للصف السادس الابتدائي الوحدة الأولى الدرس الأول الأعداد والعمليات الحسابية";
  assert.ok(pageRelevance(mathPage, "الرياضيات", "الصف السادس الابتدائي") >= 0.5);
  assert.equal(pageRelevance("كتاب الرياضيات للصف الأول الثانوي الوحدة الأولى الدرس الأول", "الرياضيات", "الصف السادس الابتدائي"), 0);
});
