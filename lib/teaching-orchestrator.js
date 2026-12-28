/**
 * Smart Tutor teaching-session orchestrator.
 * Each stage delegates to a focused agent already defined in lib/agents.js.
 * The orchestrator never exposes answer keys and will not serve AI-generated
 * explanations when the configured reviewer could not actually review them.
 */
import {
  assessLevel,
  buildStudyPlan,
  tutorExplain,
  generateQuiz,
  reviewContent
} from "./agents.js";
import { getLesson } from "./curriculum.js";
import { recordAgentRun } from "./repository.js";

export const TEACHING_AGENT_ROLES = [
  { id: "student_profiler", operation: "assessLevel", responsibility: "تقدير مستوى الطالب من سجل الإتقان والمحاولات", implemented: true },
  { id: "lesson_selector", operation: "selectLesson", responsibility: "اختيار الدرس المطلوب أو التالي حسب خطة التعلم", implemented: true },
  { id: "explainer", operation: "tutorExplain", responsibility: "شرح الدرس بالمستوى والأسلوب المناسبين", implemented: true },
  { id: "explanation_reviewer", operation: "reviewContent", responsibility: "مراجعة صحة الشرح وملاءمته قبل عرضه", implemented: true },
  { id: "question_generator", operation: "generateQuiz", responsibility: "إنشاء تدريب متدرج مرتبط بمهارات الدرس", implemented: true },
  { id: "examiner", operation: "quizDelivery", responsibility: "تقديم الاختبار دون كشف مفتاح الإجابة", implemented: true },
  { id: "grader", operation: "gradeAttempt", responsibility: "تصحيح إجابات الطالب", implemented: true },
  { id: "mistake_analyzer", operation: "analyzeErrors", responsibility: "تصنيف الأخطاء وتحديد المهارات الضعيفة", implemented: true },
  { id: "remediation_tutor", operation: "tutorReExplain", responsibility: "إعادة شرح نقاط الضعف بأسلوب مختلف", implemented: true },
  { id: "adaptive_learning", operation: "masteryNextStep", responsibility: "تعديل المستوى وتحديد الخطوة التعليمية التالية", implemented: true },
  { id: "study_planner", operation: "buildStudyPlan", responsibility: "ترتيب الدروس حسب الأولوية", implemented: true },
  { id: "progress_tracker", operation: "studentOverview", responsibility: "تجميع التقدم والإتقان والمحاولات", implemented: true },
  { id: "parent_report", operation: "produceDiagnostic", responsibility: "إعداد تقرير تشخيصي لولي الأمر/المعلم", implemented: true },
  { id: "safety_guard", operation: "Inola Cordon + server-side controls", responsibility: "فحص محتوى المصادر قبل وصوله إلى وكلاء التوليد", implemented: true },
  { id: "teaching_orchestrator", operation: "runTeachingSession", responsibility: "تنسيق مراحل الجلسة ومنع تجاوز بوابة المراجعة", implemented: true }
];

export async function runTeachingSession({
  studentId,
  subjectId,
  lessonId = null,
  style = "simple",
  questionCount = 5
} = {}) {
  const started = Date.now();
  if (!studentId || !subjectId) throw new Error("studentId و subjectId مطلوبان");

  try {
    const profile = await assessLevel({ studentId, subjectId });
    let selectedLessonId = lessonId;
    let plan = null;

    if (!selectedLessonId) {
      plan = await buildStudyPlan({ studentId, subjectId });
      selectedLessonId = plan.plan.find(item => item.action !== "quick_review")?.lessonId ||
        plan.plan[0]?.lessonId || null;
    }
    const lesson = selectedLessonId ? getLesson(subjectId, selectedLessonId) : null;
    if (!lesson) throw new Error("لا يوجد درس صالح للاختيار في هذه المادة");

    const explanation = await tutorExplain({
      subjectId,
      lessonId: selectedLessonId,
      style,
      studentLevel: profile.level
    });
    const review = await reviewContent({
      type: "explanation",
      content: explanation.explanation,
      context: `المادة: ${subjectId}؛ الدرس: ${lesson.title}؛ مستوى الطالب: ${profile.level}`
    });

    if (explanation.source === "ai" && !review.reviewed) {
      const result = {
        status: "review_pending",
        studentId,
        subjectId,
        lessonId: selectedLessonId,
        lessonTitle: lesson.title,
        profile,
        review,
        explanation: null,
        questions: [],
        message: "لم تُعرض الإجابة المولدة لأن المراجع لم يتمكن من مراجعتها."
      };
      await recordAgentRun("teaching_orchestrator", { studentId, subjectId, lessonId: selectedLessonId }, result, "review_pending", Date.now() - started);
      return result;
    }

    if (review.reviewed && !review.approved) {
      const result = {
        status: "review_blocked",
        studentId,
        subjectId,
        lessonId: selectedLessonId,
        lessonTitle: lesson.title,
        profile,
        review,
        explanation: null,
        questions: [],
        message: "حُجب الشرح بعد أن رصد المراجع مشكلات تحتاج إلى تصحيح."
      };
      await recordAgentRun("teaching_orchestrator", { studentId, subjectId, lessonId: selectedLessonId }, result, "review_blocked", Date.now() - started);
      return result;
    }

    const quiz = await generateQuiz({
      subjectId,
      lessonId: selectedLessonId,
      difficulty: profile.level,
      count: Math.min(Math.max(Number(questionCount) || 5, 1), 10)
    });
    const result = {
      status: "ready",
      studentId,
      subjectId,
      lessonId: selectedLessonId,
      lessonTitle: lesson.title,
      profile,
      plan,
      explanation: review.corrected
        ? { ...explanation, explanation: review.corrected, reviewed: true }
        : { ...explanation, reviewed: review.reviewed === true },
      review,
      quiz: {
        lessonTitle: quiz.lessonTitle,
        difficulty: quiz.difficulty,
        source: quiz.source,
        questions: quiz.questions
      }
    };
    await recordAgentRun("teaching_orchestrator", { studentId, subjectId, lessonId: selectedLessonId }, {
      status: result.status,
      lessonId: selectedLessonId,
      profileLevel: profile.level,
      questionCount: quiz.questions.length,
      reviewed: review.reviewed === true
    }, "ok", Date.now() - started);
    return result;
  } catch (error) {
    await recordAgentRun("teaching_orchestrator", { studentId, subjectId, lessonId }, {
      error: String(error?.message || error).slice(0, 240)
    }, "error", Date.now() - started);
    throw error;
  }
}
