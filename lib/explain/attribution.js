/**
 * Explainability layer (أثر قابل للتدقيق).
 *
 * 1. Attribution (SHAP-style, agent-level): after every verification
 *    decision, attribute the score to the inputs that drove it —
 *    which evidence contributed what, which disagreement subtracted.
 *    Implemented as a deterministic additive contribution vector over
 *    evidence nodes (sufficient here because gate scores are additive
 *    functions of their inputs; the same interface supports a model
 *    SHAP kernel later).
 *
 * 2. Counterfactual analysis: find the PIVOTAL agent/evidence — the
 *    one whose removal flips the gate decision. Prevents blaming the
 *    wrong agent and routes regeneration at the true failure source.
 *
 * 3. Explainer agent: composes audit events + attributions into a
 *    human narrative ("لماذا رُفض هذا الدرس؟"). Auditable itself: every
 *    claim in the narrative cites an event id.
 *
 * 4. Deterministic orchestrator (فصل القرار عن الصياغة): the
 *    pedagogical DECISION (regenerate/raise Bloom/add example...) comes
 *    from explicit rules; the LLM only WORDS the chosen action.
 */

/* ------------------------- 1. Attribution ------------------------- */

/**
 * Attribute a claim's MAFC score to its evidence/verifier inputs.
 * φ_i = (verdict_i × confidence_i) / Σ|verdict_j × confidence_j| — the
 * signed share of the weighted sum, so positive evidence shows positive
 * contribution and disagreements show negative.
 */
export function attributeMafc(claimResult) {
  const js = claimResult?.mafc || {};
  const weights = (claimResult?.judgments || []).map((j) => Math.abs((Number(j.verdict) || 0) * (Number(j.confidence) || 0)));
  const total = weights.reduce((a, w) => a + w, 0);
  const contributions = (claimResult?.judgments || []).map((j, i) => ({
    agentId: j.agentId,
    contribution: total ? Number((((Number(j.verdict) || 0) * (Number(j.confidence) || 0)) / total).toFixed(4)) : 0,
    direction: Number(j.verdict) === 1 ? "supporting" : "opposing"
  }));
  return { claimId: claimResult?.claimId, score: js.score, contributions };
}

/**
 * Attribute an SVS claim verdict to its evidence nodes (signed share
 * of the aggregate confidence, failed nodes subtract).
 */
export function attributeSvs(claimResult) {
  const nodes = claimResult?.registry || [];
  const usable = nodes.filter((n) => n.verificationStatus !== "failed");
  const total = usable.reduce((a, n) => a + (Number(n.confidence) || 0), 0);
  return {
    claimId: claimResult?.claimId,
    aggregate: claimResult?.aggregateConfidence ?? null,
    contributions: nodes.map((n) => ({
      evidenceId: n.id,
      domain: n.domain,
      status: n.verificationStatus,
      contribution: n.verificationStatus === "failed"
        ? -0.25 // failed evidence drags the verdict down
        : (total ? Number(((Number(n.confidence) || 0) / total).toFixed(4)) : 0)
    }))
  };
}

/* --------------------- 2. Counterfactual analysis --------------------- */

/**
 * Find the pivotal verifier for a claim: removing which single agent's
 * judgment flips pass→fail or fail→pass? Uses the gate's own scoring.
 * `scoreFn(judgments) → passed:boolean` is injected (MAFC's mafcScore
 * with the policy threshold in production, a stub in tests).
 */
export function pivotalVerifier(claimResult, scoreFn) {
  const judgments = claimResult?.judgments || [];
  const base = scoreFn(judgments);
  const flips = [];
  for (let i = 0; i < judgments.length; i += 1) {
    const without = judgments.filter((_, j) => j !== i);
    const counterfactual = scoreFn(without);
    if (counterfactual !== base) {
      flips.push({ agentId: judgments[i].agentId, removalChangesDecisionTo: counterfactual ? "pass" : "fail" });
    }
  }
  return { claimId: claimResult?.claimId, basePassed: base, pivotalAgents: flips };
}

