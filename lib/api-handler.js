/**
 * Smart Tutor Cloud — single Vercel serverless API.
 *
 * Public routes (student):
 *   GET  /api/health                     — status + AI provider + storage mode
 *   GET  /api/subjects                   — list curricula (grade/subject/curriculum)
 *   GET  /api/subjects/:id               — full subject tree (units → lessons)
 *   GET  /api/subjects/:id/lessons/:lid  — one lesson
 *   POST /api/students                   — { name, grade, curriculum } → student
 *   GET  /api/students/:id/overview      — progress dashboard data
 *   POST /api/explain                    — { subjectId, lessonId, style, studentId } → explanation
 *   POST /api/reexplain                  — re-explain weak points differently
 *   POST /api/chat                       — interactive tutor (text), logs history
 *   POST /api/quiz                       — generate adaptive quiz
 *   POST /api/quiz/grade                 — grade answers → error analysis → mastery step
 *   GET  /api/students/:id/plan          — personal study plan
 *   GET  /api/agents                     — agent registry
 *   POST /api/curriculum/analyze         — curriculum analyzer agent on raw text
 *
 * Teacher/guardian routes (require ADMIN_SECRET via Bearer/?secret=/x-admin-secret):
 *   GET    /api/admin/students           — all students with levels
 *   GET    /api/admin/students/:id/report — full diagnostic report
 *   POST   /api/admin/tests              — create test/assignment for students
 *   GET    /api/admin/tests              — list tests
 *   POST   /api/admin/agents/run         — run an agent on demand
 *
 * Factory routes (standalone, ADMIN_SECRET protected):
 *   GET  /api/factory/kinds              — the six document types
 *   POST /api/factory/produce            — { kind, subjectId, lessonIds, ... }
 *   GET  /api/factory/outputs            — recent outputs
 */
import { approveDraft, rejectDraft } from "./draft-approval.js";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { AGENTS, MASTERY_THRESHOLD } from "./agents.js";
import { PIPELINE_AGENTS, CURRICULUM_REVIEW_AGENTS, CURRICULUM_REVISION_AGENT, VERIFICATION_POLICY, pipelineStatus, runCurriculumPipeline } from "./pipeline.js";
import { isAiEnabled, aiProvider } from "./ai.js";
import { runTeachingSession, TEACHING_AGENT_ROLES } from "./teaching-orchestrator.js";
import { proposeCurriculumMaintenance, approveMaintenanceProposal, rejectMaintenanceProposal } from "./curriculum-maintenance.js";
import { repoMode } from "./repository.js";
import {
  listSubjects,
  getSubject,
  getLesson,
  analyzeCurriculumText,
  saveCurriculum,
  isVerifiedCurriculum
} from "./curriculum.js";
import * as repo from "./repository.js";
import { getDatabaseUrl } from "./database.js";
import { loadCurriculaFromDb, listCurriculumVersions, listCurriculumReviews, listDrafts, getDraft } from "./curriculum-store.js";
import { setDbCurricula, dbCurriculaStale, curriculumStatusSnapshot } from "./curriculum.js";
import {
  tutorExplain,
  tutorReExplain,
  tutorChat,
  generateQuiz,
  assessLevel,
  gradeAttempt,
  analyzeErrors,
  buildStudyPlan,
  reviewContent,
  masteryNextStep
} from "./agents.js";
import {
  FACTORY_KINDS,
  produceWorksheet,
  produceExam,
  produceAnswerKey,
  produceExplanation,
  produceDrills,
  produceDiagnostic,
  enrichWithAi
} from "./factory.js";

/* ------------------------------ helpers ------------------------------ */

function safeCompare(a, b) {
  if (!a || !b) return false;
  const bufA = Buffer.from(String(a));
  const bufB = Buffer.from(String(b));
  if (bufA.length !== bufB.length) return false;
  return crypto.timingSafeEqual(bufA, bufB);
}

