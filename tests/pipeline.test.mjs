import test from "node:test";
import assert from "node:assert/strict";
import handler from "../api/[...path].js";
import {
  PIPELINE_AGENTS,
  CURRICULUM_REVIEW_AGENTS,
  applyCurriculumRevisionEdits,
  gateReviewer,
  VERIFICATION_POLICY,
  groundLessons,
  lessonEvidence,
  semanticTitleScore,
  sourceHunter,
  officialCurriculumCandidates,
  isEgyptianCurriculumPage,
  pageRelevance,
  claimBelongsToUnit,
  claimsForUnits,
  buildClaimsFromUnits,
  groundedJudgments,
  sanitizer,
  verifier,
  enricher,
  questionBuilder
} from "../lib/pipeline.js";
import { htmlToText, domainTrust, isBlockedDomain, countIndependentDomains, isPublicAddress, pdfPageNeedsOcr, chooseBetterPdfPageText, parsePdfPageCount, splitPdfTextPages } from "../lib/websearch.js";
import { gradeAnswers } from "../lib/agents.js";
import { mafcGate, explainMafcRejection } from "../lib/gates/mafc.js";
import { makeEvidenceNode, verifyEvidenceNode } from "../lib/gates/svs.js";
import { pdsScore, PERSPECTIVE_POLICY } from "../lib/bias/perspectives.js";
import { getSubject, isVerifiedCurriculum } from "../lib/curriculum.js";
import { buildStatements, recordCurriculumReviews, listCurriculumVersions, listCurriculumReviews } from "../lib/curriculum-store.js";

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

/* ---------------- curriculum map ---------------- */

test("curriculum map covers 2 tracks × 9 grades with real subjects", async () => {
  const res = await callApi("GET", "curriculum/map");
  assert.equal(res.statusCode, 200);
  const map = res.body.map;
  assert.equal(map.tracks.length, 2, "general + azhar");
  assert.equal(Object.keys(map.grades).length, 9, "grades 1-9");

  const general = map.tracks.find((t) => t.id === "general");
  const azhar = map.tracks.find((t) => t.id === "azhar");
  assert.ok(general, "general track exists");
  assert.ok(azhar, "azhar track exists");

  // general: primary 1-3 has arabic+math only
  assert.deepEqual(
    general.grades.g1.map((s) => s.key).sort(),
    ["arabic", "math"]
  );
  // general: from g4 science & social appear
  assert.ok(general.grades.g4.some((s) => s.key === "science"));
  assert.ok(general.grades.g4.some((s) => s.key === "social"));
  // azhar: quran, nahw, fiqh present
  assert.ok(azhar.grades.g1.some((s) => s.key === "quran"));
  assert.ok(azhar.grades.g6.some((s) => s.key === "nahw"));
  assert.ok(azhar.grades.g9.some((s) => s.key === "fiqh"));

  // readiness flags: nahw-g6-azhar should be ready (seed curriculum exists)
  const nahw = azhar.grades.g6.find((s) => s.key === "nahw");
  assert.equal(nahw.ready, false, "unverified seed curricula are not marked ready");
  // math g6 general ready via national alias
  const mathG6 = general.grades.g6.find((s) => s.key === "math");
  assert.equal(mathG6.ready, false, "unverified seed math curriculum is not marked ready");
  // something not ready
  const sciG5 = general.grades.g5.find((s) => s.key === "science");
  assert.equal(sciG5.ready, false, "science g5 not collected yet");
});

test("unverified sample curricula fail the student publication gate", () => {
  assert.equal(isVerifiedCurriculum({ id: "math-g6-national", description: "منهج عينة", status: "seed" }), false);
  assert.equal(isVerifiedCurriculum({ id: "math-g6-national", description: "منهج موثق", status: "verified", provenance: { pipeline: "v1" } }), true);
});

/* ---------------- pipeline registry + policy ---------------- */

test("official curriculum candidates point to the exact current-year Egyptian Ministry files", () => {
  const g6 = officialCurriculumCandidates({ subject: "الرياضيات", grade: "الصف السادس الابتدائي", track: "general", year: 2026 });
  const g7 = officialCurriculumCandidates({ subject: "الرياضيات", grade: "الصف الأول الإعدادي", track: "general", year: 2026 });
  const g9 = officialCurriculumCandidates({ subject: "الرياضيات", grade: "الصف الثالث الإعدادي", track: "general", year: 2026 });
  assert.match(g6[0].url, /Math_Primary6_T1\.pdf$/);
  assert.match(g7[0].url, /Math_Prep1_T1\.pdf$/);
  assert.match(g9[0].url, /StudentBook\/Math_EN_prep3_t1\.pdf$/);
  assert.equal(g9[0].sourceKind, "official_ministry_student_book");
  assert.equal(g9[0].language, "en");
  assert.match(g9[1].url, /Math_ar_prep3_t1_Assmt\.pdf$/);
  assert.equal(g9[1].sourceKind, "official_ministry_assessments");
  assert.equal(officialCurriculumCandidates({ subject: "اللغة العربية", grade: "الصف السادس الابتدائي", track: "general", year: 2026 }).length, 0);
  assert.equal(officialCurriculumCandidates({ subject: "الرياضيات", grade: "الصف السادس الابتدائي", track: "azhar", year: 2026 }).length, 0);
});

