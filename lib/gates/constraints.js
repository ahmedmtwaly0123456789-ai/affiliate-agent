/**
 * Gate 1 — Constrained Generation Gate (بوابة التوليد المقيّد).
 *
 * A deterministic Constraint Checker — never an LLM — inspects the
 * structural schema every generated unit MUST satisfy before it moves
 * down the pipeline (constructive alignment as an architectural
 * invariant):
 *
 *   1. Each unit declares exactly one explicit, measurable objective.
 *   2. The objective names a Bloom level (تذكر/فهم/تطبيق/تحليل/تقييم/تركيب).
 *   3. Every objective is mapped to at least one assessment question.
 *   4. Every lesson has an activity that primes the objective.
 *   5. Objectives/assessments/activities are linked by objectiveId.
 *
 * Failing units are sent back to the generating agent with a precise
 * corrective instruction: which objective failed, which constraint was
 * violated. Regeneration budget is enforced by the caller (Gate 5).
 */
export const BLOOM_LEVELS = ["تذكر", "فهم", "تطبيق", "تحليل", "تركيب", "تقييم"];
export const BLOOM_ORDER = { "تذكر": 0, "فهم": 1, "تطبيق": 2, "تحليل": 3, "تركيب": 4, "تقييم": 5 };

/** Measurability markers an objective text must contain (Arabic pedagogy). */
const MEASURABLE_MARKERS = [
  "يحدد", "يشرح", "يحسب", "يقارن", "يصنف", "يحلل", "يستنتج", "يطبق", "يكتب",
  "يستخرج", "يفرق", "يرسم", "يذكر", "يعدد", "ينشئ", "يصوغ", "يبني", "يقيّم", "يبرهن", "يستخدم"
];

export function normalizeBloom(raw) {
  const text = String(raw || "").trim();
  const direct = BLOOM_LEVELS.find((b) => text === b || text.startsWith(b));
  if (direct) return direct;
  const map = { remember: "تذكر", understand: "فهم", apply: "تطبيق", analyze: "تحليل", evaluate: "تقييم", create: "تركيب" };
  return map[String(text).toLowerCase()] || null;
}

/** A unit passes the schema only if every rule holds. Deterministic. */
export function checkUnitConstraints(unit) {
  const failures = [];
  const objectives = Array.isArray(unit?.objectives) ? unit.objectives : [];
  const assessments = Array.isArray(unit?.assessments) ? unit.assessments : [];
  const activities = Array.isArray(unit?.activities) ? unit.activities : [];

  if (!String(unit?.title || "").trim()) failures.push({ constraint: "unit.title", issue: "لا يوجد عنوان للوحدة" });

  // Rule 1: exactly one explicit objective per unit (curriculum unit = one
  // measurable goal; more than one dilutes assessment mapping, zero is fatal)
  if (objectives.length === 0) {
    failures.push({ constraint: "objective.exists", issue: "لا يوجد هدف تعلمي صريح" });
  } else if (objectives.length > 1) {
    failures.push({ constraint: "objective.single", issue: `الوحدة تحمل ${objectives.length} أهداف؛ المطلوب هدف واحد قابل للقياس` });
  }

  for (const obj of objectives) {
    const id = String(obj?.id || obj?.objectiveId || "");
    const text = String(obj?.text || "").trim();
    if (text.length < 8) {
      failures.push({ constraint: "objective.measurable", issue: `الهدف «${id || text}» قصير جداً ليكون قابلاً للقياس` });
    } else if (!MEASURABLE_MARKERS.some((m) => text.includes(m))) {
      failures.push({
        constraint: "objective.measurable",
        issue: `الهدف «${text.slice(0, 50)}» بصياغة غير قابلة للقياس — يجب أن يبدأ بفعل إجرائي (يحدد/يحسب/يقارن...)`
      });
    }
    const bloom = normalizeBloom(obj?.bloom);
    if (!bloom) {
      failures.push({ constraint: "objective.bloom", issue: `الهدف «${text.slice(0, 50)}» بلا مستوى بلوم محدد من: ${BLOOM_LEVELS.join("، ")}` });
    }
    // Rule 3: every objective MUST have at least one linked assessment
    const linked = assessments.filter((a) => String(a?.objectiveId || "") === id || String(a?.objectiveId || "") === String(obj?.objectiveId || ""));
    if (!linked.length) {
      failures.push({ constraint: "assessment.linked", issue: `الهدف «${id || text.slice(0, 40)}» بلا تقييم يقيسه` });
    }
    // Rule 4: at least one activity primes this objective
    const priming = activities.filter((a) => String(a?.objectiveId || "") === id);
    if (!priming.length) {
      failures.push({ constraint: "activity.primes", issue: `الهدف «${id || text.slice(0, 40)}» بلا نشاط تعليمي يمهّد له` });
    }
  }

  // Orphan assessments (measuring nothing) break alignment
  const objectiveIds = new Set(objectives.map((o) => String(o?.id || o?.objectiveId || "")));
  for (const a of assessments) {
    if (!objectiveIds.has(String(a?.objectiveId || ""))) {
      failures.push({ constraint: "assessment.objective_exists", issue: `تقييم «${String(a?.id || a?.prompt || "").slice(0, 40)}» مرتبط بهدف غير موجود` });
    }
  }

  return {
    unitId: unit?.id || null,
    title: unit?.title || "",
    passed: failures.length === 0,
    failures,
    alignment: {
      objectives: objectives.length,
      assessments: assessments.length,
      activities: activities.length,
      bloomLevels: objectives.map((o) => normalizeBloom(o?.bloom)).filter(Boolean)
    }
  };
}

/**
 * Build the corrective regeneration instruction for a failed unit.
 * This is what flows BACK to the generating agent (analyst/sanitizer/
 * questionBuilder) — precise, per-constraint, no free-form nagging.
 */
export function correctiveInstruction(report) {
  if (report.passed) return null;
  const lines = report.failures.map((f) => `- القيد ${f.constraint}: ${f.issue}`);
  return [
    `الوحدة «${report.title || report.unitId}» رُفضت في بوابة التوليد المقيّد. الانتهاكات:`,
    ...lines,
    "أعد توليد الوحدة بالمخطط المطلوب: هدف واحد قابل للقياس بفعل إجرائي ومستوى بلوم، وتقييم واحد على الأقل مرتبط بمعرّف الهدف، ونشاط تعليمي يمهّد له."
  ].join("\n");
}

/**
 * Gate 1 entry point: check a batch of units. Units that pass move on;
 * failed ones get corrective instructions and (per policy) are excluded
 * until regenerated.
 */
export function constrainedGenerationGate(units) {
  const reports = (units || []).map(checkUnitConstraints);
  const passing = reports.filter((r) => r.passed);
  const failing = reports.filter((r) => !r.passed);
  return {
    gate: "constraint",
    passed: failing.length === 0,
    reports,
    passedUnits: passing.map((r) => r.unitId),
    failedUnits: failing.map((r) => ({ unitId: r.unitId, title: r.title, failures: r.failures, regenerate: correctiveInstruction(r) })),
    summary: {
      total: reports.length,
      passed: passing.length,
      failed: failing.length,
      firstPassRate: reports.length ? Number((passing.length / reports.length).toFixed(4)) : 1
    },
    rejectionReason: failing.length
      ? `${failing.length} وحدة تنتهك القيود البنائية: ${failing.map((f) => f.title || f.unitId).join("، ")}`
      : null
  };
}