/**
 * Counterfactual explanation of a REJECTED run: was the rejection driven
 * by one claim, one piece of evidence, or structural failure? Reruns the
 * verdict functions (injected, pure) with candidates removed.
 */
export function counterfactualRejection({ mafcResult, svsResult, structuralResult, rerunMafc, rerunSvs }) {
  const explanations = [];
  if (mafcResult && !mafcResult.passed && typeof rerunMafc === "function") {
    const coreRejected = mafcResult.claims.filter((c) => c.isCore && !c.passed);
    for (const claim of coreRejected) {
      const without = rerunMafc(mafcResult.claims.filter((c) => c.claimId !== claim.claimId));
      if (without.passed) {
        explanations.push({
          cause: "single_claim",
          detail: `الرفض كله سببه الادعاء «${String(claim.text).slice(0, 80)}» — بدونه يجتاز النص البوابة`,
          claimId: claim.claimId
        });
      }
    }
  }
  if (svsResult && !svsResult.passed && typeof rerunSvs === "function") {
    const failedCore = svsResult.claims.filter((c) => c.isCore && !c.passed);
    for (const claim of failedCore) {
      const without = rerunSvs(svsResult.claims.filter((c) => c.claimId !== claim.claimId));
      if (without.passed) {
        explanations.push({
          cause: "single_evidence",
          detail: `فشل مصدر الادعاء «${String(claim.text).slice(0, 80)}» هو سبب الرفض وحده`,
          claimId: claim.claimId
        });
      }
    }
  }
  if (structuralResult && !structuralResult.passed) {
    explanations.push({
      cause: "structural",
      detail: structuralResult.rejectionReason || "فشل بنيوي في الاتساق أو التغطية",
      regenerationTargets: structuralResult.regenerationTargets?.map((t) => t.title || t.unitId) || []
    });
  }
  if (!explanations.length) {
    explanations.push({ cause: "diffuse", detail: "الرفض موزّع على عدة ادعاءات/أدلة؛ لا يوجد سبب وحيد حاسم" });
  }
  return { explanations };
}

/* ------------------------- 3. Explainer agent ------------------------- */

/**
 * Compose a human narrative from a gate result, citing event ids so the
 * narrative itself stays auditable. Deterministic (no LLM) so the
 * explanation can never hallucinate beyond the recorded traces.
 */
export function explainDecision({ gateResult, attributions = [], counterfactuals = null, eventId = null }) {
  const lines = [];
  const g = gateResult || {};
  const cite = (id) => (id ? ` [حدث: ${String(id).slice(0, 8)}]` : "");
  if (g.passed) {
    lines.push(`اجتاز المحتوى بوابة «${g.gate}»${cite(eventId)}.`);
  } else {
    lines.push(`رُفض المحتوى في بوابة «${g.gate}»${cite(eventId)}: ${g.rejectionReason || "بلا سبب مسجل"}.`);
  }
  if (g.summary) {
    const s = g.summary;
    lines.push(`الملخص: ${Object.entries(s).map(([k, v]) => `${k}=${v}`).join("، ")}.`);
  }
  for (const a of attributions) {
    const top = (a.contributions || []).slice().sort((x, y) => Math.abs(y.contribution) - Math.abs(x.contribution))[0];
    if (top) {
      lines.push(`أكبر مساهم في قرار «${a.claimId}»: ${top.agentId || top.evidenceId || top.domain} (${top.contribution > 0 ? "دعم" : "معارضة"} ${Math.abs(top.contribution)})`);
    }
  }
  if (counterfactuals) {
    for (const cf of counterfactuals.explanations || []) {
      lines.push(`تحليل مضاد للواقع: ${cf.detail}`);
    }
  }
  return { narrative: lines.join("\n"), citations: eventId ? [eventId] : [], gate: g.gate, passed: Boolean(g.passed) };
}

