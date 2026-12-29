/**
 * Human approval of an unpublished curriculum draft.
 * A human can override review-type gates (coverage, reviewers, MAFC score), but the student-facing
 * minimum still applies: every unit needs lessons and every lesson needs valid questions.
 */
import { MIN_QUESTIONS_PER_LESSON, questionProblem } from "./pipeline.js";
import { getDraft, storeCurriculum, deleteDraft } from "./curriculum-store.js";

/** Pure: reasons a draft must NOT be published even with human approval. */
export function draftApprovalProblems(curriculum) {
  const problems = [];
  const units = curriculum?.units || [];
  if (!units.length) problems.push("لا وحدات في المسودة");
  for (const u of units) {
    if (!(u.lessons || []).length) problems.push(`الوحدة «${u.title}» بلا دروس`);
    for (const l of u.lessons || []) {
      const valid = (l.questions || []).filter((q) => !questionProblem(q));
      if (valid.length < MIN_QUESTIONS_PER_LESSON) {
        problems.push(`الدرس «${l.title}»: ${valid.length} سؤالاً صالحاً (المطلوب ${MIN_QUESTIONS_PER_LESSON})`);
      }
      if (!String(l.content || l.summary || "").trim()) problems.push(`الدرس «${l.title}» بلا محتوى`);
    }
  }
  return problems;
}

export async function approveDraft(subjectId, { note = "", now = new Date() } = {}, deps = {}) {
  const row = await (deps.getDraft || getDraft)(subjectId);
  if (!row) return { ok: false, status: 404, error: "المسودة غير موجودة" };
  const curriculum = typeof row.curriculum === "string" ? JSON.parse(row.curriculum) : row.curriculum;
  const problems = draftApprovalProblems(curriculum);
  if (problems.length) return { ok: false, status: 422, error: "لا يمكن النشر: المسودة لا تستوفي الحد الأدنى للطلاب", problems: problems.slice(0, 20) };
  const approved = {
    ...curriculum,
    provenance: {
      ...(curriculum.provenance || {}),
      humanApproval: { approvedAt: now.toISOString(), note: String(note).slice(0, 500), blockedBecause: row.blockers || null }
    }
  };
  const stored = await (deps.storeCurriculum || storeCurriculum)(approved);
  if (!stored) return { ok: false, status: 500, error: "تعذر الحفظ في قاعدة البيانات" };
  await (deps.deleteDraft || deleteDraft)(subjectId);
  return { ok: true, published: stored };
}

export async function rejectDraft(subjectId, deps = {}) {
  await (deps.deleteDraft || deleteDraft)(subjectId);
  return { ok: true };
}