test("only Egyptian curricula and the requested educational track pass source validation", () => {
  assert.equal(isEgyptianCurriculumPage("وزارة التربية والتعليم المصرية كتاب الرياضيات الصف السادس الوحدة الأولى", "https://studentbooks.moe.gov.eg/book.pdf", "general"), true);
  assert.equal(isEgyptianCurriculumPage("منهج الرياضيات للصف السادس في المملكة العربية السعودية", "https://example.com/book.pdf", "general"), false);
  assert.equal(isEgyptianCurriculumPage("الأزهر الشريف قطاع المعاهد الأزهرية منهج النحو", "https://azhar.eg/book.pdf", "azhar"), true);
  assert.equal(isEgyptianCurriculumPage("كتاب الرياضيات وزارة التربية والتعليم المصرية", "https://studentbooks.moe.gov.eg/book.pdf", "azhar"), false);
  assert.equal(isEgyptianCurriculumPage("الرياضيات الصف السادس الابتدائي الفصل الدراسي الأول وزارة التربية والتعليم جمهورية مصر العربية 2026/2027", "https://elearnningcontent.blob.core.windows.net/elearnningcontent/2026_2027/Primary/Primary6/Term1/StudentBook/Math_Ar_prim6_TR1.pdf", "general"), true);
});

test("pipeline exposes 9 collection agents and a strict verification policy", async () => {
  const res = await callApi("GET", "pipeline/agents");
  assert.equal(res.statusCode, 200);
  assert.equal(res.body.agents.length, 9);
  const ids = res.body.agents.map((a) => a.id);
  assert.deepEqual(ids, [
    "source_hunter", "collector", "inola_cordon", "analyst", "sanitizer",
    "verifier", "enricher", "question_builder", "gate_reviewer"
  ]);
  assert.ok(res.body.agents.every((a) => a.name && a.role));
  assert.equal(res.body.policy.minSourcesPerUnit, 1);
  assert.equal(res.body.policy.minIndependentDomains, 1);
  assert.equal(res.body.reviewerAgents.length, 3);
  assert.equal(res.body.revisionAgent.id, "curriculum_revision");
  assert.deepEqual(res.body.reviewerAgents.map((a) => a.id), [
    "subject_matter_reviewer", "pedagogy_reviewer", "assessment_reviewer"
  ]);
});

test("pipeline status lists published curricula with provenance", async () => {
  const res = await callApi("GET", "pipeline/status");
  assert.equal(res.statusCode, 200);
  const list = res.body.curricula;
  assert.ok(list.every((item) => item.provenance === "pipeline"), "only verified pipeline curricula are listed");
});

/* ---------------- websearch helpers (no network) ---------------- */

test("htmlToText strips scripts, nav and junk", () => {
  const html = `
    <html><head><script>evil()</script><style>.x{}</style></head>
    <body>
      <nav>القائمة الرئيسية رابط رابط</nav>
      <header>شعار الموقع</header>
      <h1>وحدة الأولى: الكسور</h1>
      <p>الدرس الأول: جمع الكسور المتشابهة.</p>
      <ul><li>نحتفظ بالمقام</li><li>نجمع البسطين</li></ul>
      <footer>جميع الحقوق محفوظة</footer>
      <script>another()</script>
    </body></html>`;
  const text = htmlToText(html);
  assert.ok(text.includes("وحدة الأولى: الكسور"));
  assert.ok(text.includes("• نحتفظ بالمقام"));
  assert.ok(!text.includes("evil()"));
  assert.ok(!text.includes("جميع الحقوق"));
  assert.ok(!text.includes("القائمة الرئيسية"));
});

test("domainTrust ranks ministry/azhar highest and blocks video/social domains", () => {
  assert.equal(domainTrust("https://ekb.moe.gov.eg/book/1"), 1.0);
  assert.equal(domainTrust("https://azhar.eg/student"), 1.0);
  assert.ok(domainTrust("https://aladwaa.com/x") > domainTrust("https://random-blog.org/x"));
  assert.equal(domainTrust("https://unknown.example.com/x"), 0.25);

  assert.ok(isBlockedDomain("https://www.youtube.com/watch?v=1"));
  assert.ok(isBlockedDomain("https://facebook.com/groups/1"));
  assert.ok(!isBlockedDomain("https://aladwaa.com/lesson"));
});

test("countIndependentDomains counts distinct hosts", () => {
  assert.equal(
    countIndependentDomains(["https://a.com/1", "https://a.com/2", "https://b.com/1"]),
    2
  );
  assert.equal(countIndependentDomains(["https://x.com/1"]), 1);
});

/* ---------------- quote-level source grounding ---------------- */

