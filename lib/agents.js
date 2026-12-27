/**
 * The 8 AI agents of Smart Tutor Cloud + the mastery loop.
 *
 * Agents:
 *   1. curriculumAnalyzer  (محلل المناهج)      — see lib/curriculum.js analyzeCurriculumText
 *   2. tutorAgent          (المدرس)            — explains lessons in multiple styles
 *   3. questionGenerator   (مولّد الأسئلة)      — creates MCQ/TF/short questions by difficulty
 *   4. levelAssessor       (مقيّم المستوى)      — picks the right difficulty for the student
 *   5. graderAgent         (المصحح)            — auto-grades answers, shows mistakes
 *   6. errorAnalyzer       (محلل الأخطاء)       — finds WHY the student erred
 *   7. studyPlanner        (المخطط التعليمي)    — personal study plan
 *   8. reviewerAgent       (المراجع)           — reviews explanations & answers for correctness
 *
 * Mastery loop: assess → explain → practice/test → grade → analyze errors →
 * re-explain weak points → repeat until mastery (score ≥ 85% at level 3).
 *
 * Every agent tries AI first (when configured) and falls back to a
 * deterministic template so the platform always works.
 */
import { aiComplete, aiJson, isAiEnabled } from "./ai.js";
import { getLesson, lessonQuestions, allLessons } from "./curriculum.js";
import {
  getMastery,
  lessonKey,
  splitLessonKey,
  listMastery,
  listAttempts,
  upsertMastery,
  recordAgentRun
} from "./repository.js";
import { scoreBlindEvaluation, ediTrend, BLIND_POLICY } from "./bias/blind.js";

export const AGENTS = [
  { id: "curriculum_analyzer", name: "محلل المناهج", role: "فهم المنهج وتقسيمه إلى وحدات ودروس ومهارات" },
  { id: "tutor", name: "المدرس", role: "شرح الدروس بأساليب مختلفة حسب فهم الطالب" },
  { id: "question_generator", name: "مولّد الأسئلة", role: "إنشاء التدريبات والاختبارات بمستويات صعوبة مختلفة" },
  { id: "level_assessor", name: "مقيّم المستوى", role: "تحديد صعوبة الأسئلة المناسبة للطالب" },
  { id: "grader", name: "المصحح", role: "تصحيح الإجابات وتوضيح الأخطاء" },
  { id: "error_analyzer", name: "محلل الأخطاء", role: "معرفة سبب الخطأ وتصنيفه" },
  { id: "study_planner", name: "المخطط التعليمي", role: "وضع خطة تعلم شخصية للطالب" },
  { id: "reviewer", name: "المراجع", role: "مراجعة صحة الشرح والإجابات قبل عرضها" }
];

export const MASTERY_THRESHOLD = 85; // percent at which a lesson counts as mastered
const PASS_TO_LEVEL_UP = 80; // percent to move to a harder level
const FAIL_TO_LEVEL_DOWN = 50; // percent below which we go easier

const STYLE_GUIDES = {
  simple: "اشرح بأسلوب مبسط جداً: جمل قصيرة، كلمات يومية، وتشبيهات من حياة الطالب.",
  visual: "اشرح بأسلوب بصري: رتّب الشرح على شكل خطوات مرقّمة، وكل خطوة سطر واحد، واستخدم رموزاً تساعد التخيل.",
  practical: "اشرح بأسلوب عملي: ابدأ بمثال محلول خطوة بخطوة ثم مثال ثانٍ، واختم بخطأ شائع يجب تجنبه.",
  advanced: "اشرح بأسلوب متقدم وعمق أكبر، مع ربط المفهوم بما سبق دراسته وإضافة حالة خاصة أو تحدٍّ ذكي.",
  recap: "لخص الدرس في نقاط قصيرة جداً تصلح للمراجعة السريعة قبل الاختبار."
};

function normalizeAnswer(v) {
  return String(v ?? "")
    .trim()
    .toLowerCase()
    .replace(/[إأآ]/g, "ا")
    .replace(/[ىي]/g, "ي")
    .replace(/ة/g, "ه")
    .replace(/[ًٌٍَُِّْـ]/g, "")
    .replace(/\s+/g, " ")
    .replace(/[٠-٩]/g, (d) => String("٠١٢٣٤٥٦٧٨٩".indexOf(d)))
    .replace(/[^\p{L}\p{N} .+\-*/=()]/gu, "");
}

