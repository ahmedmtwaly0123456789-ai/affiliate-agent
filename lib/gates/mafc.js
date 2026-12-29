/**
 * Gate 3 — Multi-Agent Fact-Checking (بوابة MAFC).
 *
 * For every atomic claim, each verifier agent emits:
 *   verdict ∈ { +1, -1 }   (binary judgment: correct / incorrect)
 *   confidence ∈ [0, 1]    (how sure THIS agent is)
 *   evidenceRefs []        (evidence snippets it retrieved)
 *
 * Weighted score per agent = verdict × confidence. The veracity score
 * is the sum, normalized into [0,1] via the MAFC band:
 *
 *   lower = -log2(|A|+1), upper = +log2(|A|+1)
 *   mafc = (sum - lower) / (upper - lower)
 *
 * This beats majority voting: a confident minority of one can outweigh
 * two unsure agents, and shared-bias agreement carries no extra weight
 * when agents are required to be independent (distinct model/system
 * prompt/source rules — checked by assertIndependence).
 */
export const MAFC_POLICY = {
  veracityThreshold: 0.7,      // per-claim MAFC score floor
  textThreshold: 0.7,          // whole-text credibility floor
  minVerifiers: 2              // fewer independent verifiers → no gate pass
};

const clamp01 = (x) => Math.max(0, Math.min(1, x));

export function isValidVerdict(v) {
  return v === 1 || v === -1;
}

/** Normalize a raw agent judgment into the MAFC tuple. */
export function normalizeAgentJudgment(raw) {
  const verdict = Number(raw?.verdict);
  return {
    agentId: String(raw?.agentId || "unknown"),
    verdict: isValidVerdict(verdict) ? verdict : 0,
    confidence: typeof raw?.confidence === "number" ? clamp01(raw.confidence) : 0,
    evidenceRefs: Array.isArray(raw?.evidenceRefs) ? raw.evidenceRefs.map(String) : [],
    invalid: !isValidVerdict(verdict)
  };
}

/**
 * MAFC score for ONE claim given the normalized judgments.
 * Returns score in [0,1] plus the raw weighted sum and band.
 */
export function mafcScore(judgments) {
  const A = (judgments || []).filter((j) => !j.invalid);
  const n = A.length;
  if (!n) return { score: 0, weightedSum: 0, band: 0, verifiers: 0, abstained: (judgments || []).length };
  const weightedSum = A.reduce((acc, j) => acc + j.verdict * j.confidence, 0);
  const band = Math.log2(n + 1); // symmetric ±band
  const score = clamp01((weightedSum + band) / (2 * band));
  return {
    score: Number(score.toFixed(4)),
    weightedSum: Number(weightedSum.toFixed(4)),
    band: Number(band.toFixed(4)),
    verifiers: n,
    abstained: (judgments || []).length - n
  };
}

/**
 * Independence assertion: verifiers must differ in model, system-prompt
 * root, or source rules. Agreement between clones carries no information,
 * so clones are collapsed to ONE effective vote.
 */
export function assertIndependence(verifiers) {
  const seen = new Map();
  for (const v of verifiers || []) {
    const key = `${v.model || "?"}|${v.systemPromptRoot || v.systemPrompt || "?"}|${v.sourceRules || "?"}`;
    seen.set(key, (seen.get(key) || 0) + 1);
  }
  const distinct = seen.size;
  const clones = [...seen.entries()].filter(([, count]) => count > 1).map(([key, count]) => ({ key: key.slice(0, 120), count }));
  return { distinct, total: (verifiers || []).length, clones, independent: distinct === (verifiers || []).length };
}