test("grounding accepts semantically matching verbatim evidence and records provenance", () => {
  const quote = "يتناول الدرس جمع الكسور المتشابهة مع توحيد المقامات ثم جمع البسطين للوصول إلى الناتج الصحيح.";
  const pages = [{ url: "https://textbook.edu.eg/science", title: "كتاب الرياضيات", text: `فهرس الكتاب. ${quote} نهاية النص.` }];
  const units = [{ id: "u1", title: "الكسور", lessons: [{
    id: "l1", title: "إضافة الكسور المتشابهة",
    evidence: [{ source: 1, quote }]
  }] }];
  const result = groundLessons(units, pages);
  assert.equal(result.units.length, 1);
  assert.equal(result.units[0].lessons[0].grounded, true);
  assert.equal(result.units[0].lessons[0].evidence[0].url, pages[0].url);
  assert.deepEqual(result.dropped, []);
  assert.ok(semanticTitleScore("جمع الكسور المتشابهة", quote) >= 0.66);
});

test("grounding rejects invented, mismatched, or missing quotations with an audit reason", () => {
  const pages = [{ url: "https://textbook.edu.eg", text: "يتناول النص النباتات وأجزاءها ووظائف الجذر والساق والأوراق في حياة النبات." }];
  const units = [{ id: "u1", title: "الوحدة", lessons: [
    { id: "l1", title: "الحروب العالمية", evidence: [{ source: 1, quote: "يتناول الدرس الحروب العالمية وأسبابها ونتائجها التاريخية بالتفصيل." }] },
    { id: "l2", title: "العمليات الحسابية", evidence: [{ source: 1, quote: "هذا اقتباس مختلق لا يظهر في نص الصفحة إطلاقا مهما بحثنا." }] },
    { id: "l3", title: "النباتات", evidence: [] }
  ] }];
  const result = groundLessons(units, pages);
  assert.equal(result.units.length, 0);
  assert.equal(result.dropped.length, 3);
  assert.ok(result.dropped.every((item) => item.reason && Array.isArray(item.candidateSources)));
  assert.match(result.dropped[0].reason, /غير موجود حرفياً|تطابقاً دلالياً/);
  assert.match(result.dropped[2].reason, /لم يقدم المحلل اقتباساً/);
});

test("analyst evidence must reference an existing source and a sufficiently long exact excerpt", () => {
  const pages = [{ url: "https://book.edu", text: "الدرس يشرح دورة الماء والتبخر والتكاثف والهطول في الطبيعة." }];
  assert.deepEqual(lessonEvidence({ title: "دورة الماء", evidence: [{ source: 2, quote: "الدرس يشرح دورة الماء والتبخر والتكاثف والهطول في الطبيعة." }] }, pages), []);
  assert.deepEqual(lessonEvidence({ title: "دورة الماء", evidence: [{ source: 1, quote: "دورة الماء" }] }, pages), []);
});

/* ---------------- sanitizer (deterministic fallback) ---------------- */

test("sanitizer dedupes lessons and strips junk lines", async () => {
  const units = [
    {
      id: "u1",
      title: "الوحدة الأولى",
      lessons: [
        { id: "l1", title: "جمع الكسور", summary: "ملخص", content: "قاعدة 1\nاضغط هنا لتحميل الكتاب\nشارك الصفحة", skills: [] },
        { id: "l2", title: "جمع  الكسور", summary: "", content: "", skills: [] }, // duplicate after normalization
        { id: "l3", title: "طرح الكسور", summary: "", content: "", skills: [] }
      ]
    }
  ];
  const out = await sanitizer({ units, pages: [] });
  assert.equal(out.units[0].lessons.length, 2, "duplicate removed");
  assert.ok(out.removedCount >= 1);
  const l1 = out.units[0].lessons[0];
  assert.ok(!l1.content.includes("اضغط هنا"));
  assert.ok(!l1.content.includes("شارك"));
  assert.ok(l1.content.includes("قاعدة 1"));
});

/* ---------------- verifier (dual-source policy core) ---------------- */

test("verifier marks units by source independence and official boost", async () => {
  const pages = [
    { url: "https://ekb.moe.gov.eg/1", text: "x", trust: 1.0 },
    { url: "https://aladwaa.com/1", text: "x", trust: 0.65 },
    { url: "https://aladwaa.com/2", text: "x", trust: 0.65 }
  ];
  const units = [
    { id: "u1", title: "قوية", sources: [1, 2] },       // 2 sources, 2 domains, official
    { id: "u2", title: "ضعيفة", sources: [3] },          // single non-official domain
    { id: "u3", title: "مكرر النطاق", sources: [2, 3] }  // 2 sources but same domain
  ];
  const out = await verifier({ subject: "الرياضيات", grade: "g6", track: "general", units, pages });

  const u1 = out.unitReports.find((r) => r.unitId === "u1");
  assert.equal(u1.status, "verified");
  assert.equal(u1.hasOfficialSource, true);
  assert.ok(u1.confidence >= VERIFICATION_POLICY.minOverallConfidence);

  const u2 = out.unitReports.find((r) => r.unitId === "u2");
  assert.equal(u2.independentDomains, 1);
  assert.equal(u2.status, "verified", "relaxed mode: one trusted source (trust >= 0.5) verifies");

  const low = await verifier({ subject: "x", grade: "g6", track: "general", units: [{ id: "u9", title: "ض", sources: [1] }], pages: [{ url: "https://weak.example/1", text: "x", trust: 0.2 }] });
  assert.notEqual(low.unitReports[0].status, "verified", "an untrusted single source never auto-verifies");

  const u3 = out.unitReports.find((r) => r.unitId === "u3");
  assert.equal(u3.independentDomains, 1, "same domain counted once");
  assert.ok(u3.status !== "verified" || u3.confidence < u1.confidence);

  assert.ok(out.summary.total === 3);
  assert.ok(out.summary.verified >= 1);
});