function extractAdminToken(req) {
  const auth = String(req.headers.authorization || "");
  if (!auth.startsWith("Bearer ")) return "";
  return auth.slice(7).trim();
}

function isAdmin(req) {
  // Production must never silently expose teacher/guardian endpoints.
  // Local development remains convenient when no secret is configured.
  const secret = process.env.ADMIN_SECRET || process.env.CRM_ADMIN_SECRET;
  const production = process.env.NODE_ENV === "production" || process.env.VERCEL === "1";
  if (!secret) return !production;
  return safeCompare(extractAdminToken(req), secret);
}

async function readBody(req) {
  if (req.body && typeof req.body === "object") return req.body;
  if (typeof req.body === "string") {
    const raw = req.body.trim();
    if (!raw) return {};
    try {
      return JSON.parse(raw);
    } catch {
      return Object.fromEntries(new URLSearchParams(raw));
    }
  }
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  const raw = Buffer.concat(chunks).toString("utf8").trim();
  if (!raw) return {};
  try {
    return JSON.parse(raw);
  } catch {
    return Object.fromEntries(new URLSearchParams(raw));
  }
}

function ok(res, data) {
  res.status(200).json({ ok: true, ...data });
}
function fail(res, code, message) {
  res.status(code).json({ ok: false, error: message });
}

/* ------------------------------ handler ------------------------------ */