/** Collapse cloned verifiers: keep the first judgment of each distinct spec. */
export function dedupeVerifiers(judgments, verifierSpecs) {
  const specById = new Map((verifierSpecs || []).map((s) => [s.id, s]));
  const seen = new Set();
  const kept = [];
  const dropped = [];
  for (const j of judgments || []) {
    const spec = specById.get(j.agentId) || {};
    const key = `${spec.model || "?"}|${spec.systemPromptRoot || spec.systemPrompt || "?"}|${spec.sourceRules || "?"}`;
    if (seen.has(key)) { dropped.push(j.agentId); continue; }
    seen.add(key);
    kept.push(j);
  }
  return { kept, dropped };
}

/**
 * Gate 3 entry point.
 * @param claims: [{ id, text, isCore, judgments: [{agentId, verdict, confidence, evidenceRefs}] }]
 * @param verifierSpecs: [{ id, model, systemPromptRoot, sourceRules }] for independence checks
 */
export function mafcGate({ claims, verifierSpecs = [], policy = MAFC_POLICY }) {
  const perClaim = [];
  for (const claim of claims || []) {
    const normalized = (claim.judgments || []).map(normalizeAgentJudgment);
    const { kept, dropped } = dedupeVerifiers(normalized, verifierSpecs);
    const mafc = mafcScore(kept);
    const insufficientVerifiers = mafc.verifiers < policy.minVerifiers;
    const passed = !insufficientVerifiers && mafc.score >= policy.veracityThreshold;
    perClaim.push({
      claimId: claim.id,
      text: claim.text,
      isCore: Boolean(claim.isCore),
      mafc,
      clonedVerifiersDropped: dropped,
      insufficientVerifiers,
      passed,
      decision: passed ? "pass" : (claim.isCore ? "reject" : "warn")
    });
  }

  const core = perClaim.filter((c) => c.isCore);
  const textScore = perClaim.length
    ? Number((perClaim.reduce((a, c) => a + c.mafc.score, 0) / perClaim.length).toFixed(4))
    : 0;
  const coreTextScore = core.length
    ? Number((core.reduce((a, c) => a + c.mafc.score, 0) / core.length).toFixed(4))
    : 1;
  const independence = assertIndependence(verifierSpecs);
  const coreRejected = core.filter((c) => !c.passed);

  return {
    gate: "mafc",
    // Empty claim sets must never pass: otherwise a pipeline wiring bug can look credible.
    passed: core.length > 0 && perClaim.length > 0 && coreRejected.length === 0 && coreTextScore >= policy.textThreshold && independence.distinct >= policy.minVerifiers,
    claims: perClaim,
    textScore,
    coreTextScore,
    independence,
    policy,
    summary: {
      claims: perClaim.length,
      passed: perClaim.filter((c) => c.passed).length,
      coreRejected: coreRejected.length,
      insufficientVerifierClaims: perClaim.filter((c) => c.insufficientVerifiers).length
    },
    rejectionReason: null
  };
}

/** Fill rejectionReason (kept out of mafcGate to stay declarative). */
export function explainMafcRejection(result) {
  if (result.passed) return null;
  const reasons = [];
  if (!result.claims?.some((claim) => claim.isCore)) reasons.push("لا توجد ادعاءات أساسية خضعت للتحقق متعدد الوكلاء");
  if (result.independence.distinct < MAFC_POLICY.minVerifiers)
    reasons.push(`عدد المدققين المستقلين ${result.independence.distinct} دون الحد ${MAFC_POLICY.minVerifiers}`);
  if (result.coreTextScore < result.policy.textThreshold)
    reasons.push(`درجة مصداقية الادعاءات الأساسية ${result.coreTextScore} دون العتبة ${result.policy.textThreshold}`);
  for (const c of result.claims.filter((x) => x.isCore && !x.passed)) {
    reasons.push(c.insufficientVerifiers
      ? `الادعاء الأساسي «${String(c.text).slice(0, 60)}» بلا عدد كافٍ من المدققين المستقلين`
      : `الادعاء الأساسي «${String(c.text).slice(0, 60)}» درجته ${c.mafc.score} دون ${result.policy.veracityThreshold}`);
  }
  return reasons.join("؛ ") || null;
}