/* ---------------- gate reviewer ---------------- */

test("gate reviewer blocks empty curricula and weak verification", async () => {
  const blocked = await gateReviewer({
    subject: "اختبار",
    grade: "g6",
    units: [],
    verification: { summary: { rejected: 2, verified: 0, needsReview: 0, overallConfidence: 0.3 } },
    questionStats: { total: 0 }
  });
  assert.equal(blocked.approved, false);
  assert.ok(blocked.blockers.length >= 2);

  const approved = await gateReviewer({
    subject: "اختبار",
    grade: "g6",
    units: [{ id: "u1", title: "و", lessons: [{ id: "l1", title: "د", questions: [{}] }] }],
    verification: { summary: { rejected: 0, verified: 3, needsReview: 0, overallConfidence: 0.9 } },
    questionStats: { total: 9 }
  });
  assert.equal(approved.approved, true);
});

/* ---------------- question builder (seed mode, no AI) ---------------- */

test("question builder keeps bank questions and tags new ones", async () => {
  const units = [
    {
      id: "u1",
      title: "الوحدة",
      lessons: [
        {
          id: "l1",
          title: "جمع الكسور",
          skills: ["جمع المتشابهة"],
          content: "قاعدة",
          questions: [
            { id: "l1-q1", kind: "mcq", difficulty: 1, prompt: "ما ناتج جمع 1/5 + 2/5 ؟", options: ["3/5", "2/5", "3/10"], answer: "3/5", explanation: "ت" },
            { id: "l1-q2", kind: "mcq", difficulty: 1, prompt: "س", options: ["أ"], answer: "أ", explanation: "ت" }
          ]
        }
      ]
    }
  ];
  const out = await questionBuilder({ subject: "رياضيات", grade: "g6", units });
  // without AI key, valid bank questions pass through; malformed ones are dropped
  assert.equal(out.units[0].lessons[0].questions.length, 1);
  assert.equal(out.totalQuestions, 1);
});

/* ---------------- cross-curriculum grading integrity ---------------- */

test("seeded Azhar nahw questions grade correctly", () => {
  const subject = getSubject("nahw-g6-azhar");
  assert.ok(subject, "nahw curriculum");
  const lesson = subject.units[0].lessons[0];
  const questions = lesson.questions.filter((q) => q.kind === "mcq").slice(0, 5);
  // answer everything correctly → 100%
  const answers = Object.fromEntries(questions.map((q) => [q.id, q.answer]));
  const result = gradeAnswers(questions, answers);
  assert.equal(result.scorePct, 100);
  // answer wrong → 0
  const wrong = Object.fromEntries(questions.map((q) => [q.id, "إجابة أخرى"]));
  const result2 = gradeAnswers(questions, wrong);
  assert.equal(result2.scorePct, 0);
});

test("g7 and g9 math seed answers are computationally correct", () => {
  const g7 = getSubject("math-g7-national");
  const g9 = getSubject("math-g9-national");
  assert.ok(g7 && g9);
  // find the pythagoras question and verify numerically
  const g9Pyth = g9.units[2].lessons[0].questions.find((q) => q.prompt.includes("الوتر"));
  const match = g9Pyth.prompt.match(/(\d+)\s*سم و\s*(\d+)\s*سم/);
  const [a, b] = [Number(match[1]), Number(match[2])];
  const c = Math.sqrt(a * a + b * b);
  assert.equal(g9Pyth.answer, String(c), "hypotenuse computed correctly");
});

/* ---------------- pipeline run API (no AI → stops safely) ---------------- */

test("POST pipeline/run validates input", async () => {
  let res = await callApi("POST", "pipeline/run", {});
  assert.equal(res.statusCode, 400);

  res = await callApi("POST", "pipeline/run", { subject: "الرياضيات" });
  assert.equal(res.statusCode, 400);
});


/* ---------------- SSRF destination validation ---------------- */

test("public address validator rejects loopback, private, link-local and reserved IPs", () => {
  for (const ip of ["127.0.0.1", "10.0.0.8", "172.16.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1", "0.0.0.0", "224.0.0.1", "198.18.0.1", "203.0.113.4", "::1", "fc00::1", "fe80::1", "2001:db8::1"]) {
    assert.equal(isPublicAddress(ip), false, ip);
  }
  for (const ip of ["8.8.8.8", "1.1.1.1", "2606:4700:4700::1111"]) {
    assert.equal(isPublicAddress(ip), true, ip);
  }
});


/* ---------------- durable curriculum versions ---------------- */

