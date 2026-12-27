/**
 * Gate 5 — Human-in-the-Loop Gate (بوابة التدقيق البشري).
 *
 * No unit reaches production when ANY of:
 *   1. Text MAFC score < 0.7.
 *   2. Any core claim has a FAILED evidence node in SVS.
 *   3. The structural gate failed after 3 regeneration attempts.
 *   4. The topic is sensitive (تاريخ/دين/قيم) — cultural bias is more
 *      likely and a human must read it regardless of scores.
 *
 * The gate produces a structured, reviewable triage report (AI Textbook
 * Auditor pattern): it reduces manual effort by surfacing the exact
 * candidates needing human eyes, but expert verification remains
 * mandatory before any editorial action.
 */
export const HUMAN_POLICY = {
  mafcTextFloor: 0.7,
  maxRegenerationAttempts: 3,
  sensitiveSubjects: ["تاريخ", "دين", "تربية إسلامية", "دراسات اجتماعية", "قيم", "فقه", "توحيد", "سيرة", "قرآن", "تفسير", "حديث"]
};

function isSensitive({ subject, track, unitTitle }) {
  const haystack = [subject, track, unitTitle].filter(Boolean).join(" ");
  return HUMAN_POLICY.sensitiveSubjects.some((s) => String(haystack).includes(s));
}

/**
 * Human-review triage decision for one candidate curriculum.
 * Inputs are the outputs of gates 2/3/4 plus the attempt counter.
 * Deterministic — the gate only routes; it never approves content.
 */
export function humanReviewTriage({
  subject,
  track,
  mafc,
  svs,
  structural,
  regenerationAttempts = 0,
  policy = HUMAN_POLICY
}) {
  const reasons = [];
  const mandatory = [];

  // 1. MAFC text credibility
  const textScore = Number(mafc?.textScore ?? mafc?.coreTextScore ?? 1);
  if (textScore < policy.mafcTextFloor) {
    reasons.push({ code: "mafc_below_floor", detail: `درجة MAFC النصية ${textScore} دون ${policy.mafcTextFloor}` });
  }

  // 2. any FAILED core evidence node
  const failedCore = (svs?.claims || []).filter((c) => c.isCore && (c.hasFailed || !c.passed));
  if (failedCore.length) {
    reasons.push({
      code: "core_evidence_failed",
      detail: `${failedCore.length} ادعاءً أساسياً فشل في التحقق من المصادر: ${failedCore.map((c) => c.claimId).join("، ")}`
    });
  }

  // 3. structural failure after the regeneration budget is exhausted
  if (!structural?.passed && regenerationAttempts >= policy.maxRegenerationAttempts) {
    reasons.push({
      code: "structural_budget_exhausted",
      detail: `فشل الاتساق البنائي بعد ${regenerationAttempts} محاولات إعادة توليد`
    });
  }

  // 4. sensitive subject → human review is mandatory even when all green
  if (isSensitive({ subject, track })) {
    mandatory.push({ code: "sensitive_subject", detail: `الموضوع «${subject}» حساس (تاريخ/دين/قيم) — مراجعة بشرية إلزامية قبل النشر` });
  }

  const needsHuman = reasons.length > 0 || mandatory.length > 0;
  return {
    gate: "human",
    decision: needsHuman ? "escalate_human" : "auto_publish",
    blocked: reasons.length > 0,          // hard block vs mandatory review
    mandatoryReview: mandatory.length > 0 || reasons.length > 0,
    reasons,
    mandatory,
    regenerationAttempts,
    remainingAttempts: Math.max(0, policy.maxRegenerationAttempts - regenerationAttempts),
    triage: {
      priority: reasons.length >= 2 || failedCore.length >= 2 ? "high" : (reasons.length ? "medium" : "low"),
      reviewerFocus: [
        ...failedCore.map((c) => `ادعاء «${String(c.text || c.claimId).slice(0, 60)}»: تحقق من المصدرين يدوياً`),
        ...(structural?.regenerationTargets || []).map((t) => `وحدة «${t.title}»: ${t.failures.map((f) => f.issue).join("؛ ")}`)
      ]
    }
  };
}

/**
 * Full Gate 5 verdict combining triage with the publish policy:
 * publish automatically ONLY when nothing blocks AND nothing is
 * sensitive; sensitive content waits for explicit human approval.
 */
export function humanInLoopGate(input) {
  const triage = humanReviewTriage(input);
  const canPublish = input?.dryRun === true ? !triage.blocked : (!triage.blocked && !triage.mandatoryReview);
  return {
    ...triage,
    passed: canPublish,
    published: false, // actual publication happens after human sign-off (or auto in dry-run)
    rejectionReason: triage.blocked
      ? triage.reasons.map((r) => r.detail).join("؛ ")
      : (triage.mandatoryReview ? triage.mandatory.map((m) => m.detail).join("؛ ") : null)
  };
}