function answersMatch(given, expected) {
  if (expected == null) return false;
  if (Array.isArray(expected)) return expected.some((e) => answersMatch(given, e));
  const g = normalizeAnswer(given);
  const e = normalizeAnswer(expected);
  if (!g) return false;
  if (g === e) return true;
  // numeric tolerance — only when BOTH sides actually contain digits
  const gDigits = String(g).match(/\d/);
  const eDigits = String(e).match(/\d/);
  if (gDigits && eDigits) {
    const gn = Number(g.replace(/[^\d.\-]/g, ""));
    const en = Number(e.replace(/[^\d.\-]/g, ""));
    if (!Number.isNaN(gn) && !Number.isNaN(en)) {
      return Math.abs(gn - en) < 0.0001;
    }
  }
  // short-answer containment (≥ 80% of expected keywords present)
  if (String(expected).length >= 12) {
    const words = String(expected).split(/\s+/).filter((w) => w.length > 2);
    if (words.length >= 3) {
      const hit = words.filter((w) => g.includes(normalizeAnswer(w))).length;
      return hit / words.length >= 0.8;
    }
  }
  return false;
}

async function runAgent(agentId, input, fn) {
  const started = Date.now();
  try {
    const output = await fn();
    await recordAgentRun(agentId, input, output, "ok", Date.now() - started);
    return output;
  } catch (error) {
    await recordAgentRun(agentId, input, { error: String(error?.message || error) }, "error", Date.now() - started);
    throw error;
  }
}

/* =====================================================================
 * 2) Tutor agent — شرح الدروس
 * =====================================================================*/

export async function tutorExplain({ subjectId, lessonId, style = "simple", studentLevel = 1, history = null }) {
  return runAgent("tutor", { subjectId, lessonId, style, studentLevel }, async () => {
    const lesson = getLesson(subjectId, lessonId);
    if (!lesson) throw new Error("الدرس غير موجود");

    if (isAiEnabled()) {
      const guide = STYLE_GUIDES[style] || STYLE_GUIDES.simple;
      const levelNote =
        studentLevel === 3 ? "الطالب متقدم، ارفع مستوى العمق." :
        studentLevel === 2 ? "الطالب متوسط المستوى." :
        "الطالب مبتدئ، ابسّط إلى أقصى حد.";
      const prompt = [
        `اشرح درس «${lesson.title}» لمادة ${lesson.subjectId}.`,
        `الأسلوب المطلوب: ${guide}`,
        `مستوى الطالب (1-3): ${studentLevel}. ${levelNote}`,
        lesson.summary ? `ملخص الدرس: ${lesson.summary}` : "",
        lesson.content ? `محتوى الدرس المرجعي:\n${String(lesson.content).slice(0, 6000)}` : "",
        lesson.skills?.length ? `المهارات المستهدفة: ${lesson.skills.join("، ")}` : "",
        history ? `سؤال الطالب أو نقطة عدم الفهم: ${history}` : "",
        "اكتب الشرح بالعربية الفصحى المبسطة، مقسّماً بعناوين صغيرة، واختم بـ«تأكد من فهمك» ثم سؤال واحد قصير."
      ].filter(Boolean).join("\n");
      const ai = await aiComplete(
        "أنت مدرس خبير يشرح للطلاب العرب بأساليب متعددة حتى يفهم الطالب، صبور ومشجع.",
        prompt,
        { maxTokens: 2048, temperature: 0.55 }
      );
      if (ai) return { source: "ai", style, lesson: lesson.title, explanation: ai };
    }

    // Template fallback from curriculum content
    const steps = (lesson.content || lesson.summary || "")
      .split(/\n+/)
      .map((s) => s.trim())
      .filter(Boolean)
      .slice(0, 8);
    const lines = [`شرح درس: ${lesson.title}`, ""];
    if (lesson.summary) lines.push(lesson.summary, "");
    if (style === "recap") {
      lines.push("نقاط المراجعة السريعة:");
      (lesson.skills || steps.slice(0, 4)).forEach((s, i) => lines.push(`${i + 1}. ${s}`));
    } else {
      lines.push("خطوات الشرح:");
      steps.forEach((s, i) => lines.push(`${i + 1}. ${s}`));
      if (lesson.skills?.length) lines.push("", `المهارات التي تدربت عليها: ${lesson.skills.join("، ")}`);
    }
    lines.push("", "تأكد من فهمك: جرّب الآن تدريباً قصيراً على هذا الدرس.");
    return { source: "template", style, lesson: lesson.title, explanation: lines.join("\n") };
  });
}