test("approved curricula are stored as immutable versioned database snapshots", () => {
  const curriculum = {
    id: "test-math-g5", name: "رياضيات", grade: "g5", curriculum: "national",
    units: [{ id: "u1", title: "الوحدة", lessons: [{ id: "l1", title: "الدرس", content: "شرح", skills: ["مهارة"], questions: [{ kind: "short", prompt: "سؤال", answer: "إجابة" }] }] }],
    provenance: { pipeline: "v1", sources: [{ url: "https://example.edu" }] }
  };
  const built = buildStatements(curriculum, { run: { id: "00000000-0000-0000-0000-000000000001" } });
  const versionInsert = built.statements.find(([sql]) => sql.includes("INSERT INTO curriculum_versions"));
  const lock = built.statements.find(([sql]) => sql.includes("pg_advisory_xact_lock"));
  assert.ok(lock, "serializes concurrent version assignment per subject");
  assert.ok(versionInsert, "writes a durable version row");
  assert.match(versionInsert[0], /MAX.*version.*0.*1/);
  assert.equal(JSON.parse(versionInsert[1][2]).units[0].lessons[0].questions[0].answer, "إجابة");
  assert.equal(versionInsert[1][0], curriculum.id);
  assert.equal(built.counts.lessons, 1);
  assert.equal(built.status, "verified");
});


/* ---------------- independent curriculum review gate ---------------- */

test("publication is blocked unless all three independent reviewers complete", async () => {
  const base = {
    subject: "اختبار", grade: "g6",
    units: [{ id: "u1", title: "و", lessons: [{ id: "l1", title: "د", questions: [{}, {}, {}] }] }],
    verification: { summary: { rejected: 0, verified: 3, needsReview: 0, overallConfidence: 0.9 } },
    questionStats: { total: 3 }
  };
  const incomplete = await gateReviewer({ ...base, peerReviews: { completed: 2, reviewers: [] } });
  assert.equal(incomplete.approved, false);
  assert.ok(incomplete.blockers.some((x) => x.includes("لم تكتمل مراجعات")));
});

test("critical or major peer-review findings block publication", async () => {
  const base = {
    subject: "اختبار", grade: "g6",
    units: [{ id: "u1", title: "و", lessons: [{ id: "l1", title: "د", questions: [{}, {}, {}] }] }],
    verification: { summary: { rejected: 0, verified: 3, needsReview: 0, overallConfidence: 0.9 } },
    questionStats: { total: 3 },
    peerReviews: {
      completed: 3,
      reviewers: [
        { reviewerId: "subject_matter_reviewer", issues: [] },
        { reviewerId: "pedagogy_reviewer", issues: [{ severity: "major", issue: "تسلسل غير صحيح" }] },
        { reviewerId: "assessment_reviewer", issues: [] }
      ]
    }
  };
  const result = await gateReviewer(base);
  assert.equal(result.approved, false);
  assert.ok(result.blockers.some((x) => x.includes("تسلسل غير صحيح")));
});

test("curriculum version and review history endpoints require admin auth", async () => {
  const previous = {
    nodeEnv: process.env.NODE_ENV,
    admin: process.env.ADMIN_SECRET,
    legacy: process.env.CRM_ADMIN_SECRET
  };
  try {
    process.env.NODE_ENV = "production";
    delete process.env.ADMIN_SECRET;
    delete process.env.CRM_ADMIN_SECRET;
    const versions = await callApi("GET", "pipeline/versions/math-g5-national");
    const reviews = await callApi("GET", "pipeline/reviews/00000000-0000-0000-0000-000000000001");
    assert.equal(versions.statusCode, 401);
    assert.equal(reviews.statusCode, 401);
  } finally {
    if (previous.nodeEnv === undefined) delete process.env.NODE_ENV; else process.env.NODE_ENV = previous.nodeEnv;
    if (previous.admin === undefined) delete process.env.ADMIN_SECRET; else process.env.ADMIN_SECRET = previous.admin;
    if (previous.legacy === undefined) delete process.env.CRM_ADMIN_SECRET; else process.env.CRM_ADMIN_SECRET = previous.legacy;
  }
});


test("review verdicts and version history use parameterized database operations", async () => {
  const calls = [];
  const adapter = {
    async exec(statements) { calls.push({ type: "exec", statements }); },
    async all(sql, params) { calls.push({ type: "all", sql, params }); return []; }
  };
  const peerReviews = {
    reviewers: [
      { reviewerId: "subject_matter_reviewer", status: "completed", approved: true, summary: "سليم", issues: [] },
      { reviewerId: "pedagogy_reviewer", status: "completed", approved: true, summary: "سليم", issues: [] },
      { reviewerId: "assessment_reviewer", status: "completed", approved: false, summary: "ملاحظة", issues: [{ severity: "major", issue: "خطأ" }] }
    ]
  };
  const saved = await recordCurriculumReviews("00000000-0000-0000-0000-000000000001", "math-g5", peerReviews, 1, { adapter });
  assert.equal(saved, 3);
  assert.equal(calls[0].statements.length, 3);
  assert.ok(calls[0].statements.every(([sql]) => sql.includes("INSERT INTO curriculum_reviews") && sql.includes("iteration")));
  await recordCurriculumReviews("00000000-0000-0000-0000-000000000001", "math-g5", peerReviews, 2, { adapter });
  assert.equal(calls[1].statements[0][1][3], 2, "the post-correction review is stored as iteration 2");
  await listCurriculumVersions("math-g5", 500, { adapter });
  await listCurriculumReviews("00000000-0000-0000-0000-000000000001", { adapter });
  assert.deepEqual(calls[2].params, ["math-g5", 100], "history limit is capped");
  assert.match(calls[3].sql, /ORDER BY iteration, reviewer/);
  assert.deepEqual(calls[3].params, ["00000000-0000-0000-0000-000000000001"]);
});


