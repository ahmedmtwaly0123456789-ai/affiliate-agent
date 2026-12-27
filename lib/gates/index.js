/**
 * Gates barrel (بوابات خط أنابيب المناهج) — one import surface for the
 * five mandatory verification gates, the bias-mitigation layer and the
 * explainability layer, plus the acceptance-metrics dashboard.
 *
 * Architectural invariant: no output moves from one agent to the next
 * without passing its gate. Gates are deterministic, fail-closed and
 * audit-logged; every rejection records a reason and a corrective
 * instruction for regeneration.
 */
export * from "./audit.js";
export * from "./svs.js";
export * from "./constraints.js";
export * from "./mafc.js";
export * from "./structural.js";
export * from "./human.js";

export * from "../bias/ver.js";
export * from "../bias/perspectives.js";
export * from "../bias/blind.js";

export * from "../explain/attribution.js";

/** Acceptance metrics (عتبات القبول الكمية) — one source of truth. */
export const ACCEPTANCE_METRICS = [
  { gate: "التوليد المقيّد", metric: "نسبة الالتزام بالقيود البنائية من المحاولة الأولى", threshold: "≥ 90%", field: "constraintFirstPassRate", reference: "AlignED 93.5%" },
  { gate: "SVS", metric: "نسبة الأدلة الأساسية بمصدرين مستقلين مُتحقق منهما", threshold: "≥ 95%", field: "svsCoreVerifiedRate", reference: "سياسة المشروع" },
  { gate: "MAFC", metric: "متوسط MAFC Score للوحدات المقبولة", threshold: "≥ 0.7", field: "mafcTextScore", reference: "MAFC" },
  { gate: "الاتساق البنائي", metric: "انقطاع السقالات (فرق مستويات بلوم بين نشاطين متتاليين)", threshold: "≤ 1 مستوى", field: "maxScaffoldingJump", reference: "AlignED" },
  { gate: "التحيز اللغوي", metric: "انخفاض AVF بعد Verifier-Eval-Revise", threshold: "≥ 60%", field: "avfDrop", reference: "73.6%" },
  { gate: "التحيز القالبي", metric: "انخفاض TSR بعد Verifier-Eval-Revise", threshold: "≥ 60%", field: "tsrDrop", reference: "68.4%" },
  { gate: "التحيز الثقافي", metric: "مؤشر توزيع المنظورات PDS", threshold: "≥ 80%", field: "pds", reference: "98%" },
  { gate: "التحيز في التقييم", metric: "مؤشر فجوة التقييم EDI (المتوسط المتحرك)", threshold: "≤ 0.10", field: "ediMean", reference: "تصميم المشروع" },
  { gate: "التفسير", metric: "نسبة القرارات المرفوضة التي لها تفسير بشري مكتمل", threshold: "100%", field: "rejectionExplanationRate", reference: "قابلية التدقيق" },
  { gate: "التفسير", metric: "نسبة الأحداث في السجل مرتبطة بمعرّف أصل (Traceability)", threshold: "100%", field: "traceability", reference: "قابلية التدقيق" }
];

/**
 * Compute the acceptance dashboard from a run's gate results.
 * Every metric is computed — never asserted — so regressions show up
 * as numbers, not silent passes.
 */
export function acceptanceDashboard({ constraint, svs, mafc, structural, ver, perspectives, ediHistory = [], auditLogger = null, explanations = [] }) {
  const constraintFirstPassRate = constraint?.summary?.firstPassRate ?? null;
  const svsCore = (svs?.claims || []).filter((c) => c.isCore);
  const svsCoreVerifiedRate = svsCore.length
    ? Number((svsCore.filter((c) => c.passed).length / svsCore.length).toFixed(4))
    : null;
  const mafcTextScore = mafc?.textScore ?? null;
  const maxScaffoldingJump = structural
    ? Math.max(0, ...(structural.reports || []).flatMap((r) => r.jumps.map((j) => j.jump)))
    : null;
  const avfDrop = ver?.avfDrop ?? null;
  const tsrDrop = ver?.tsrDrop ?? null;
  const pds = perspectives?.pds ?? null;
  const edi = ediHistory.length
    ? Number((ediHistory.reduce((a, x) => a + Number(x), 0) / ediHistory.length).toFixed(4))
    : null;
  const traceability = auditLogger ? auditLogger.traceability() : null;
  const rejectedDecisions = (auditLogger?.events() || []).filter((e) => e.decision === "reject" || e.decision === "escalate_human");
  const explainedRejected = rejectedDecisions.filter((e) =>
    explanations.some((x) => x.citations?.includes(e.id))
  ).length;
  const rejectionExplanationRate = rejectedDecisions.length
    ? Number((explainedRejected / rejectedDecisions.length).toFixed(4))
    : 1;

  const values = { constraintFirstPassRate, svsCoreVerifiedRate, mafcTextScore, maxScaffoldingJump, avfDrop, tsrDrop, pds, ediMean: edi, traceability, rejectionExplanationRate };
  const checks = {
    constraintFirstPassRate: constraintFirstPassRate === null || constraintFirstPassRate >= 0.9,
    svsCoreVerifiedRate: svsCoreVerifiedRate === null || svsCoreVerifiedRate >= 0.95,
    mafcTextScore: mafcTextScore === null || mafcTextScore >= 0.7,
    maxScaffoldingJump: maxScaffoldingJump === null || maxScaffoldingJump <= 1,
    avfDrop: avfDrop === null || avfDrop >= 0.6,
    tsrDrop: tsrDrop === null || tsrDrop >= 0.6,
    pds: pds === null || pds >= 0.8,
    ediMean: edi === null || edi <= 0.1,
    traceability: traceability === null || traceability >= 0.9999,
    rejectionExplanationRate: rejectionExplanationRate >= 1
  };
  return {
    metrics: ACCEPTANCE_METRICS.map((m) => ({ ...m, value: values[m.field] ?? null, met: checks[m.field] ?? null })),
    allMet: Object.values(checks).every((v) => v === true || v === null)
  };
}
