/**
 * Educational Content Factory (مصنع المحتوى التعليمي) — standalone module.
 * Produces six document types from any curriculum loaded in the system:
 *   worksheet    أوراق العمل
 *   exam         الاختبارات
 *   answer_key   نماذج الإجابة
 *   explanation  الشروحات
 *   drills       التدريبات المتدرجة
 *   diagnostic   التقارير التشخيصية
 *
 * Documents are plain JSON (title + sections of items) so they can be
 * rendered by the factory UI, printed, or exported.
 */
import { getSubject, getLesson, allLessons, lessonQuestions } from "./curriculum.js";
import { generateQuiz, tutorExplain, analyzeErrors } from "./agents.js";
import { listAttempts, listMastery, saveFactoryOutput } from "./repository.js";
import { aiJson, isAiEnabled } from "./ai.js";

function shuffle(arr) {
  const a = [...arr];
  for (let i = a.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

function pickDifficultySpread(count) {
  // graded spread: mostly level 1, then 2, then 3
  const spread = [];
  const plan = [Math.ceil(count * 0.5), Math.ceil(count * 0.3), Math.ceil(count * 0.2)];
  const levels = [1, 2, 3];
  let i = 0;
  while (spread.length < count) {
    const level = levels[i % 3];
    const take = Math.min(plan[i % 3], count - spread.length);
    for (let k = 0; k < take; k += 1) spread.push(level);
    i += 1;
    if (i > 8) break;
  }
  return spread.slice(0, count);
}

async function collectQuestions(subjectId, lessonIds, { difficulty = null, count = 10, graded = false } = {}) {
  const out = [];
  const seenPrompts = new Set();
  for (const lessonId of lessonIds) {
    const lesson = getLesson(subjectId, lessonId);
    if (!lesson) continue;
    let pool = lessonQuestions(subjectId, lessonId, difficulty ? { difficulty } : {});
    if (graded) {
      const spread = pickDifficultySpread(count);
      for (const lvl of [...new Set(spread)]) {
        pool = pool.concat(lessonQuestions(subjectId, lessonId, { difficulty: lvl }));
      }
    }
    for (const q of shuffle(pool)) {
      if (out.length >= count) break;
      // skip duplicate prompts (same question may appear at different levels)
      if (seenPrompts.has(q.prompt)) continue;
      seenPrompts.add(q.prompt);
      out.push({ ...q, lessonTitle: lesson.title });
    }
  }
  return out;
}

/* ------------------------------------------------------------------ */

export async function produceWorksheet({ subjectId, lessonIds, count = 8, title, createdBy = null }) {
  const subject = getSubject(subjectId);
  if (!subject) throw new Error("المادة غير موجودة");
  const questions = await collectQuestions(subjectId, lessonIds, { count, graded: true });
  if (!questions.length) throw new Error("لا توجد أسئلة كافية لإنشاء ورقة العمل");

  const doc = {
    kind: "worksheet",
    title: title || `ورقة عمل — ${subject.name}`,
    subject: subject.name,
    lessons: questions.map((q) => q.lessonTitle),
    instructions: "أجب عن الأسئلة التالية. اكتب الحل خطوة بخطوة عند الحاجة.",
    sections: [
      {
        title: "الأسئلة",
        items: questions.map((q, i) => ({
          n: i + 1,
          prompt: q.prompt,
          options: q.options || [],
          kind: q.kind,
          difficulty: q.difficulty,
          space: q.kind === "short" ? "......................." : null
        }))
      }
    ]
  };
  await saveFactoryOutput({
    kind: "worksheet",
    subject_id: subjectId,
    lesson_ids: lessonIds,
    spec: { count, title },
    document: doc,
    created_by: createdBy
  });
  return doc;
}

export async function produceExam({ subjectId, lessonIds, count = 10, difficulty = null, title, createdBy = null, save = true }) {
  const subject = getSubject(subjectId);
  if (!subject) throw new Error("المادة غير موجودة");
  const questions = await collectQuestions(subjectId, lessonIds, { count, difficulty, graded: !difficulty });
  if (!questions.length) throw new Error("لا توجد أسئلة كافية لإنشاء الاختبار");

  const doc = {
    kind: "exam",
    title: title || `اختبار — ${subject.name}`,
    subject: subject.name,
    lessons: [...new Set(questions.map((q) => q.lessonTitle))],
    totalPoints: questions.length,
    duration: Math.max(10, questions.length * 2),
    sections: [
      {
        title: "الجزء الأول: اختيار من متعدد",
        items: questions.filter((q) => q.kind === "mcq").map((q, i) => ({
          n: i + 1,
          prompt: q.prompt,
          options: q.options,
          points: 1
        }))
      },
      {
        title: "الجزء الثاني: صح أو خطأ",
        items: questions.filter((q) => q.kind === "truefalse").map((q, i) => ({
          n: i + 1,
          prompt: q.prompt,
          options: ["صح", "خطأ"],
          points: 1
        }))
      },
      {
        title: "الجزء الثالث: أجب بإيجاز",
        items: questions.filter((q) => q.kind === "short").map((q, i) => ({
          n: i + 1,
          prompt: q.prompt,
          points: 2
        }))
      }
    ].filter((s) => s.items.length)
  };
  if (save) {
    await saveFactoryOutput({
      kind: "exam",
      subject_id: subjectId,
      lesson_ids: lessonIds,
      spec: { count, difficulty, title },
      document: doc,
      created_by: createdBy
    });
  }
  return { doc, answerQuestions: questions };
}

export async function produceAnswerKey({ questions, title }) {
  return {
    kind: "answer_key",
    title: title || "نموذج الإجابة",
    items: questions.map((q, i) => ({
      n: i + 1,
      answer: q.answer ?? q.correct,
      explanation: q.explanation || "",
      skill: q.skill || null,
      difficulty: q.difficulty
    }))
  };
}

export async function produceExplanation({ subjectId, lessonId, style = "simple", title, createdBy = null }) {
  const result = await tutorExplain({ subjectId, lessonId, style });
  const doc = {
    kind: "explanation",
    title: title || `شرح: ${result.lesson}`,
    source: result.source,
    style,
    body: result.explanation
  };
  await saveFactoryOutput({
    kind: "explanation",
    subject_id: subjectId,
    lesson_ids: [lessonId],
    spec: { style },
    document: doc,
    created_by: createdBy
  });
  return doc;
}

export async function produceDrills({ subjectId, lessonId, count = 9, title, createdBy = null }) {
  const subject = getSubject(subjectId);
  const lesson = getLesson(subjectId, lessonId);
  if (!lesson) throw new Error("الدرس غير موجود");

  const sections = [];
  for (const level of [1, 2, 3]) {
    const quiz = await generateQuiz({ subjectId, lessonId, difficulty: level, count: Math.ceil(count / 3) });
    sections.push({
      title: level === 1 ? "المستوى الأول: الأساسيات" : level === 2 ? "المستوى الثاني: تطبيق" : "المستوى الثالث: تحدٍّ",
      difficulty: level,
      items: quiz.questions.map((q, i) => ({
        n: i + 1,
        prompt: q.prompt,
        options: q.options || [],
        kind: q.kind,
        skill: q.skill
      }))
    });
  }
  const doc = {
    kind: "drills",
    title: title || `تدريبات متدرجة — ${lesson.title}`,
    subject: subject?.name,
    lesson: lesson.title,
    sections
  };
  await saveFactoryOutput({
    kind: "drills",
    subject_id: subjectId,
    lesson_ids: [lessonId],
    spec: { count },
    document: doc,
    created_by: createdBy
  });
  return doc;
}

export async function produceDiagnostic({ studentId, subjectId, title }) {
  const [mastery, attempts] = await Promise.all([listMastery(studentId), listAttempts(studentId, 100)]);
  const lessons = allLessons(subjectId);
  const byLesson = new Map(lessons.map((l) => [l.id, l]));

  const allPerQuestion = attempts.flatMap((a) => a.per_question || []);
  const analyzed = await analyzeErrors({
    subjectId,
    lessonId: null,
    perQuestion: allPerQuestion,
    questions: []
  });

  const perLesson = lessons.map((l) => {
    const m = mastery.find((x) => x.lesson_id === l.id);
    const la = attempts.filter((a) => a.lesson_id === l.id);
    const scores = la.map((a) => Number(a.score_pct) || 0);
    return {
      lessonId: l.id,
      lessonTitle: l.title,
      unitTitle: l.unitTitle,
      status: m?.mastered_at ? "متقن" : scores.length ? (scores.every((s) => s >= 80) ? "قريب من الإتقان" : "يحتاج دعماً") : "لم يبدأ",
      bestScore: scores.length ? Math.max(...scores) : null,
      attempts: la.length,
      level: m?.level || 1,
      weakSkills: [...new Set(la.flatMap((a) => a.weak_skills || []))]
    };
  });

  const masteredCount = perLesson.filter((p) => p.status === "متقن").length;
  const scores = attempts.map((a) => Number(a.score_pct) || 0);
  const avg = scores.length ? scores.reduce((s, v) => s + v, 0) / scores.length : 0;

  const doc = {
    kind: "diagnostic",
    title: title || "تقرير تشخيصي لمستوى الطالب",
    studentId,
    subjectId,
    generatedAt: new Date().toISOString(),
    overview: {
      lessonsTotal: lessons.length,
      lessonsMastered: masteredCount,
      lessonsInProgress: perLesson.filter((p) => p.attempts > 0 && p.status !== "متقن").length,
      lessonsNotStarted: perLesson.filter((p) => p.status === "لم يبدأ").length,
      averageScore: Math.round(avg),
      totalAttempts: attempts.length
    },
    strengths: perLesson.filter((p) => p.bestScore != null && p.bestScore >= 85).map((p) => p.lessonTitle),
    weaknesses: perLesson.filter((p) => p.weakSkills.length || (p.bestScore != null && p.bestScore < 60)).map((p) => ({
      lesson: p.lessonTitle,
      weakSkills: p.weakSkills,
      bestScore: p.bestScore
    })),
    errorProfile: analyzed.hasErrors
      ? { summary: analyzed.summary, byType: groupErrors(analyzed.errors) }
      : { summary: "لا توجد أخطاء مسجلة بعد.", byType: {} },
    perLesson,
    recommendation: buildRecommendation(perLesson)
  };
  return doc;
}

function groupErrors(errors) {
  const byType = {};
  for (const e of errors) {
    byType[e.errorLabel] = (byType[e.errorLabel] || 0) + 1;
  }
  return byType;
}

function buildRecommendation(perLesson) {
  const needsRestudy = perLesson.filter((p) => p.status === "يحتاج دعماً");
  const notStarted = perLesson.filter((p) => p.status === "لم يبدأ");
  const parts = [];
  if (needsRestudy.length) {
    parts.push(`إعادة تدريس: ${needsRestudy.map((p) => p.lessonTitle).join("، ")}.`);
  }
  if (notStarted.length) {
    parts.push(`لم يبدأ بعد: ${notStarted.map((p) => p.lessonTitle).join("، ")}.`);
  }
  if (!parts.length) parts.push("أداء متوازن — يوصى بمواصلة التدريبات المتدرجة ورفع مستوى الصعوبة.");
  return parts.join(" ");
}

/** AI-enriched variant of any document (optional, when a key is configured). */
export async function enrichWithAi(doc) {
  if (!isAiEnabled()) return { ...doc, aiEnriched: false };
  const ai = await aiJson(
    "أنت خبير محتوى تعليمي عربي. حسّن الوثيقة: عنوان أوضح، تعليمات أدق، وملاحظة للمدرس.",
    `الوثيقة: ${JSON.stringify(doc).slice(0, 8000)}\nأعد JSON بنفس البنية مع تحسينات فقط: {"title":"...","instructions":"...","teacherNote":"..."}`,
    { maxTokens: 2000 }
  );
  if (!ai) return { ...doc, aiEnriched: false };
  return {
    ...doc,
    title: ai.title || doc.title,
    instructions: ai.instructions || doc.instructions,
    teacherNote: ai.teacherNote || null,
    aiEnriched: true
  };
}

export const FACTORY_KINDS = [
  { kind: "worksheet", name: "أوراق العمل" },
  { kind: "exam", name: "الاختبارات" },
  { kind: "answer_key", name: "نماذج الإجابة" },
  { kind: "explanation", name: "الشروحات" },
  { kind: "drills", name: "التدريبات المتدرجة" },
  { kind: "diagnostic", name: "التقارير التشخيصية" }
];