test("revision patches may change lesson wording but never question identity or answer keys", () => {
  const original = [{
    id: "u1", title: "الوحدة", lessons: [{
      id: "l1", title: "الدرس", summary: "ملخص قديم", content: "شرح قديم",
      skills: ["مهارة"], questions: [{
        id: "q1", kind: "mcq", difficulty: 1, prompt: "السؤال الأصلي؟",
        options: ["أ", "ب", "ج"], answer: "أ", explanation: "تفسير قديم", skill: "مهارة"
      }]
    }]
  }];
  const revised = applyCurriculumRevisionEdits(original, {
    lessons: [{
      id: "l1", title: "عنوان مزيف", summary: "ملخص أوضح", content: "شرح أوضح",
      questions: [{ id: "q1", prompt: "سؤال معدل", answer: "ب", options: ["x"] }],
      questionExplanations: [{ id: "q1", explanation: "تفسير أوضح" }]
    }, {
      id: "unknown", summary: "درس غير موجود", content: "لا يضاف"
    }]
  });
  const lesson = revised.units[0].lessons[0];
  const question = lesson.questions[0];
  assert.equal(revised.applied, true);
  assert.equal(lesson.title, "الدرس");
  assert.deepEqual(lesson.skills, ["مهارة"]);
  assert.equal(question.id, "q1");
  assert.equal(question.prompt, "السؤال الأصلي؟");
  assert.deepEqual(question.options, ["أ", "ب", "ج"]);
  assert.equal(question.answer, "أ");
  assert.equal(question.explanation, "تفسير أوضح");
  assert.equal(revised.units[0].lessons.length, 1);
});


test("each peer reviewer must explicitly approve before curriculum publication", async () => {
  const result = await gateReviewer({
    subject: "اختبار", grade: "g6",
    units: [{ id: "u1", title: "و", lessons: [{ id: "l1", title: "د", questions: [{}, {}, {}] }] }],
    verification: { summary: { rejected: 0, verified: 3, needsReview: 0, overallConfidence: 0.9 } },
    questionStats: { total: 3 },
    peerReviews: {
      completed: 3,
      reviewers: [
        { reviewerId: "subject_matter_reviewer", status: "completed", approved: true, issues: [] },
        { reviewerId: "pedagogy_reviewer", status: "completed", approved: false, issues: [] },
        { reviewerId: "assessment_reviewer", status: "completed", approved: true, issues: [] }
      ]
    }
  });
  assert.equal(result.approved, false);
  assert.ok(result.blockers.some((x) => x.includes("لم يمنح موافقة صريحة")));
});

test("recoverEvidence accepts only verbatim, topic-bearing quotes",async()=>{
 const { recoverEvidence } = await import("../lib/pipeline.js");
 const text="يتعلم الطالب في هذا الدرس ضرب الأعداد العشرية بخطوات واضحة ومثال محلول بالتفصيل. نص آخر لا علاقة له.";
 const pages=[{url:"https://a.example/x",text}];
 const units=[{id:"u1",title:"الأعداد العشرية",lessons:[{id:"l1",title:"ضرب الأعداد العشرية",evidence:[]},{id:"l2",title:"ضرب الأعداد العشرية",evidence:[]}]}];
 const good="يتعلم الطالب في هذا الدرس ضرب الأعداد العشرية بخطوات واضحة";
 const ask=async()=>({value:{lessons:[{id:"l1",evidence:[{source:1,quote:good}]},{id:"l2",evidence:[{source:1,quote:"اقتباس مختلق غير موجود في النص إطلاقاً أبداً"}]}]}});
 const out=await recoverEvidence({units,pages,ask});
 assert.equal(out.recovered,1);
 assert.equal(out.units[0].lessons[0].evidence[0].quote,good);
 assert.equal(out.units[0].lessons[1].evidence.length,0);
});

test("recoverEvidence corroborates a one-domain lesson from a second domain",async()=>{
 const { recoverEvidence, lessonEvidence } = await import("../lib/pipeline.js");
 const t1="يتعلم الطالب في هذا الدرس ضرب الأعداد العشرية بخطوات واضحة ومثال محلول.";
 const t2="شرح مفصل لدرس ضرب الأعداد العشرية للصف الخامس مع تدريبات متنوعة ومحلولة.";
 const pages=[{url:"https://a.example/x",text:t1},{url:"https://b.example/y",text:t2}];
 const lesson={id:"l1",title:"ضرب الأعداد العشرية",evidence:[{source:1,quote:t1}]};
 const q2="شرح مفصل لدرس ضرب الأعداد العشرية للصف الخامس";
 const ask=async()=>({value:{lessons:[{id:"l1",evidence:[{source:2,quote:q2}]}]}});
 const out=await recoverEvidence({units:[{id:"u1",title:"x",lessons:[lesson]}],pages,ask});
 assert.equal(out.recovered,1);
 assert.equal(new Set(lessonEvidence(out.units[0].lessons[0],pages).map(e=>e.domain)).size,2);
});


