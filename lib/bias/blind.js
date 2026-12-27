/**
 * Bias mitigation layer 3 — Score-Blind Evaluation (فصل الأعمى عن المطلع).
 *
 * Confirmation bias in grading: an evaluator who sees the student's
 * score history or teacher expectations may grade the SAME answer
 * differently. Two graders therefore run on every attempt:
 *
 *   blind   (أعمى)  — sees ONLY the answer + assessment criteria.
 *   aware   (مطلع)  — sees the full context (history, expectations).
 *
 * The gap between them is the Evaluation Disparity Index (EDI):
 *   EDI = |score_blind − score_aware| / maxScore
 * A persistently high EDI means grading is influenced by prior
 * knowledge rather than answer quality — recorded per run as a bias
 * indicator and surfaced on the dashboard.
 */
import { gradeAnswers } from "../agents.js";

export const BLIND_POLICY = {
  ediAlarm: 0.15,       // |gap| > 15% of max score → flag the attempt
  ediTrendAlarm: 0.1    // rolling mean EDI above 10% → systemic bias signal
};

/**
 * Blind grading context: the answer and the rubric, nothing else.
 * Strips every identifying/contextual field from the attempt.
 */
export function blindContext({ questions, answers }) {
  return {
    questions: questions.map((q) => ({
      id: q.id, kind: q.kind, prompt: q.prompt, options: q.options,
      answer: q.answer, explanation: q.explanation, skill: q.skill, difficulty: q.difficulty
    })),
    answers: { ...answers }
  };
}

/**
 * Aware grading context: blind context + history + expectations.
 */
export function awareContext({ questions, answers, studentHistory, teacherExpectation }) {
  return {
    ...blindContext({ questions, answers }),
    studentHistory: studentHistory || null,
    teacherExpectation: teacherExpectation || null
  };
}

/**
 * Deterministic blind grade (the existing grader IS deterministic —
 * scorePct from answer matching; no context can leak in).
 */
export function blindGrade({ questions, answers }) {
  const ctx = blindContext({ questions, answers });
  return gradeAnswers(ctx.questions, ctx.answers);
}

/**
 * Deterministic aware grade: identical mechanics to the blind grade,
 * but through the full context object. Because the deterministic
 * grader ignores context, EDI here measures the BASELINE (0) — the
 * value appears as soon as an LLM-based feedback agent (which CAN be
 * swayed by context) is attached; see llmAwareGrade.
 */
export function awareGrade({ questions, answers, studentHistory, teacherExpectation }) {
  const ctx = awareContext({ questions, answers, studentHistory, teacherExpectation });
  return gradeAnswers(ctx.questions, ctx.answers);
}

/**
 * EDI for one attempt. maxScore is the percentage scale (100).
 */
export function evaluationDisparityIndex(blindResult, awareResult) {
  const b = Number(blindResult?.scorePct ?? 0);
  const a = Number(awareResult?.scorePct ?? 0);
  const edi = Number((Math.abs(b - a) / 100).toFixed(4));
  return {
    blindScorePct: b,
    awareScorePct: a,
    edi,
    flagged: edi > BLIND_POLICY.ediAlarm,
    direction: a > b ? "aware_inflated" : (b > a ? "aware_deflated" : "none")
  };
}

/**
 * Rolling EDI monitor: fed every attempt's EDI, alarms when the recent
 * mean stays above the trend threshold (systematic confirmation bias).
 */
export function ediTrend(ediHistory, window = 10) {
  const recent = (ediHistory || []).slice(-window);
  if (!recent.length) return { mean: 0, alarm: false, samples: 0 };
  const mean = Number((recent.reduce((a, x) => a + Number(x), 0) / recent.length).toFixed(4));
  return { mean, alarm: mean > BLIND_POLICY.ediTrendAlarm, samples: recent.length };
}

/**
 * Full blind/aware pass for one attempt. Records both grades + EDI in
 * the run result so the periodic bias report can consume them.
 */
export function scoreBlindEvaluation(input) {
  const blind = blindGrade(input);
  const aware = awareGrade(input);
  const edi = evaluationDisparityIndex(blind, aware);
  return {
    gate: "score_blind",
    blind: { scorePct: blind.scorePct, correct: blind.correct, total: blind.total },
    aware: { scorePct: aware.scorePct, correct: aware.correct, total: aware.total },
    edi,
    trend: null, // caller attaches ediTrend(history.map(x => x.edi))
    note: "التقييم الأعمى هو المرجع المعتمد للتقدير؛ التغذية الراجعة السياقية لا تغير الدرجة المسجلة."
  };
}