export default async function handler(req, res) {
  const url = new URL(req.url, "http://localhost");
  // Vercel standalone functions do not support multi-segment catch-all API routes.
  // vercel.json rewrites /api/* to this handler with the original path in this query.
  const rewrittenPath = url.searchParams.get("__smart_tutor_route");
  const routePath = rewrittenPath
    ? `/api/${String(rewrittenPath).replace(/^\/+/, "")}`
    : url.pathname;
  const parts = routePath.replace(/^\/api\/?/, "").split("/").filter(Boolean);

  try {
    // curricula live in Neon (system of record); files are the fallback
    if (parts[0] !== "health" && getDatabaseUrl() && dbCurriculaStale()) {
      try {
        const fromDb = await loadCurriculaFromDb();
        if (fromDb) setDbCurricula(fromDb);
      } catch (e) {
        console.error("curricula DB load failed, using files:", e?.cause?.message || e?.message);
        setDbCurricula([]); // mark fresh so we do not retry on every request
      }
    }

    /* ---------- health ---------- */
    if (req.method === "GET" && parts[0] === "health") {
      return ok(res, {
        service: "smart-tutor-cloud",
        version: "1.0.0",
        time: new Date().toISOString(),
        ai: { enabled: isAiEnabled(), provider: aiProvider() },
        storage: repoMode(),
        curriculaSource: getDatabaseUrl() ? "neon+files" : "files",
        agents: AGENTS.length
      });
    }

    /* ---------- ClaimFinder official source directory ---------- */
    if (req.method === "GET" && parts[0] === "claimfinder" && parts[1] === "sources" && !parts[2]) {
      const sourcesPath = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "data", "claimfinder", "sources.json");
      try {
        const catalog = JSON.parse(fs.readFileSync(sourcesPath, "utf8"));
        res.setHeader?.("Cache-Control", "public, max-age=3600, stale-while-revalidate=86400");
        return ok(res, { catalog });
      } catch {
        return fail(res, 503, "دليل المصادر الرسمية غير متاح حالياً");
      }
    }

    /* ---------- agents registry ---------- */
    if (req.method === "GET" && parts[0] === "agents") {
      return ok(res, { agents: AGENTS, teachingAgents: TEACHING_AGENT_ROLES, masteryThreshold: MASTERY_THRESHOLD });
    }

    /* ---------- curriculum map (tracks × grades × subjects) ---------- */
    if (req.method === "GET" && parts[0] === "curriculum" && parts[1] === "map") {
      const mapPath = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "data", "curriculum-map.json");
      let map = null;
      try {
        map = JSON.parse(fs.readFileSync(mapPath, "utf8"));
      } catch {
        return fail(res, 500, "تعذر تحميل خريطة المناهج");
      }
      // annotate each subject with availability (ready = curriculum file exists)
      const available = new Set(listSubjects()
        .filter((s) => isVerifiedCurriculum(getSubject(s.id)))
        .map((s) => s.id));
      for (const track of map.tracks || []) {
        for (const [gradeKey, subjects] of Object.entries(track.grades || {})) {
          track.grades[gradeKey] = subjects.map((subj) => {
            const subjectId = `${subj}-${gradeKey}-${track.id}`;
            const altId = `${subj}-${gradeKey}-${track.curriculum}`;
            return {
              key: subj,
              name: map.subjects[subj] || subj,
              subjectId,
              ready: available.has(subjectId) || available.has(altId)
            };
          });
        }
      }
      return ok(res, { map });
    }

    /* ---------- curriculum pipeline (the critical collection stage) ---------- */
    if (req.method === "GET" && parts[0] === "pipeline" && parts[1] === "versions" && parts[2]) {
      if (!isAdmin(req)) return fail(res, 401, "غير مصرح");
      const versions = await listCurriculumVersions(parts[2], req.query?.limit || 20);
      if (versions === null) return fail(res, 503, "قاعدة البيانات غير متاحة");
      return ok(res, { subjectId: parts[2], versions });
    }

    if (req.method === "GET" && parts[0] === "pipeline" && parts[1] === "reviews" && parts[2]) {
      if (!isAdmin(req)) return fail(res, 401, "غير مصرح");
      const reviews = await listCurriculumReviews(parts[2]);
      if (reviews === null) return fail(res, 503, "قاعدة البيانات غير متاحة");
      return ok(res, { runId: parts[2], reviews });
    }

    if (req.method === "GET" && parts[0] === "pipeline" && parts[1] === "status") {
      const status = pipelineStatus();
      let stored = null;
      try {
        stored = await loadCurriculaFromDb();
        status.databaseBacked = stored !== null;
      } catch (error) {
        status.databaseBacked = false;
        status.databaseError = String(error?.message || error);
      }

      // An empty database result is not a usable curriculum catalog. Keep the
      // bundled seed curricula visible until at least one DB curriculum exists.
      const snapshot = curriculumStatusSnapshot(stored);
      status.curriculaSource = snapshot.source;
      status.curricula = snapshot.curricula;
      return ok(res, status);
    }

    if (req.method === "GET" && parts[0] === "pipeline" && parts[1] === "agents") {
      return ok(res, { agents: PIPELINE_AGENTS, reviewerAgents: CURRICULUM_REVIEW_AGENTS, revisionAgent: CURRICULUM_REVISION_AGENT, policy: VERIFICATION_POLICY });
    }

    if (req.method === "POST" && parts[0] === "pipeline" && parts[1] === "run") {
      if (!isAdmin(req)) return fail(res, 401, "غير مصرح — تحقق من ADMIN_SECRET");
      const body = await readBody(req);
      const subject = String(body.subject || "").trim();
      const grade = String(body.grade || "").trim();
      if (!subject || !grade || !String(body.subjectId || "").trim()) return fail(res, 400, "subject و grade و subjectId مطلوبة لحفظ المنهج في قاعدة البيانات");
      const result = await runCurriculumPipeline({
        subject,
        grade,
        track: body.track === "azhar" ? "azhar" : "general",
        subjectId: body.subjectId || null,
        maxPages: Math.min(Number(body.maxPages) || 6, 10)
      });
      return ok(res, result);
    }

    /* ---------- curriculum ---------- */
    if (req.method === "GET" && parts[0] === "subjects") {
      if (!parts[1]) return ok(res, { subjects: listSubjects() });
      const subject = getSubject(parts[1]);
      if (!subject) return fail(res, 404, "المادة غير موجودة");
      if (parts[2] === "lessons" && parts[3]) {
        const lesson = getLesson(parts[1], parts[3]);
        if (!lesson) return fail(res, 404, "الدرس غير موجود");
        return ok(res, { lesson });
      }
      return ok(res, { subject });
    }

    if (req.method === "POST" && parts[0] === "curriculum" && parts[1] === "analyze") {
      const body = await readBody(req);
      if (!body.text || String(body.text).trim().length < 40) {
        return fail(res, 400, "أرسل نص المادة الدراسية (40 حرفاً على الأقل)");
      }
      const analysis = await analyzeCurriculumText(body.text, {
        grade: body.grade,
        subject: body.subject,
        curriculum: body.curriculum
      });
      if (!analysis) {
        return fail(res, 503, "تحليل المنهج يحتاج مفتاح ذكاء اصطناعي (GEMINI_API_KEY أو ZAI_API_KEY)");
      }
      if (analysis.units?.length && body.subjectId) {
        const subject = {
          id: body.subjectId,
          name: analysis.title || body.subject || "مادة جديدة",
          grade: body.grade || "general",
          curriculum: body.curriculum || "national",
          description: `تم توليده بواسطة وكيل محلل المناهج في ${new Date().toLocaleDateString("ar")}`,
          units: analysis.units.map((u, ui) => ({
            id: u.id || `u${ui + 1}`,
            title: u.title,
            lessons: (u.lessons || []).map((l, li) => ({
              id: l.id || `l${ui + 1}-${li + 1}`,
              title: l.title,
              summary: l.summary || "",
              content: l.content || "",
              skills: l.skills || [],
              prerequisites: l.prerequisites || [],
              questions: []
            }))
          }))
        };
        try {
          saveCurriculum(subject);
          return ok(res, { analysis, saved: subject.id });
        } catch {
          return ok(res, { analysis, saved: false });
        }
      }
      return ok(res, { analysis, saved: false });
    }

    /* ---------- students ---------- */
    if (req.method === "POST" && parts[0] === "students") {
      const body = await readBody(req);
      const name = String(body.name || "").trim();
      if (!name) return fail(res, 400, "اسم الطالب مطلوب");
      const student = await repo.createStudent({
        name,
        grade: String(body.grade || "grade6"),
        curriculum: String(body.curriculum || "national")
      });
      return ok(res, { student });
    }

    if (req.method === "GET" && parts[0] === "students" && parts[1] && parts[2] === "overview") {
      const student = await repo.getStudent(parts[1]);
      if (!student) return fail(res, 404, "الطالب غير موجود");
      const [mastery, attempts] = await Promise.all([
        repo.listMastery(parts[1]),
        repo.listAttempts(parts[1], 20)
      ]);
      return ok(res, {
        student,
        mastery: mastery.map((m) => ({ ...m, ...repo.splitLessonKey(m.lesson_id) })),
        recentAttempts: attempts.map((a) => ({
          id: a.id,
          subjectId: repo.splitLessonKey(a.lesson_id).subject_id,
          lessonId: repo.splitLessonKey(a.lesson_id).lesson_id,
          score: Number(a.score_pct),
          finishedAt: a.finished_at,
          weakSkills: a.weak_skills
        }))
      });
    }

    /* ---------- coordinated adaptive teaching session ---------- */
    if (req.method === "POST" && parts[0] === "teaching" && parts[1] === "session") {
      const body = await readBody(req);
      if (!body.studentId || !body.subjectId) {
        return fail(res, 400, "studentId و subjectId مطلوبان");
      }
      const result = await runTeachingSession({
        studentId: body.studentId,
        subjectId: body.subjectId,
        lessonId: body.lessonId || null,
        style: body.style || "simple",
        questionCount: Math.min(Math.max(Number(body.questionCount) || 5, 1), 10)
      });
      return ok(res, result);
    }

    /* ---------- tutor: explain / re-explain / chat ---------- */
    if (req.method === "POST" && parts[0] === "explain") {
      const body = await readBody(req);
      if (!body.subjectId || !body.lessonId) return fail(res, 400, "subjectId و lessonId مطلوبان");
      const studentLevel =
        body.studentId
          ? (await repo.getMastery(body.studentId, body.lessonId, body.subjectId))?.level || 1
          : Number(body.level) || 1;
      const result = await tutorExplain({
        subjectId: body.subjectId,
        lessonId: body.lessonId,
        style: body.style || "simple",
        studentLevel
      });
      return ok(res, result);
    }

    if (req.method === "POST" && parts[0] === "reexplain") {
      const body = await readBody(req);
      if (!body.subjectId || !body.lessonId) return fail(res, 400, "subjectId و lessonId مطلوبان");
      const studentLevel = body.studentId
        ? (await repo.getMastery(body.studentId, body.lessonId, body.subjectId))?.level || 1
        : Number(body.level) || 1;
      const result = await tutorReExplain({
        subjectId: body.subjectId,
        lessonId: body.lessonId,
        studentLevel,
        wrongSkills: body.weakSkills || [],
        missContext: body.missContext || ""
      });
      return ok(res, result);
    }

    if (req.method === "POST" && parts[0] === "chat") {
      const body = await readBody(req);
      const message = String(body.message || "").trim();
      if (!message) return fail(res, 400, "الرسالة مطلوبة");
      if (!body.studentId) return fail(res, 400, "studentId مطلوب");
      const history = body.history || (await repo.listChat(body.studentId, 8));
      const result = await tutorChat({
        subjectId: body.subjectId,
        lessonId: body.lessonId,
        message,
        history
      });
      await repo.saveChatMessage({
        student_id: body.studentId,
        lesson_id: repo.lessonKey(body.subjectId, body.lessonId),
        role: "user",
        content: message
      });
      await repo.saveChatMessage({
        student_id: body.studentId,
        lesson_id: repo.lessonKey(body.subjectId, body.lessonId),
        role: "tutor",
        content: result.reply
      });
      return ok(res, result);
    }

    /* ---------- quiz generation + grading (mastery loop) ---------- */
    if (req.method === "POST" && parts[0] === "quiz" && !parts[1]) {
      const body = await readBody(req);
      if (!body.subjectId || !body.lessonId) return fail(res, 400, "subjectId و lessonId مطلوبان");

      let difficulty = body.difficulty;
      if (body.studentId && !difficulty) {
        const assessed = await assessLevel({ studentId: body.studentId, subjectId: body.subjectId });
        difficulty = body.useLessonMastery
          ? (await repo.getMastery(body.studentId, body.lessonId, body.subjectId))?.level || assessed.level
          : assessed.level;
      }
      const quiz = await generateQuiz({
        subjectId: body.subjectId,
        lessonId: body.lessonId,
        difficulty: difficulty || 1,
        count: Math.min(Math.max(Number(body.count) || 5, 1), 20),
        focusSkills: body.focusSkills || []
      });
      // persist the quiz as a test; answer key stays server-side
      const testId = crypto.randomUUID();
      await repo.saveTest({
        id: testId,
        subjectId: body.subjectId,
        title: `تدريب — ${quiz.lessonTitle}`,
        lessonIds: [body.lessonId],
        difficulty: difficulty || 1,
        questionCount: quiz.questions.length,
        questions: quiz.questions,
        answerKey: quiz.answerKey,
        isAssignment: false
      });
      const { answerKey, ...clientQuiz } = quiz;
      return ok(res, { testId, ...clientQuiz });
    }

    if (req.method === "POST" && parts[0] === "quiz" && parts[1] === "grade") {
      const body = await readBody(req);
      if (!body.testId || !body.studentId) return fail(res, 400, "testId و studentId مطلوبان");
      const test = await repo.getTest(body.testId);
      if (!test) return fail(res, 404, "الاختبار غير موجود");

      const answerRows = test.answer_key || test.answerKey || [];
      const questions = (test.questions || []).map((q) => {
        const key = answerRows.find((r) => r.qid === q.id);
        return { ...q, answer: key?.answer, explanation: key?.explanation, skill: key?.skill || q.skill };
      });

      const graded = await gradeAttempt({
        questions,
        answers: body.answers || {},
        studentId: body.studentId,
        lessonId: (test.lesson_ids || test.lessonIds || [])[0] || null
      });

      const lessonId = graded.lessonId;
      const analysis = await analyzeErrors({
        subjectId: test.subject_id,
        lessonId,
        perQuestion: graded.perQuestion,
        questions
      });

      const step = lessonId
        ? await masteryNextStep({
            studentId: body.studentId,
            subjectId: test.subject_id,
            lessonId,
            scorePct: graded.scorePct,
            weakSkills: analysis.weakSkills
          })
        : null;

      await repo.saveAttempt({
        id: crypto.randomUUID(),
        test_id: test.id,
        student_id: body.studentId,
        lesson_id: repo.lessonKey(test.subject_id || test.subjectId, lessonId),
        answers: body.answers || {},
        score_pct: graded.scorePct,
        per_question: graded.perQuestion,
        weak_skills: analysis.weakSkills,
        duration_seconds: body.durationSeconds || null
      });

      return ok(res, {
        scorePct: graded.scorePct,
        correct: graded.correct,
        total: graded.total,
        perQuestion: graded.perQuestion,
        errorAnalysis: analysis,
        nextStep: step
      });
    }

    /* ---------- study plan ---------- */
    if (req.method === "GET" && parts[0] === "students" && parts[1] && parts[2] === "plan") {
      if (!parts[3]) {
        return fail(res, 400, "أضف معرف المادة: /api/students/:id/plan/:subjectId");
      }
      const plan = await buildStudyPlan({ studentId: parts[1], subjectId: parts[3] });
      await repo.savePlan(parts[1], plan.plan);
      return ok(res, plan);
    }

    /* ---------- unpublished curriculum drafts (admin only; never shown to students) ---------- */
    if (req.method === "GET" && parts[0] === "admin" && parts[1] === "drafts") {
      if (!isAdmin(req)) return fail(res, 401, "غير مصرح — أضف ADMIN_SECRET");
      if (!getDatabaseUrl()) return ok(res, { drafts: [], note: "لا توجد قاعدة بيانات" });
      if (!parts[2]) return ok(res, { drafts: await listDrafts() });
      const draft = await getDraft(decodeURIComponent(parts[2]));
      return draft ? ok(res, { draft }) : fail(res, 404, "المسودة غير موجودة");
    }

    if (req.method === "POST" && parts[0] === "admin" && parts[1] === "drafts" && parts[2] && (parts[3] === "approve" || parts[3] === "reject")) {
      if (!isAdmin(req)) return fail(res, 401, "غير مصرح — أضف ADMIN_SECRET");
      if (!getDatabaseUrl()) return fail(res, 503, "لا توجد قاعدة بيانات");
      const id = decodeURIComponent(parts[2]);
      const body = await readBody(req);
      if (parts[3] === "reject") { await rejectDraft(id); return ok(res, { rejected: id }); }
      if (body.confirm !== true) return fail(res, 400, "أضف confirm:true لتأكيد النشر للطلاب");
      const out = await approveDraft(id, { note: body.note });
      if (!out.ok) return res.status(out.status).json({ ok: false, error: out.error, problems: out.problems || [] });
      return ok(res, { published: out.published });
    }

    /* ---------- factory (standalone) ---------- */
    if (req.method === "GET" && parts[0] === "factory" && parts[1] === "kinds") {
      return ok(res, { kinds: FACTORY_KINDS });
    }

    if (req.method === "POST" && parts[0] === "factory" && parts[1] === "produce") {
      if (!isAdmin(req)) return fail(res, 401, "غير مصرح — أضف ADMIN_SECRET");
      const body = await readBody(req);
      const kind = String(body.kind || "");
      const subjectId = body.subjectId;
      if (!subjectId && kind !== "diagnostic") return fail(res, 400, "subjectId مطلوب");

      let doc;
      const lessonId = body.lessonId || (Array.isArray(body.lessonIds) ? body.lessonIds[0] : null);
      if (kind === "worksheet") {
        doc = await produceWorksheet({ subjectId, lessonIds: body.lessonIds || [], count: body.count || 8, title: body.title });
      } else if (kind === "exam") {
        const produced = await produceExam({
          subjectId,
          lessonIds: body.lessonIds || [],
          count: body.count || 10,
          difficulty: body.difficulty || null,
          title: body.title
        });
        doc = produced.doc;
        const key = await produceAnswerKey({ questions: produced.answerQuestions, title: `${doc.title} — نموذج الإجابة` });
        return ok(res, { document: doc, answerKey: key });
      } else if (kind === "answer_key") {
        if (!Array.isArray(body.questions) || !body.questions.length) {
          return fail(res, 400, "أرسل أسئلة الاختبار في questions");
        }
        doc = await produceAnswerKey({ questions: body.questions, title: body.title });
      } else if (kind === "explanation") {
        if (!lessonId) return fail(res, 400, "lessonId مطلوب");
        doc = await produceExplanation({ subjectId, lessonId, style: body.style || "simple", title: body.title });
      } else if (kind === "drills") {
        if (!lessonId) return fail(res, 400, "lessonId مطلوب");
        doc = await produceDrills({ subjectId, lessonId, count: body.count || 9, title: body.title });
      } else if (kind === "diagnostic") {
        if (!body.studentId) return fail(res, 400, "studentId مطلوب");
        doc = await produceDiagnostic({ studentId: body.studentId, subjectId, title: body.title });
        await repo.saveFactoryOutput({
          kind: "diagnostic",
          subject_id: subjectId || null,
          lesson_ids: [],
          spec: { studentId: body.studentId },
          document: doc
        });
      } else {
        return fail(res, 400, "نوع غير معروف. الأنواع: worksheet, exam, answer_key, explanation, drills, diagnostic");
      }

      if (body.enrich) doc = await enrichWithAi(doc);
      return ok(res, { document: doc });
    }

    if (req.method === "GET" && parts[0] === "factory" && parts[1] === "outputs") {
      res.setHeader("Cache-Control", "no-store");
      if (!isAdmin(req)) return fail(res, 401, "غير مصرح — أضف ADMIN_SECRET");
      const kind = url.searchParams.get("kind") || null;
      const outputs = await repo.listFactoryOutputs(kind, 30);
      return ok(res, { outputs });
    }

    /* ---------- admin (teacher / guardian) ---------- */
    if (parts[0] === "admin") {
      res.setHeader("Cache-Control", "no-store");
      if (!isAdmin(req)) return fail(res, 401, "غير مصرح — تحقق من ADMIN_SECRET");

      if (req.method === "POST" && parts[1] === "curriculum" && parts[2] === "maintenance" && parts[3] === "propose") {
        const body = await readBody(req);
        if (!body.subjectId) return fail(res, 400, "subjectId مطلوب");
        const proposal = await proposeCurriculumMaintenance({ subjectId: body.subjectId });
        return ok(res, proposal);
      }

      if (req.method === "POST" && parts[1] === "curriculum" && parts[2] === "maintenance" && parts[4] === "approve") {
        const body = await readBody(req);
        const result = await approveMaintenanceProposal({
          proposalId: parts[3],
          reviewerNotes: body.reviewerNotes || ""
        });
        return ok(res, result);
      }

      if (req.method === "POST" && parts[1] === "curriculum" && parts[2] === "maintenance" && parts[4] === "reject") {
        const body = await readBody(req);
        const result = await rejectMaintenanceProposal({
          proposalId: parts[3],
          reviewerNotes: body.reviewerNotes || ""
        });
        return ok(res, result);
      }

      if (req.method === "GET" && parts[1] === "students" && parts[2] && parts[3] === "report") {
        const student = await repo.getStudent(parts[2]);
        if (!student) return fail(res, 404, "الطالب غير موجود");
        const subjectId = url.searchParams.get("subjectId");
        if (!subjectId) return fail(res, 400, "حدد subjectId");
        const doc = await produceDiagnostic({ studentId: parts[2], subjectId });
        return ok(res, { student, report: doc });
      }

      if (req.method === "GET" && parts[1] === "students") {
        const students = await repo.listStudents();
        const withLevels = [];
        for (const s of students) {
          const mastery = await repo.listMastery(s.id);
          const attempts = await repo.listAttempts(s.id, 5);
          const scores = attempts.map((a) => Number(a.score_pct) || 0);
          withLevels.push({
            ...s,
            masteredLessons: mastery.filter((m) => m.mastered_at).length,
            lessonsInProgress: mastery.filter((m) => !m.mastered_at && m.attempts > 0).length,
            lastScore: scores[0] ?? null,
            avgScore: scores.length ? Math.round(scores.reduce((a, b) => a + b, 0) / scores.length) : null,
            lastActivity: attempts[0]?.finished_at || null
          });
        }
        return ok(res, { students: withLevels });
      }

      if (req.method === "POST" && parts[1] === "tests") {
        const body = await readBody(req);
        if (!body.subjectId || !Array.isArray(body.lessonIds) || !body.lessonIds.length) {
          return fail(res, 400, "subjectId و lessonIds مطلوبان");
        }
        const produced = await produceExam({
          subjectId: body.subjectId,
          lessonIds: body.lessonIds,
          count: Math.min(Math.max(Number(body.count) || 10, 1), 30),
          difficulty: body.difficulty || null,
          title: body.title
        });
        const testId = crypto.randomUUID();
        await repo.saveTest({
          id: testId,
          subjectId: body.subjectId,
          title: produced.doc.title,
          lessonIds: body.lessonIds,
          difficulty: body.difficulty || 2,
          questionCount: produced.answerQuestions.length,
          questions: produced.answerQuestions.map((q) => ({
            id: q.id,
            kind: q.kind,
            difficulty: q.difficulty,
            prompt: q.prompt,
            options: q.options || [],
            skill: q.skill || null
          })),
          answerKey: produced.answerQuestions.map((q) => ({
            qid: q.id,
            answer: q.answer ?? q.correct,
            explanation: q.explanation || "",
            skill: q.skill || null
          })),
          isAssignment: Boolean(body.isAssignment),
          assignedTo: body.assignedTo || []
        });
        return ok(res, { testId, document: produced.doc });
      }

      if (req.method === "GET" && parts[1] === "tests") {
        const tests = await repo.listTests(50);
        return ok(res, { tests });
      }

      if (req.method === "GET" && parts[1] === "tests" && parts[2] && parts[3] === "attempt") {
        const test = await repo.getTest(parts[2]);
        if (!test) return fail(res, 404, "الاختبار غير موجود");
        return ok(res, {
          test: {
            id: test.id,
            title: test.title,
            questions: test.questions,
            isAssignment: test.is_assignment ?? test.isAssignment,
            assignedTo: test.assigned_to ?? test.assignedTo
          }
        });
      }

      if (req.method === "POST" && parts[1] === "agents" && parts[2] === "run") {
        const body = await readBody(req);
        const agentId = String(body.agent || "");
        const map = {
          tutor: () => tutorExplain(body),
          question_generator: () => generateQuiz(body),
          level_assessor: () => assessLevel(body),
          study_planner: () => buildStudyPlan(body),
          reviewer: () => reviewContent(body),
          curriculum_analyzer: () => analyzeCurriculumText(body.text, body)
        };
        if (!map[agentId]) return fail(res, 400, `وكيل غير معروف. المتاح: ${Object.keys(map).join(", ")}`);
        const output = await map[agentId]();
        return ok(res, { agent: agentId, output });
      }

      if (req.method === "GET" && parts[1] === "runs") {
        return ok(res, { runs: repo.listAgentRunsMemory() });
      }
    }

    return fail(res, 404, "المسار غير موجود");
  } catch (error) {
    return fail(res, 500, String(error?.message || "خطأ داخلي"));
  }
}