/* ---------------- curriculum gate regression fixes ---------------- */

test("raw MAFC claims and SVS claim results both match their owning unit", () => {
  const unit = { id: "u2" };
  assert.equal(claimBelongsToUnit({ id: "u2:o1" }, unit), true);
  assert.equal(claimBelongsToUnit({ claimId: "u2:o1" }, unit), true);
  assert.equal(claimBelongsToUnit({ id: "u3:o1" }, unit), false);
  assert.deepEqual(
    claimsForUnits([{ id: "u1:o1" }, { id: "u2:o1" }, { id: "u3:o1" }], [unit]),
    [{ id: "u2:o1" }]
  );
});

test("MAFC fails closed when the pipeline supplies no claims", () => {
  const result = mafcGate({ claims: [], verifierSpecs: [
    { id: "a", model: "m1", systemPromptRoot: "strict", sourceRules: "pages" },
    { id: "b", model: "m2", systemPromptRoot: "independent", sourceRules: "domains" }
  ] });
  assert.equal(result.passed, false);
  assert.match(explainMafcRejection(result), /لا توجد ادعاءات أساسية/);
});

test("perspective quorum and PDS floor agree for three of four reviewers", () => {
  const reviews = [
    { status: "completed", summary: "مراجعة فعلية مكتملة لهذا المنهج." },
    { status: "completed", summary: "مراجعة فعلية مكتملة لهذا المنهج." },
    { status: "completed", summary: "مراجعة فعلية مكتملة لهذا المنهج." },
    { status: "unavailable", summary: "" }
  ];
  assert.equal(PERSPECTIVE_POLICY.quorum, 3);
  assert.equal(PERSPECTIVE_POLICY.minEngaged, 3);
  assert.equal(PERSPECTIVE_POLICY.pdsFloor, 0.75);
  assert.equal(pdsScore(reviews), 0.75);
});


test("core claims use validated verbatim lesson evidence, not generated objective text", () => {
  const quote = "يوضح الكتاب الرسمي خطوات حل المعادلة الخطية ذات المتغير الواحد باستخدام خواص المساواة.";
  const pages = [{ url: "https://studentbooks.moe.gov.eg/math.pdf", text: quote }];
  const units = [{
    id: "u1", title: "المعادلات الخطية",
    objectives: [{ id: "o1", text: "يحل الطالب المعادلات الخطية" }],
    lessons: [{ id: "l1", title: "حل المعادلات الخطية", evidence: [{ source: 1, quote }] }]
  }];
  const claims = buildClaimsFromUnits(units, pages);
  assert.equal(claims.length, 1);
  assert.equal(claims[0].evidence[0].retrievedSnippet, quote);
  assert.notEqual(claims[0].evidence[0].retrievedSnippet, claims[0].text);
});

test("SVS verifies the quoted excerpt before paraphrased claim wording", async () => {
  const quote = "يوضح الكتاب الرسمي خطوات حل المعادلة الخطية ذات المتغير الواحد باستخدام خواص المساواة.";
  const node = makeEvidenceNode({
    id: "e1", claimId: "u1:o1",
    identifier: "https://studentbooks.moe.gov.eg/math.pdf",
    sourceType: "official_ministry",
    retrievedSnippet: quote
  });
  const result = await verifyEvidenceNode(node, {
    claimText: "يحل الطالب المعادلات الخطية باستخدام العمليات الجبرية",
    fetcher: async () => ({ ok: true, text: `نص الكتاب: ${quote}` })
  });
  assert.equal(result.verificationStatus, "verified");
  assert.equal(result.confidence, 1, "official Ministry domain trust may raise the initial confidence to 1");
});


test("MAFC accepts a verbatim quote from one official Egyptian textbook", () => {
  const quote = "يوضح الكتاب الرسمي خطوات حل المعادلة الخطية ذات المتغير الواحد باستخدام خواص المساواة.";
  const url = "https://studentbooks.moe.gov.eg/math.pdf";
  const claim = {
    id: "u1:o1", text: "يحل الطالب المعادلات الخطية — وحدة المعادلات",
    isCore: true,
    evidence: [{ identifier: url, retrievedSnippet: quote }]
  };
  const judged = [...groundedJudgments({ claims: [claim], pages: [{ url, text: quote }] }).values()];
  const result = mafcGate({
    claims: judged,
    verifierSpecs: [
      { id: "grounded_strict", model: "deterministic-token-overlap", systemPromptRoot: "strict-grounding", sourceRules: "fetched-pages-only" },
      { id: "domain_independent", model: "deterministic-domain-graph", systemPromptRoot: "domain-independence", sourceRules: "registrable-domains" }
    ]
  });
  assert.equal(judged[0].judgments[0].verdict, 1);
  assert.equal(judged[0].judgments[1].verdict, 1);
  assert.equal(result.passed, true);
});


test("PDF extraction identifies sparse pages for OCR in mixed searchable/scanned books", () => {
  assert.equal(pdfPageNeedsOcr("غلاف الكتاب واسم المادة والصف"), true);
  assert.equal(pdfPageNeedsOcr("نص الكتاب الرسمي يشرح القواعد والأمثلة والتدريبات. ".repeat(12)), false);
});