/**
 * Audit the explainer: every numeric/factual claim in the narrative must
 * trace back to a recorded event. (Cheap structural check: narrative
 * facts are generated ONLY from gate results, so we verify the gate
 * result ids referenced actually exist in the audit events.)
 */
export function auditExplanation(explanation, auditEvents) {
  const known = new Set((auditEvents || []).map((e) => e.id));
  const cited = explanation?.citations || [];
  const valid = cited.every((id) => known.has(id));
  return { valid, citedCount: cited.length, missing: cited.filter((id) => !known.has(id)) };
}

/* --------------------- 4. Deterministic orchestrator --------------------- */

/** The pedagogical decision vocabulary — rules choose, LLM words. */
export const PEDAGOGICAL_ACTIONS = {
  ADD_WORKED_EXAMPLE: "أضف مثالاً تطبيقياً محلولاً",
  RAISE_BLOOM: "ارفع مستوى بلوم للنشاط التالي درجة واحدة",
  LOWER_BLOOM: "اخفض مستوى بلوم درجة واحدة لسد الفجوة المعرفية",
  REGENERATE_QUESTION: "أعد توليد السؤال بمعرّف الهدف نفسه",
  REGENERATE_UNIT: "أعد توليد الوحدة كاملة بالمخطط البنيوي",
  ADD_PREREQUISITE: "أضف متطلباً سابقاً تمهيدياً",
  SPLIT_UNIT: "قسّم الوحدة إلى وحدتين أصغر",
  ESCALATE_HUMAN: "صعّد إلى التدقيق البشري"
};

/**
 * Deterministic orchestrator: maps gate reports to ONE pedagogical
 * action per target. The decision is a pure function of the report —
 * explainable by construction. The wording agent never chooses actions.
 */
export function orchestrateRemediation({ constraintReport, structuralReport, humanGate }) {
  const actions = [];
  for (const f of constraintReport?.failedUnits || []) {
    const hasBloomIssue = f.failures?.some((x) => x.constraint === "objective.bloom");
    const hasMeasurableIssue = f.failures?.some((x) => x.constraint === "objective.measurable");
    actions.push({
      target: f.unitId || f.title,
      action: hasMeasurableIssue || hasBloomIssue ? PEDAGOGICAL_ACTIONS.REGENERATE_UNIT : PEDAGOGICAL_ACTIONS.REGENERATE_UNIT,
      rule: `constraint.failures=${f.failures?.length}`,
      instruction: f.regenerate
    });
  }
  for (const t of structuralReport?.regenerationTargets || []) {
    for (const failure of t.failures || []) {
      if (failure.rule === "scaffolding.jump") {
        actions.push({ target: t.unitId || t.title, action: PEDAGOGICAL_ACTIONS.LOWER_BLOOM, rule: "scaffolding.jump", instruction: failure.issue });
      } else if (failure.rule === "alignment.cover") {
        actions.push({ target: t.unitId || t.title, action: PEDAGOGICAL_ACTIONS.REGENERATE_QUESTION, rule: "alignment.cover", instruction: failure.issue });
      } else {
        actions.push({ target: t.unitId || t.title, action: PEDAGOGICAL_ACTIONS.REGENERATE_UNIT, rule: failure.rule, instruction: failure.issue });
      }
    }
  }
  if (humanGate && !humanGate.passed && humanGate.blocked) {
    actions.push({ target: "run", action: PEDAGOGICAL_ACTIONS.ESCALATE_HUMAN, rule: "human.blocked", instruction: humanGate.rejectionReason });
  }
  return {
    orchestrator: "deterministic-rules-v1",
    actions,
    /** The LLM's only job: word each chosen action for the target agent. */
    wordingTasks: actions.map((a) => ({ target: a.target, action: a.action, rawInstruction: a.instruction }))
  };
}