/** Re-explain after a wrong answer — different style + different examples. */
export async function tutorReExplain({ subjectId, lessonId, studentLevel, wrongSkills = [], missContext = "" }) {
  const styleOrder = ["simple", "visual", "practical", "recap"];
  const pick = styleOrder[Math.min((studentLevel || 1) - 1, styleOrder.length - 1)];
  const nextStyle = pick === "simple" ? "visual" : pick === "visual" ? "practical" : "simple";
  const base = await tutorExplain({
    subjectId,
    lessonId,
    style: nextStyle,
    studentLevel,
    history: missContext
  });
  const header =
    wrongSkills?.length
      ? `نعيد الشرح بطريقة مختلفة، مع التركيز على: ${wrongSkills.join("، ")}`
      : "نعيد الشرح بطريقة مختلفة وأمثلة جديدة.";
  return {
    ...base,
    reExplanation: true,
    explanation: `${header}\n\n${base.explanation}`
  };
}

/* =====================================================================
 * 3) Question generator — مولّد الأسئلة
 * =====================================================================*/

function shuffle(arr) {
  const a = [...arr];
  for (let i = a.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

export async function generateQuiz({ subjectId, lessonId, difficulty = 1, count = 5, focusSkills = [] }) {
  return runAgent("question_generator", { subjectId, lessonId, difficulty, count }, async () => {
    const lesson = getLesson(subjectId, lessonId);
    if (!lesson) throw new Error("الدرس غير موجود");

    // 1) deterministic bank first (always available, answers verified)
    let pool = lessonQuestions(subjectId, lessonId, { difficulty });
    if (pool.length < count) {
      const other = lessonQuestions(subjectId, lessonId).filter((q) => q.difficulty !== difficulty);
      pool = pool.concat(shuffle(other).slice(0, count - pool.length));
    }
    if (focusSkills?.length) {
      // prioritize questions that train the weak skills
      pool = [...pool].sort((a, b) => {
        const aHit = focusSkills.includes(a.skill) ? 0 : 1;
        const bHit = focusSkills.includes(b.skill) ? 0 : 1;
        return aHit - bHit;
      });
    }
    let questions = [];
    const answerKey = []; // server-side only; the API never sends it to the client

    const pushQuestion = (q, answer, explanation) => {
      questions.push({
        id: q.id || crypto.randomUUID(),
        kind: q.kind,
        difficulty: q.difficulty,
        prompt: q.prompt,
        options: q.options || [],
        skill: q.skill || null
      });
      answerKey.push({ qid: questions[questions.length - 1].id, answer, explanation: explanation || null, skill: q.skill || null });
    };

    for (const q of pool.slice(0, count)) {
      pushQuestion(q, q.answer ?? q.correct, q.explanation);
    }
    let source = "bank";

    // 2) AI expansion when enabled and bank is thin
    if (isAiEnabled() && questions.length < count) {
      const need = count - questions.length;
      const aiQuestions = await aiJson(
        "أنت مولّد أسئلة تعليمية عربي خبير، تنتج أسئلة دقيقة بمستوى صعوبة محدد.",
        [
          `أنشئ ${need} سؤالاً على درس «${lesson.title}» بمستوى صعوبة ${difficulty} من 3.`,
          lesson.skills?.length ? `المهارات: ${lesson.skills.join("، ")}` : "",
          focusSkills?.length ? `ركّز تحديداً على: ${focusSkills.join("، ")}` : "",
          "نوّع بين اختيار من متعدد (mcq) وصح/خطأ (truefalse) وإجابة قصيرة (short).",
          'صيغة JSON: {"questions":[{"kind":"mcq","prompt":"...","options":["أ)...","ب)...","ج)...","د)..."],"answer":"أ)...","explanation":"...","skill":"..."}]}'
        ].filter(Boolean).join("\n"),
        { maxTokens: 4096 }
      );
      if (Array.isArray(aiQuestions?.questions)) {
        for (const q of aiQuestions.questions.slice(0, need)) {
          if (!q.prompt || !q.answer) continue;
          pushQuestion(
            {
              kind: ["mcq", "truefalse", "short"].includes(q.kind) ? q.kind : "short",
              difficulty,
              prompt: q.prompt,
              options: Array.isArray(q.options) ? q.options : [],
              skill: q.skill || null
            },
            q.answer,
            q.explanation
          );
        }
        source = "bank+ai";
      }
    }

    if (!questions.length) throw new Error("لا توجد أسئلة متاحة لهذا الدرس");
    return { subjectId, lessonId, lessonTitle: lesson.title, difficulty, source, questions, answerKey };
  });
}

/* =====================================================================
 * 4) Level assessor — مقيّم المستوى
 * =====================================================================*/

export async function assessLevel({ studentId, subjectId }) {
  return runAgent("level_assessor", { studentId, subjectId }, async () => {
    const prefix = `${subjectId}:`;
    const mastery = (await listMastery(studentId)).filter((m) => !subjectId || String(m.lesson_id).startsWith(prefix));
    const attempts = await listAttempts(studentId, 20);
    const relevant = subjectId ? attempts.filter((a) => String(a.lesson_id || "").startsWith(prefix)) : attempts;
    const scores = relevant.map((a) => Number(a.score_pct) || 0);
    const avg = scores.length ? scores.reduce((s, v) => s + v, 0) / scores.length : null;

    let level = 1;
    let reason = "لا يوجد أداء سابق؛ نبدأ بالمستوى الأساسي (1).";
    if (mastery.length) {
      const levels = mastery.map((m) => Number(m.level) || 1);
      const common = levels.sort((a, b) => levels.filter((v) => v === b).length - levels.filter((v) => v === a).length)[0];
      level = common;
      reason = `استناداً إلى ${mastery.length} درساً في سجل الإتقان، المستوى الغالب هو ${common}.`;
    }
    if (avg != null && avg >= PASS_TO_LEVEL_UP && level < 3) {
      level += 1;
      reason += ` متوسط النتائج ${avg.toFixed(0)}٪ يرفح المستوى إلى ${level}.`;
    } else if (avg != null && avg < FAIL_TO_LEVEL_DOWN && level > 1) {
      level -= 1;
      reason += ` متوسط النتائج ${avg.toFixed(0)}٪ يخفض المستوى إلى ${level}.`;
    }

    // AI refinement (optional, cheap)
    if (isAiEnabled() && relevant.length >= 3) {
      const profile = relevant.slice(0, 5).map((a) => ({
        lesson: a.lesson_id,
        score: Number(a.score_pct),
        weak: a.weak_skills
      }));
      const ai = await aiJson(
        "أنت مقيّم مستوى تعليمي. حدد مستوى الصعوبة المناسب (1 أو 2 أو 3) بناءً على الأداء.",
        `أداء الطالب: ${JSON.stringify(profile)}\nأعد JSON بالشكل {"level": 1-3, "reason": "..."}`
      );
      if (ai?.level && ai.level >= 1 && ai.level <= 3) {
        level = Number(ai.level);
        reason = ai.reason || reason;
      }
    }

    return { level: Math.min(3, Math.max(1, level)), avgScore: avg, reason, lessonsTracked: mastery.length };
  });
}

/* =====================================================================
 * 5) Grader — المصحح
 * =====================================================================*/

export function gradeAnswers(questions, answers) {
  const perQuestion = [];
  let correct = 0;
  const weakSkills = new Set();

  for (const q of questions) {
    const given = answers?.[q.id] ?? answers?.[String(q.id)] ?? null;
    const expected = q.answer ?? q.correct;
    const isCorrect = answersMatch(given, expected);
    if (isCorrect) correct += 1;
    else if (q.skill) weakSkills.add(q.skill);

    perQuestion.push({
      qid: q.id,
      correct: isCorrect,
      given: given == null ? null : String(given),
      expected: expected ?? null,
      skill: q.skill || null,
      explanation: q.explanation || null
    });
  }

  const scorePct = questions.length ? Math.round((correct / questions.length) * 100) : 0;
  return { scorePct, correct, total: questions.length, perQuestion, weakSkills: [...weakSkills] };
}

export async function gradeAttempt({ questions, answers, studentId, lessonId }) {
  return runAgent("grader", { studentId, lessonId, questionCount: questions.length }, async () => {
    const result = gradeAnswers(questions, answers);
    // Score-blind evaluation (فصل الأعمى عن المطلع): the recorded score is
    // the BLIND grade — the aware context (history/expectations) may shape
    // feedback text but never the score. EDI tracks the gap as a bias signal.
    let scoreBlind = null;
    try {
      const history = typeof listAttempts === "function" && studentId
        ? (await listAttempts(studentId, 5)).slice(0, 5)
        : [];
      const sb = scoreBlindEvaluation({
        questions, answers,
        studentHistory: history.length ? { recentAttempts: history.length } : null,
        teacherExpectation: null
      });
      scoreBlind = { edi: sb.edi, note: sb.note };
    } catch {
      scoreBlind = null; // bias instrumentation must never break grading
    }
    return { studentId, lessonId, ...result, scoreBlind };
  });
}

/* =====================================================================
 * 6) Error analyzer — محلل الأخطاء
 * =====================================================================*/

const ERROR_TYPES = {
  concept: "خطأ مفاهيمي — لم يستوعب الفكرة الأساسية",
  careless: "خطأ طائش — يعرف الفكرة لكنه تعجّل",
  procedure: "خطأ إجرائي — خطوة الحل ناقصة أو مرتبة خطأ",
  translation: "خطأ فهم صياغة — لم يفهم معنى السؤال"
};

export async function analyzeErrors({ subjectId, lessonId, perQuestion, questions }) {
  return runAgent("error_analyzer", { subjectId, lessonId }, async () => {
    const wrong = perQuestion.filter((p) => !p.correct);
    if (!wrong.length) return { hasErrors: false, summary: "لا توجد أخطاء — أداء كامل.", errors: [], weakSkills: [] };

    const weakSkills = [...new Set(wrong.map((w) => w.skill).filter(Boolean))];
    const errors = wrong.map((w) => {
      const q = questions.find((x) => x.id === w.qid) || {};
      let type = "concept";
      // heuristic: numeric near-miss → careless; blank → translation
      const g = normalizeAnswer(w.given);
      const e = normalizeAnswer(w.expected);
      if (!g) type = "translation";
      else {
        const gn = Number(String(g).replace(/[^\d.\-]/g, ""));
        const en = Number(String(e).replace(/[^\d.\-]/g, ""));
        if (!Number.isNaN(gn) && !Number.isNaN(en) && Math.abs(gn - en) <= Math.max(1, Math.abs(en) * 0.1)) {
          type = "careless";
        } else if (String(e).length >= 15) {
          type = "procedure";
        }
      }
      return {
        qid: w.qid,
        prompt: q.prompt || null,
        given: w.given,
        expected: w.expected,
        skill: w.skill || null,
        errorType: type,
        errorLabel: ERROR_TYPES[type],
        note: w.explanation || q.explanation || null
      };
    });

    // AI deep-dive (optional)
    if (isAiEnabled() && errors.length) {
      const ai = await aiJson(
        "أنت محلل أخطاء تعليمي خبير. صنّف سبب كل خطأ واقترح علاجاً قصيراً.",
        `أخطاء الطالب في درس ${lessonId}: ${JSON.stringify(errors.slice(0, 6))}\n` +
          'أعد JSON: {"errors":[{"qid":"...","errorType":"concept|careless|procedure|translation","note":"..."}],"summary":"..."}',
        { maxTokens: 2048 }
      );
      if (Array.isArray(ai?.errors)) {
        for (const fix of ai.errors) {
          const target = errors.find((e) => e.qid === fix.qid);
          if (target && ERROR_TYPES[fix.errorType]) {
            target.errorType = fix.errorType;
            target.errorLabel = ERROR_TYPES[fix.errorType];
          }
          if (target && fix.note) target.note = fix.note;
        }
      }
    }

    return {
      hasErrors: true,
      summary: `أخطأ الطالب في ${errors.length} سؤالاً. المهارات التي تحتاج تدريباً: ${weakSkills.join("، ") || "غير محددة"}.`,
      errors,
      weakSkills
    };
  });
}

/* =====================================================================
 * 7) Study planner — المخطط التعليمي
 * =====================================================================*/

export async function buildStudyPlan({ studentId, subjectId }) {
  return runAgent("study_planner", { studentId, subjectId }, async () => {
    const lessons = allLessons(subjectId);
    const mastery = await listMastery(studentId);
    const byLesson = new Map(mastery.map((m) => [m.lesson_id, m]));
    const attempts = await listAttempts(studentId, 50);

    const plan = [];
    for (const lesson of lessons) {
      const m = byLesson.get(lessonKey(subjectId, lesson.id));
      const score = m ? Number(m.score_pct) : null;
      const lessonAttempts = attempts.filter((a) => a.lesson_id === lessonKey(subjectId, lesson.id));
      const weakSeen = [...new Set(lessonAttempts.flatMap((a) => a.weak_skills || []))];

      let action;
      let reason;
      let priority;
      if (!m) {
        action = "study_new";
        reason = "لم يُدرس بعد — نبدأ بشرح مبسط ثم تدريب.";
        priority = lessonAttempts.length ? 3 : 2;
      } else if (score >= MASTERY_THRESHOLD && m.mastered_at) {
        action = "quick_review";
        reason = `مُتقن بنتيجة ${score}٪ — مراجعة سريعة كل أسبوعين.`;
        priority = 1;
      } else if (score >= PASS_TO_LEVEL_UP) {
        action = "practice_harder";
        reason = `النتيجة ${score}٪ جيدة — ينتقل لمستوى أصعب لإتمام الإتقان.`;
        priority = 2;
      } else {
        action = "restudy";
        reason = `النتيجة ${score}٪ دون الإتقان — إعادة شرح${weakSeen.length ? ` مع تركيز على: ${weakSeen.join("، ")}` : ""}.`;
        priority = 3;
      }
      plan.push({
        lessonId: lesson.id,
        lessonTitle: lesson.title,
        unitTitle: lesson.unitTitle,
        action,
        reason,
        priority,
        currentScore: score,
        weakSkills: weakSeen
      });
    }

    plan.sort((a, b) => b.priority - a.priority);
    return { studentId, subjectId, generatedAt: new Date().toISOString(), plan };
  });
}

/* =====================================================================
 * 8) Reviewer — المراجع
 * =====================================================================*/

export async function reviewContent({ type = "explanation", content, context = "" }) {
  return runAgent("reviewer", { type }, async () => {
    if (!isAiEnabled()) {
      return { reviewed: false, approved: true, notes: "المراجعة الآلية غير مفعّلة (بدون مفتاح ذكاء اصطناعي) — المحتوى المعتمد هو محتوى المنهج." };
    }
    const ai = await aiJson(
      "أنت مراجع محتوى تعليمي صارم. تحقق من الصحة العلمية واللغوية والملاءمة لسن الطالب.",
      `نوع المحتوى: ${type}\nالسياق: ${context}\n\nالمحتوى:\n${String(content).slice(0, 6000)}\n\n` +
        'أعد JSON: {"approved": true/false, "issues": ["..."], "corrected": "النسخة المصححة إن لزم"}',
      { maxTokens: 3000 }
    );
    if (!ai) return { reviewed: false, approved: true, notes: "تعذّرت المراجعة الآلية — عرض المحتوى كما هو." };
    return {
      reviewed: true,
      approved: ai.approved !== false,
      issues: Array.isArray(ai.issues) ? ai.issues : [],
      corrected: ai.corrected || null
    };
  });
}

/* =====================================================================
 * Mastery loop — حلقة الإتقان
 * =====================================================================*/

/**
 * One full adaptive cycle for a student on a lesson:
 * assess level → (quiz happens via API) → after grading, decide next step.
 * This function computes the *decision* after an attempt.
 */
export async function masteryNextStep({ studentId, subjectId, lessonId, scorePct, weakSkills = [] }) {
  const key = lessonKey(subjectId, lessonId);
  const mastery = (await getMastery(studentId, lessonId, subjectId)) || {
    student_id: studentId,
    lesson_id: key,
    level: 1,
    score_pct: 0,
    attempts: 0,
    mastered_at: null
  };
  const level = Number(mastery.level) || 1;
  const attempts = (Number(mastery.attempts) || 0) + 1;

  let nextLevel = level;
  let decision;
  if (scorePct >= MASTERY_THRESHOLD && level >= 3) {
    decision = "mastered";
  } else if (scorePct >= MASTERY_THRESHOLD && level < 3) {
    nextLevel = level + 1;
    decision = "level_up";
  } else if (scorePct >= PASS_TO_LEVEL_UP) {
    decision = "pass";
  } else if (scorePct < FAIL_TO_LEVEL_DOWN && level > 1) {
    nextLevel = level - 1;
    decision = "re_explain";
  } else {
    decision = scorePct < 60 ? "re_explain" : "retry";
  }

  const masteredAt = decision === "mastered" ? new Date().toISOString() : mastery.mastered_at || null;
  const updated = await upsertMastery({
    student_id: studentId,
    lesson_id: key,
    level: nextLevel,
    score_pct: Math.max(Number(mastery.score_pct) || 0, scorePct),
    attempts,
    mastered_at: masteredAt
  });

  const messages = {
    mastered: "أحسنت! أتقنت هذا الدرس بالكامل. يمكنك الانتقال إلى الدرس التالي.",
    level_up: `ممتاز! نتيجتك ${scorePct}٪ — نرفع مستوى الأسئلة إلى ${nextLevel} لاستكمال الإتقان.`,
    pass: `جيد! نتيجتك ${scorePct}٪ — تدرّب مرة أخرى لتصل إلى ${MASTERY_THRESHOLD}٪ وإتقان الدرس.`,
    re_explain: `نتيجتك ${scorePct}٪ — سنعيد الشرح بطريقة مختلفة ثم نتدرب على نقاط الضعف.`,
    retry: `نتيجتك ${scorePct}٪ — راجع الشرح وحاول مرة أخرى، أنت قريب من الهدف.`
  };

  return {
    decision,
    nextLevel,
    attempts,
    mastery: updated,
    weakSkills,
    message: messages[decision],
    needsReExplanation: decision === "re_explain",
    mastered: decision === "mastered"
  };
}

/** Interactive tutor chat — answers student questions about a lesson. */
export async function tutorChat({ subjectId, lessonId, message, history = [] }) {
  return runAgent("tutor", { subjectId, lessonId, chat: true }, async () => {
    const lesson = lessonId ? getLesson(subjectId, lessonId) : null;
    const safeMessage = String(message || "").slice(0, 1500);

    if (isAiEnabled()) {
      const convo = history
        .slice(-8)
        .map((h) => `${h.role === "user" ? "الطالب" : "المدرس"}: ${String(h.content).slice(0, 500)}`)
        .join("\n");
      const prompt = [
        lesson ? `الدرس الحالي: «${lesson.title}»\nمحتوى الدرس:\n${String(lesson.content || lesson.summary || "").slice(0, 4000)}` : "",
        convo ? `آخر المحادثة:\n${convo}` : "",
        `سؤال الطالب: ${safeMessage}`,
        "أجب كمدرس خصوصي تفاعلي: إجابة قصيرة وواضحة، خطوة بخطوة عند الحاجة، مثال إن افاد، وسؤال متابعة قصير في النهاية."
      ].filter(Boolean).join("\n\n");
      const ai = await aiComplete(
        "أنت مدرس خصوصي عربي تفاعلي، صبور ومشجع، تجيب عن أسئلة الطلاب وفق منهجهم الدراسي.",
        prompt,
        { maxTokens: 1500, temperature: 0.6 }
      );
      if (ai) return { source: "ai", reply: ai };
    }

    const fallback = lesson
      ? `هذا ما يغطيه درس «${lesson.title}»:\n${lesson.summary || lesson.content || ""}`
      : "الرد الذكي يحتاج مفتاح ذكاء اصطناعي (GEMINI_API_KEY أو ZAI_API_KEY). حتى ذلك الحيم يمكنك تصفح الدروس والتدريبات من بنك الأسئلة.";
    return { source: "template", reply: fallback };
  });
}