test("page relevance rejects a different named subject even when the grade matches", () => {
  const arabicInteractivePage = "المحتوى التفاعلي الرسمي - اللغة العربية - الصف السادس الابتدائي - الفصل الدراسي الأول 2026/2027 الوحدة الأولى الدرس الأول قواعد نحوية";
  assert.equal(pageRelevance(arabicInteractivePage, "الرياضيات", "الصف السادس الابتدائي"), 0);
});

test("PDF quality check sends garbled text layers to OCR", () => {
  const garbled = "SWING | ———_ OO 8 ‏ف‎ الصف السادس الابتدائي 5 il SS 5 2 7 ae مسي الجن التلميث OLS 2 Ay".repeat(5);
  const readableArabic = "يشرح الكتاب الرسمي مفهوم الأعداد النسبية وطرق تمثيلها على خط الأعداد، ويعرض أمثلة وتدريبات تساعد الطالب على المقارنة والترتيب وحل المسائل.".repeat(5);
  assert.equal(pdfPageNeedsOcr(garbled), true);
  assert.equal(pdfPageNeedsOcr(readableArabic), false);
});


test("PDF metadata page count and form-feed page boundaries are parsed correctly", () => {
  assert.equal(parsePdfPageCount(["Title: textbook", "Pages: 124", "Page size: A4"].join(String.fromCharCode(10))), 124);
  assert.deepEqual(
    splitPdfTextPages(["cover text", "chapter one", "chapter two"].join(String.fromCharCode(12))),
    ["cover text", "chapter one", "chapter two"]
  );
});


test("OCR text wins over a longer but corrupted embedded PDF text layer", () => {
  const garbled = "SWING | ———_ OO 8 الصف السادس الابتدائي 5 il SS مسي الجن التلميث OLS".repeat(8);
  const readable = "يشرح الكتاب الرسمي مفهوم الأعداد النسبية وطرق تمثيلها على خط الأعداد، ويعرض أمثلة وتدريبات تساعد الطالب على المقارنة والترتيب وحل المسائل.".repeat(3);
  assert.ok(garbled.length > readable.length);
  assert.equal(pdfPageNeedsOcr(garbled), true);
  assert.equal(pdfPageNeedsOcr(readable), false);
  assert.equal(chooseBetterPdfPageText(garbled, readable), readable);
  assert.equal(chooseBetterPdfPageText(readable, garbled), readable);
});


test("official Azhar grade-six Nahw candidate is scoped to the Azhar track", () => {
  const candidates = officialCurriculumCandidates({
    subject: "النحو",
    grade: "الصف السادس الابتدائي",
    track: "azhar",
    year: 2026
  });
  assert.equal(candidates.length, 1);
  assert.equal(candidates[0].sourceKind, "official_azhar_curriculum_plan");
  assert.equal(candidates[0].official, true);
  assert.match(candidates[0].url, /^https:\/\/mtrl\.azhar\.gov\.eg\//);
  assert.equal(officialCurriculumCandidates({
    subject: "النحو",
    grade: "الصف السادس الابتدائي",
    track: "general",
    year: 2026
  }).length, 0);
});

test("OCR PDF relevance requires the requested subject and grade on the same page", () => {
  const title = "الخطة الرسمية الأزهرية 2026/2027 — النحو — الصف السادس الابتدائي";
  const gradeOnly = title + "\n[PDF page 1]\nالصف السادس الابتدائي — موضوعات المرحلة الابتدائية";
  const matchingPage = title + "\n[PDF page 1]\nالصف السادس الابتدائي — النحو — موضوعات المنهج";
  assert.equal(pageRelevance(gradeOnly, "النحو", "الصف السادس الابتدائي"), 0);
  assert.ok(pageRelevance(matchingPage, "النحو", "الصف السادس الابتدائي") >= 0.45);
});


test("official Azhar government host is accepted only for Azhar curriculum", () => {
  const url = "https://mtrl.azhar.gov.eg/education/curr-2026/plan.pdf";
  const text = "خطة توزيع مقررات قطاع المعاهد الأزهرية للصف السادس الابتدائي 2026/2027";
  assert.equal(isEgyptianCurriculumPage(text, url, "azhar"), true);
  assert.equal(isEgyptianCurriculumPage(text, url, "general"), false);
});

test("elfahrasIndexUrl builds lesson-index URLs only for known stage/grade/subject patterns", async () => {
 const { elfahrasIndexUrl } = await import("../lib/pipeline.js");
 assert.equal(elfahrasIndexUrl({subject:"الرياضيات",grade:"الصف الخامس الابتدائي"}),"https://elfahras.com/eg/5pr/math/lessons/");
 assert.equal(elfahrasIndexUrl({subject:"العلوم",grade:"الصف الأول الإعدادي"}),"https://elfahras.com/eg/1prep/science/lessons/");
 assert.equal(elfahrasIndexUrl({subject:"الرياضيات",grade:"الصف الخامس الابتدائي",track:"azhar"}),null);
 assert.equal(elfahrasIndexUrl({subject:"الرياضيات",grade:"الصف الخامس الإعدادي"}),null);
 assert.equal(elfahrasIndexUrl({subject:"الفلسفة",grade:"الصف الثالث الثانوي"}),null);
});
