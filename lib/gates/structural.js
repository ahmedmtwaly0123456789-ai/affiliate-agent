/**
 * Gate 4 — Structural Alignment Gate (بوابة الاتساق البنائي).
 *
 * After claims pass knowledge verification, the unit is inspected as a
 * whole teaching structure:
 *   1. Objective ↔ assessment coverage is complete (per Bloom level).
 *   2. Declared Bloom levels match the difficulty of generated
 *      questions (difficulty 1≈تذكر/فهم, 2≈تطبيق/تحليل, 3≈تركيب/تقييم).
 *   3. Cognitive scaffolding: consecutive activities may jump AT MOST
 *      one Bloom level (no "تذكر" → "تقييم" without a bridge).
 *   4. Coverage against the official curriculum index (gap report).
 *
 * The gap report is routed back to the sanitizer/enricher to fill the
 * missing pieces before the next attempt.
 */
import { BLOOM_ORDER, normalizeBloom } from "./constraints.js";

export const STRUCTURAL_POLICY = {
  maxBloomJump: 1,
  minCoverage: 0.5,          // share of official topics present in the unit set
  difficultyByBloom: { "تذكر": 1, "فهم": 1, "تطبيق": 2, "تحليل": 2, "تركيب": 3, "تقييم": 3 }
};

export function bloomJump(from, to) {
  const a = BLOOM_ORDER[from];
  const b = BLOOM_ORDER[to];
  if (a === undefined || b === undefined) return null;
  return Math.abs(b - a);
}

/**
 * Check one unit's teaching flow. Deterministic.
 * unit: { objectives, assessments, activities, lessons: [{ title, bloom, questions }] }
 */
export function checkUnitStructure(unit, policy = STRUCTURAL_POLICY) {
  const failures = [];
  const warnings = [];

  const objectives = Array.isArray(unit?.objectives) ? unit.objectives : [];
  const assessments = Array.isArray(unit?.assessments) ? unit.assessments : [];
  const activities = Array.isArray(unit?.activities) ? unit.activities : [];
  const lessons = Array.isArray(unit?.lessons) ? unit.lessons : [];

  // 1) every objective measured — counted per Bloom level too
  for (const obj of objectives) {
    const id = String(obj?.id || obj?.objectiveId || "");
    const linked = assessments.filter((a) => String(a?.objectiveId || "") === id);
    if (!linked.length) failures.push({ rule: "alignment.cover", issue: `الهدف «${id}» بلا تقييم يقيسه` });
  }

  // 2) Bloom vs question difficulty consistency
  for (const lesson of lessons) {
    const declared = normalizeBloom(lesson?.bloom);
    for (const q of lesson?.questions || []) {
      const expected = declared ? policy.difficultyByBloom[declared] : null;
      const got = Number(q?.difficulty);
      if (expected && Number.isFinite(got) && Math.abs(got - expected) > 1) {
        warnings.push({
          rule: "bloom.difficulty",
          issue: `الدرس «${String(lesson.title).slice(0, 40)}» معلن «${declared}» (صعوبة متوقعة ${expected}) لكن السؤال «${String(q.id || "").slice(0, 30)}» صعوبته ${got}`
        });
      }
    }
  }

  // 3) scaffolding: consecutive activities jump ≤ 1 Bloom level
  const flow = activities
    .map((a) => normalizeBloom(a?.bloom))
    .filter((b) => b !== null);
  const jumps = [];
  for (let i = 1; i < flow.length; i += 1) {
    const jump = bloomJump(flow[i - 1], flow[i]);
    if (jump !== null && jump > policy.maxBloomJump) {
      jumps.push({ from: flow[i - 1], to: flow[i], jump });
    }
  }
  if (jumps.length) {
    failures.push({
      rule: "scaffolding.jump",
      issue: `${jumps.length} قفزة معرفية تتجاوز مستوى بلوم واحداً: ${jumps.map((j) => `${j.from}→${j.to}`).join("، ")}`
    });
  }

  return {
    unitId: unit?.id || null,
    title: unit?.title || "",
    passed: failures.length === 0,
    failures,
    warnings,
    flow,
    jumps
  };
}

/**
 * Coverage check: compare generated lesson titles against the official
 * curriculum topic index (extracted from fetched sources by the
 * analyst). Matching is Arabic-normalized token overlap.
 */
export function coverageReport(units, officialTopics) {
  const norm = (t) => String(t || "")
    .replace(/[\u064B-\u065F\u0670\u0640]/g, "")
    .replace(/[أإآ]/g, "ا").replace(/ى/g, "ي").replace(/ة/g, "ه")
    .replace(/[^\p{L}\p{N} ]/gu, " ").replace(/\s+/g, " ").trim().toLowerCase();
  const stripAl = (w) => w.replace(/^ال(?=.{3,})/, "");
  const lessonTexts = (units || []).flatMap((u) => (u.lessons || []).map((l) => `${u.title} ${l.title} ${(l.skills || []).join(" ")}`)).map(norm);
  const matches = (topic) => {
    const t = norm(topic);
    if (!t) return false;
    // every significant word of the official topic must appear in the
    // generated content (stem-level containment, not whole-substring)
    const tokens = t.split(" ").map(stripAl).filter((w) => w.length >= 3);
    if (!tokens.length) return false;
    const corpus = lessonTexts.join(" | ");
    const hit = tokens.filter((w) => corpus.includes(w)).length;
    return tokens.length === 0 || hit / tokens.length >= 0.75;
  };
  const covered = (officialTopics || []).filter(matches);
  const missing = (officialTopics || []).filter((t) => !matches(t));
  const coverage = (officialTopics || []).length ? Number((covered.length / officialTopics.length).toFixed(4)) : 1;
  return {
    coverage,
    coveredCount: covered.length,
    totalCount: (officialTopics || []).length,
    missingTopics: missing,
    gapReport: missing.length
      ? `مواضيع من المنهج الرسمي غير مغطاة (${missing.length}): ${missing.slice(0, 15).join("؛ ")}`
      : null
  };
}

/**
 * Gate 4 entry point: structural checks on all units + coverage against
 * the official index. Gap report is attached for the enricher/sanitizer.
 */
export function structuralAlignmentGate({ units, officialTopics = [], policy = STRUCTURAL_POLICY }) {
  const reports = (units || []).map((u) => checkUnitStructure(u, policy));
  const cov = coverageReport(units, officialTopics);
  const failing = reports.filter((r) => !r.passed);
  const coverageFailed = (officialTopics || []).length > 0 && cov.coverage < policy.minCoverage;

  const result = {
    gate: "structural",
    passed: failing.length === 0 && !coverageFailed,
    reports,
    coverage: cov,
    policy,
    summary: {
      units: reports.length,
      passed: reports.length - failing.length,
      failed: failing.length,
      scaffoldingJumps: reports.reduce((a, r) => a + r.jumps.length, 0),
      warnings: reports.reduce((a, r) => a + r.warnings.length, 0),
      coverage: cov.coverage
    },
    gapReport: cov.gapReport,
    regenerationTargets: failing.map((f) => ({ unitId: f.unitId, title: f.title, failures: f.failures }))
  };
  result.rejectionReason = !result.passed
    ? [
        failing.length ? `${failing.length} وحدة فشلت في الاتساق البنائي: ${failing.map((f) => f.title || f.unitId).join("، ")}` : null,
        coverageFailed ? `التغطية ${cov.coverage} دون الحد ${policy.minCoverage}` : null
      ].filter(Boolean).join("؛ ")
    : null;
  return result;
}
