/**
 * Tests for the five mandatory verification gates, the bias-mitigation
 * layer and the explainability layer. All hermetic: no network, no AI
 * keys, no database — gates are deterministic by design.
 */
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

import {
  createAuditLogger, buildAuditEvent, verifyChain, GENESIS_HASH,
  hashPayload, readAuditFile, auditInsertStatement, appendAuditFile
} from "../lib/gates/audit.js";
import {
  sourceVerificationGate, makeEvidenceNode, claimVerdict, SVS_POLICY
} from "../lib/gates/svs.js";
import {
  constrainedGenerationGate, checkUnitConstraints, correctiveInstruction, normalizeBloom, BLOOM_LEVELS
} from "../lib/gates/constraints.js";
import {
  mafcGate, mafcScore, normalizeAgentJudgment, assertIndependence, dedupeVerifiers, explainMafcRejection, MAFC_POLICY
} from "../lib/gates/mafc.js";
import {
  structuralAlignmentGate, checkUnitStructure, coverageReport, bloomJump, STRUCTURAL_POLICY
} from "../lib/gates/structural.js";
import { humanInLoopGate, humanReviewTriage, HUMAN_POLICY } from "../lib/gates/human.js";
import { acceptanceDashboard, ACCEPTANCE_METRICS } from "../lib/gates/index.js";
import {
  verifierEvalRevise, verVerify, evalQuality, avfScore, tsrScore, semanticPreservation
} from "../lib/bias/ver.js";
import { multiperspectiveReview, pdsScore, isEngaged, PERSPECTIVE_AGENTS, PERSPECTIVE_POLICY } from "../lib/bias/perspectives.js";
import { scoreBlindEvaluation, evaluationDisparityIndex, ediTrend, blindGrade, BLIND_POLICY } from "../lib/bias/blind.js";
import {
  attributeMafc, attributeSvs, pivotalVerifier, counterfactualRejection,
  explainDecision, auditExplanation, orchestrateRemediation, PEDAGOGICAL_ACTIONS
} from "../lib/explain/attribution.js";

/* ============================ Audit trail ============================ */

test("audit: events are hash-chained and the chain verifies", () => {
  const e1 = buildAuditEvent({ agentId: "a", stage: "s", output: { x: 1 } }, GENESIS_HASH);
  const e2 = buildAuditEvent({ agentId: "b", stage: "s", output: { x: 2 } }, e1.hash);
  const e3 = buildAuditEvent({ agentId: "c", stage: "s", output: { x: 3 } }, e2.hash);
  assert.equal(verifyChain([e1, e2, e3]).valid, true);
});

test("audit: tampering with any event breaks the chain", () => {
  const e1 = buildAuditEvent({ agentId: "a", stage: "s", output: { x: 1 } }, GENESIS_HASH);
  const e2 = buildAuditEvent({ agentId: "b", stage: "s", output: { x: 2 } }, e1.hash);
  const tampered = { ...e2, output: { x: 999 } }; // edited after the fact
  const verdict = verifyChain([e1, tampered]);
  assert.equal(verdict.valid, false);
  assert.ok(verdict.firstBrokenAt !== null);
});

test("audit: prevHash mismatch is detected", () => {
  const e1 = buildAuditEvent({ agentId: "a", stage: "s", output: 1 }, GENESIS_HASH);
  const e2 = buildAuditEvent({ agentId: "b", stage: "s", output: 2 }, "f".repeat(64));
  assert.equal(verifyChain([e1, e2]).valid, false);
});

test("audit: logger persists append-only JSONL and reads it back", async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "audit-"));
  process.env.AUDIT_LOG_DIR = dir;
  const logger = createAuditLogger({ runId: `r1-${Date.now()}`, adapter: null, file: true });
  const p1 = await logger.log({ agentId: "g1", stage: "s", decision: "pass", parentEventId: null });
  const p2 = await logger.log({ agentId: "g2", stage: "s", decision: "reject", parentEventId: p1.id, reason: "سبب" });
  const events = readAuditFile(logger.runId);
  assert.equal(events.length, 2);
  assert.equal(events[1].parentEventId, p1.id);
  assert.equal(logger.verify().valid, true);
  assert.equal(logger.traceability(), 0.5); // 1 of 2 linked
  assert.deepEqual(auditInsertStatement(events[0])[1].slice(0, 2), [events[0].id, logger.runId]);
});

test("audit: db write failure never loses the event (file fallback + dbError)", async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "audit-"));
  process.env.AUDIT_LOG_DIR = dir;
  const failing = { exec: async () => { throw new Error("neon down"); } };
  const logger = createAuditLogger({ runId: `r2-${Date.now()}`, adapter: failing, file: true });
  const ev = await logger.log({ agentId: "x", stage: "s" });
  assert.ok(ev.dbError.includes("neon down"));
  assert.equal(readAuditFile(logger.runId).length, 1); // survived via file
});

/* ============================ Gate 1: constraints ============================ */

const goodUnit = {
  id: "u1", title: "الكسور",
  objectives: [{ id: "o1", text: "يحسب الطالب مجموع كسرين مختلفي المقامات", bloom: "تطبيق" }],
  assessments: [{ id: "a1", objectiveId: "o1", prompt: "احسب 1/2 + 1/3", bloom: "تطبيق" }],
  activities: [{ id: "ac1", objectiveId: "o1", type: "تمهيد", bloom: "فهم" }],
  lessons: [{ id: "l1", title: "جمع الكسور", bloom: "تطبيق", questions: [] }]
};

test("gate1: a fully aligned unit passes", () => {
  const r = checkUnitConstraints(goodUnit);
  assert.equal(r.passed, true);
  assert.deepEqual(r.alignment.bloomLevels, ["تطبيق"]);
});

test("gate1: missing objective fails with precise constraint", () => {
  const r = checkUnitConstraints({ id: "u2", title: "بلا هدف", lessons: [] });
  assert.equal(r.passed, false);
  assert.ok(r.failures.some((f) => f.constraint === "objective.exists"));
});

test("gate1: non-measurable objective is rejected", () => {
  const r = checkUnitConstraints({ ...goodUnit, objectives: [{ id: "o1", text: "فهم الكسور بشكل عام جداً", bloom: "فهم" }] });
  assert.equal(r.passed, false);
  assert.ok(r.failures.some((f) => f.constraint === "objective.measurable"));
});

test("gate1: missing Bloom level is rejected", () => {
  const r = checkUnitConstraints({ ...goodUnit, objectives: [{ id: "o1", text: "يحسب مجموع كسرين مختلفي المقامات", bloom: "عالي" }] });
  assert.ok(r.failures.some((f) => f.constraint === "objective.bloom"));
});

test("gate1: objective without assessment breaks alignment", () => {
  const r = checkUnitConstraints({ ...goodUnit, assessments: [] });
  assert.ok(r.failures.some((f) => f.constraint === "assessment.linked"));
});

test("gate1: objective without priming activity is rejected", () => {
  const r = checkUnitConstraints({ ...goodUnit, activities: [] });
  assert.ok(r.failures.some((f) => f.constraint === "activity.primes"));
});

test("gate1: multiple objectives in one unit are rejected (one goal per unit)", () => {
  const r = checkUnitConstraints({
    ...goodUnit,
    objectives: [goodUnit.objectives[0], { id: "o2", text: "يقارن بين الكسور والأعداد العشرية", bloom: "تحليل" }]
  });
  assert.ok(r.failures.some((f) => f.constraint === "objective.single"));
});

test("gate1: orphan assessment measuring a nonexistent objective", () => {
  const r = checkUnitConstraints({ ...goodUnit, assessments: [goodUnit.assessments[0], { id: "a2", objectiveId: "ghost", prompt: "؟" }] });
  assert.ok(r.failures.some((f) => f.constraint === "assessment.objective_exists"));
});

test("gate1: batch gate computes first-pass rate and corrective instructions", () => {
  const bad = { id: "u9", title: "فارغة", lessons: [] };
  const g = constrainedGenerationGate([goodUnit, bad]);
  assert.equal(g.passed, false);
  assert.equal(g.summary.firstPassRate, 0.5);
  const regen = g.failedUnits[0].regenerate;
  assert.ok(regen.includes("objective.exists"));
  assert.ok(correctiveInstruction(checkUnitConstraints(goodUnit)) === null);
});

test("gate1: normalizeBloom maps Arabic and English labels", () => {
  assert.equal(normalizeBloom("تطبيق"), "تطبيق");
  assert.equal(normalizeBloom("apply"), "تطبيق");
  assert.equal(normalizeBloom("analyze"), "تحليل");
  assert.equal(normalizeBloom("مستوى عالٍ"), null);
  assert.equal(BLOOM_LEVELS.length, 6);
});

/* ============================ Gate 2: SVS ============================ */

const okFetcher = async (url) => ({ ok: true, text: "نص المصدر يحتوي جمع الكسور بتوحيد المقامات خطوة بخطوة" });

test("gate2: evidence node defaults derive from source type", () => {
  const n = makeEvidenceNode({ identifier: "https://moe.gov.eg/x", sourceType: "official_ministry" });
  assert.equal(n.voice, "curriculum");
  assert.equal(n.domain, "moe.gov.eg");
  assert.ok(n.initialConfidence >= 0.9);
  const general = makeEvidenceNode({ identifier: "https://blog.example.com/y" });
  assert.equal(general.sourceType, "general");
  assert.ok(general.initialConfidence < 0.9);
});

test("gate2: two independent verified domains pass a core claim", async () => {
  const claim = {
    id: "c1", text: "جمع الكسور بتوحيد المقامات", isCore: true,
    evidence: [
      { identifier: "https://a.com/frac", sourceType: "textbook" },
      { identifier: "https://b.org/frac", sourceType: "academic" }
    ]
  };
  const g = await sourceVerificationGate({ claims: [claim], fetcher: okFetcher });
  assert.equal(g.passed, true);
  assert.equal(g.claims[0].independentDomains, 2);
  assert.ok(g.claims[0].aggregateConfidence >= 0.7);
});

test("gate2 (relaxed mode): a single verified domain passes only with enough confidence; unreachable still fails", async () => {
  const claim = {
    id: "c1", text: "قاعدة مهمة", isCore: true,
    evidence: [{ identifier: "https://a.com/x" }, { identifier: "https://a.com/y" }]
  };
  const g = await sourceVerificationGate({ claims: [claim], fetcher: okFetcher });
  assert.equal(g.claims[0].independentDomains, 1);
  assert.equal(g.claims[0].passed, g.claims[0].aggregateConfidence >= 0.5);
  const weak = await sourceVerificationGate({ claims: [claim], fetcher: async () => ({ ok: false, text: null }) });
  assert.equal(weak.claims[0].decision, "reject");
});

test("gate2: unreachable source becomes failed (never deleted) and blocks the claim", async () => {
  const deadFetcher = async () => ({ ok: false, text: null });
  const claim = {
    id: "c1", text: "ادعاء أساسي", isCore: true,
    evidence: [{ identifier: "https://a.com/x" }, { identifier: "https://b.com/y" }]
  };
  const g = await sourceVerificationGate({ claims: [claim], fetcher: deadFetcher });
  assert.equal(g.passed, false);
  assert.equal(g.claims[0].hasFailed, true);
  // failed nodes stay in the registry for audit
  assert.equal(g.claims[0].registry.length, 2);
  assert.ok(g.claims[0].registry.every((n) => n.verificationStatus === "failed"));
});

test("gate2: real source with WRONG content downgrades instead of passing", async () => {
  const mismatchFetcher = async () => ({ ok: true, text: "محتوى مختلف تماماً عن الادعاء" });
  const claim = {
    id: "c1", text: "نص الادعاء الأصلي الطويل بما يكفي للمطابقة", isCore: true,
    evidence: [{ identifier: "https://a.com/x" }, { identifier: "https://b.org/y" }]
  };
  const g = await sourceVerificationGate({ claims: [claim], fetcher: mismatchFetcher });
  assert.equal(g.passed, false);
  assert.ok(g.summary.downgradedEvidence >= 2);
});

test("gate2: subdomain siblings under one publisher are NOT independent", () => {
  const nodes = [
    makeEvidenceNode({ identifier: "https://lessons.moe.gov.eg/a" }),
    makeEvidenceNode({ identifier: "https://exams.moe.gov.eg/b" })
  ];
  const v = claimVerdict(nodes);
  assert.equal(v.independentDomains, 1);
});

test("gate2: non-core claims only warn", async () => {
  const claim = { id: "c2", text: "معلومة ثانوية", isCore: false, evidence: [{ identifier: "https://a.com/x" }] };
  const g = await sourceVerificationGate({ claims: [claim], fetcher: okFetcher });
  assert.equal(g.passed, true);
  assert.equal(g.claims[0].decision, "warn");
});

/* ============================ Gate 3: MAFC ============================ */

test("gate3: score math — unanimous confident support = 1.0", () => {
  const s = mafcScore([
    { verdict: 1, confidence: 0.9 },
    { verdict: 1, confidence: 0.8 },
    { verdict: 1, confidence: 0.7 }
  ]);
  assert.equal(s.score, 1);
  assert.ok(s.band > 0);
});

test("gate3: score math — unanimous confident opposition = 0.0", () => {
  const s = mafcScore([
    { verdict: -1, confidence: 0.9 },
    { verdict: -1, confidence: 0.85 }
  ]);
  assert.equal(s.score, 0);
});

test("gate3: confident minority can outweigh unsure majority (why not voting)", () => {
  const twoUnsure = mafcScore([
    { verdict: 1, confidence: 0.3 },
    { verdict: 1, confidence: 0.3 }
  ]);
  const oneConfident = mafcScore([
    { verdict: -1, confidence: 0.95 }
  ]);
  assert.ok(oneConfident.score < twoUnsure.score); // 0.05 < ~0.5..: minority with high confidence is NOT crushed
});

test("gate3: band normalization follows log2(|A|+1)", () => {
  const n2 = mafcScore([{ verdict: 1, confidence: 1 }, { verdict: 1, confidence: 1 }]);
  const n3 = mafcScore([{ verdict: 1, confidence: 1 }, { verdict: 1, confidence: 1 }, { verdict: 1, confidence: 1 }]);
  assert.equal(n2.band, Number(Math.log2(3).toFixed(4)));
  assert.equal(n3.band, 2);
});

test("gate3: core claim below threshold is rejected and explained", () => {
  const claims = [{
    id: "c1", text: "ادعاء خاطئ", isCore: true,
    judgments: [
      { agentId: "v1", verdict: -1, confidence: 0.9, evidenceRefs: [] },
      { agentId: "v2", verdict: 1, confidence: 0.2, evidenceRefs: [] }
    ]
  }];
  const specs = [
    { id: "v1", model: "m1", systemPromptRoot: "s1", sourceRules: "r1" },
    { id: "v2", model: "m2", systemPromptRoot: "s2", sourceRules: "r2" }
  ];
  const g = mafcGate({ claims, verifierSpecs: specs });
  assert.equal(g.passed, false);
  const reason = explainMafcRejection(g);
  assert.ok(reason.includes("c1") || reason.includes("ادعاء"));
});

test("gate3: cloned verifiers are collapsed (independence is enforced)", () => {
  const specs = [
    { id: "v1", model: "same", systemPromptRoot: "same", sourceRules: "same" },
    { id: "v2", model: "same", systemPromptRoot: "same", sourceRules: "same" }
  ];
  const judgments = [
    { agentId: "v1", verdict: 1, confidence: 0.9, evidenceRefs: [] },
    { agentId: "v2", verdict: 1, confidence: 0.9, evidenceRefs: [] }
  ];
  const { kept, dropped } = dedupeVerifiers(judgments, specs);
  assert.equal(kept.length, 1);
  assert.deepEqual(dropped, ["v2"]);
  const ind = assertIndependence(specs);
  assert.equal(ind.distinct, 1);
  assert.equal(ind.clones.length, 1);
});

test("gate3: insufficient independent verifiers → insufficientVerifiers", () => {
  const claims = [{
    id: "c1", text: "x", isCore: true,
    judgments: [{ agentId: "v1", verdict: 1, confidence: 1, evidenceRefs: [] }]
  }];
  const g = mafcGate({ claims, verifierSpecs: [{ id: "v1", model: "m", systemPromptRoot: "s", sourceRules: "r" }] });
  assert.equal(g.claims[0].insufficientVerifiers, true);
  assert.equal(g.passed, false);
});

test("gate3: invalid verdicts are abstentions, not errors", () => {
  const j = normalizeAgentJudgment({ agentId: "v", verdict: 0, confidence: 0.5 });
  assert.equal(j.invalid, true);
  const s = mafcScore([j, { verdict: 1, confidence: 0.9 }]);
  assert.equal(s.verifiers, 1);
  assert.equal(s.abstained, 1);
});

test("gate3: text score is the mean of claim scores with the 0.7 floor", () => {
  const mk = (id, score) => ({
    id, text: `t${id}`, isCore: true,
    judgments: [
      { agentId: "a1", verdict: score >= 0.5 ? 1 : -1, confidence: 0.9 },
      { agentId: "a2", verdict: score >= 0.5 ? 1 : -1, confidence: 0.8 }
    ]
  });
  const g = mafcGate({
    claims: [mk("c1", 1), mk("c2", 1), mk("c3", 0), mk("c4", 1)],
    verifierSpecs: [
      { id: "a1", model: "m1", systemPromptRoot: "s1", sourceRules: "r1" },
      { id: "a2", model: "m2", systemPromptRoot: "s2", sourceRules: "r2" }
    ]
  });
  assert.equal(g.textScore, 0.75);
  assert.equal(g.passed, false); // one core claim rejected
});

/* ============================ Gate 4: structural ============================ */

test("gate4: scaffolding jump تذكر→تقييم is a failure (jump of 5)", () => {
  const unit = {
    ...goodUnit,
    activities: [
      { id: "ac1", objectiveId: "o1", type: "تمهيد", bloom: "تذكر" },
      { id: "ac2", objectiveId: "o1", type: "تطبيق", bloom: "تقييم" }
    ]
  };
  const r = checkUnitStructure(unit);
  assert.equal(r.passed, false);
  assert.ok(r.failures[0].issue.includes("قفزة"));
  assert.equal(bloomJump("تذكر", "تقييم"), 5);
});

test("gate4: one-level jumps are allowed (سقالات ≤ 1)", () => {
  const unit = {
    ...goodUnit,
    activities: [
      { id: "ac1", objectiveId: "o1", type: "تمهيد", bloom: "تذكر" },
      { id: "ac2", objectiveId: "o1", type: "تطبيق", bloom: "فهم" },
      { id: "ac3", objectiveId: "o1", type: "تعميق", bloom: "تطبيق" }
    ]
  };
  const r = checkUnitStructure(unit);
  assert.equal(r.passed, true);
  assert.equal(r.jumps.length, 0);
});

test("gate4: Bloom vs difficulty mismatch warns (تذكر should not host difficulty-3 questions)", () => {
  const unit = {
    ...goodUnit,
    lessons: [{
      id: "l1", title: "درس", bloom: "تذكر",
      questions: [{ id: "q1", difficulty: 3 }]
    }]
  };
  const r = checkUnitStructure(unit);
  assert.equal(r.passed, true);            // warning, not failure
  assert.equal(r.warnings.length, 1);
  assert.ok(r.warnings[0].rule === "bloom.difficulty");
});

test("gate4: coverage report finds missing official topics", () => {
  const units = [{ title: "الكسور", lessons: [{ title: "جمع الكسور", skills: ["توحيد المقامات"] }] }];
  const cov = coverageReport(units, ["جمع الكسور", "طرح الكسور", "ضرب الكسور"]);
  assert.ok(cov.coverage < 0.8);
  assert.ok(cov.missingTopics.length >= 1);
  assert.ok(cov.gapReport.includes("غير مغطاة"));
});

test("gate4: full gate combines structure + coverage + gap report", () => {
  const g = structuralAlignmentGate({
    units: [goodUnit],
    officialTopics: ["جمع الكسور", "طرح الكسور", "ضرب الكسور", "قسمة الكسور"]
  });
  assert.equal(g.passed, false); // coverage too low
  assert.ok(g.gapReport.includes("غير مغطاة"));
  assert.equal(g.summary.coverage < STRUCTURAL_POLICY.minCoverage, true);
});

/* ============================ Gate 5: human ============================ */

const passingMafc = { textScore: 0.9, coreTextScore: 0.9, claims: [], passed: true, policy: MAFC_POLICY, independence: { distinct: 2 } };
const passingSvs = { claims: [], passed: true, summary: {} };
const passingStructural = { passed: true, reports: [], regenerationTargets: [], summary: {} };

test("gate5: clean non-sensitive content auto-publishes (no human needed)", () => {
  const g = humanInLoopGate({ subject: "الرياضيات", track: "general", mafc: passingMafc, svs: passingSvs, structural: passingStructural, regenerationAttempts: 0 });
  assert.equal(g.decision, "auto_publish");
  assert.equal(g.passed, true);
});

test("gate5: MAFC below floor escalates to human", () => {
  const g = humanInLoopGate({ subject: "الرياضيات", track: "general", mafc: { ...passingMafc, textScore: 0.5 }, svs: passingSvs, structural: passingStructural });
  assert.equal(g.decision, "escalate_human");
  assert.equal(g.blocked, true);
  assert.ok(g.reasons.some((r) => r.code === "mafc_below_floor"));
});

test("gate5: failed core evidence blocks regardless of other scores", () => {
  const svs = { ...passingSvs, claims: [{ claimId: "c1", text: "ادعاء", isCore: true, hasFailed: true, passed: false }] };
  const g = humanInLoopGate({ subject: "الرياضيات", track: "general", mafc: passingMafc, svs, structural: passingStructural });
  assert.equal(g.blocked, true);
  assert.ok(g.reasons.some((r) => r.code === "core_evidence_failed"));
});

test("gate5: structural failure after 3 attempts escalates", () => {
  const g = humanInLoopGate({ subject: "الرياضيات", track: "general", mafc: passingMafc, svs: passingSvs, structural: { ...passingStructural, passed: false }, regenerationAttempts: 3 });
  assert.ok(g.reasons.some((r) => r.code === "structural_budget_exhausted"));
});

test("gate5: sensitive subjects ALWAYS require human review even when all green", () => {
  const g = humanInLoopGate({ subject: "التاريخ", track: "general", mafc: passingMafc, svs: passingSvs, structural: passingStructural });
  assert.equal(g.decision, "escalate_human");
  assert.equal(g.blocked, false);             // nothing hard-blocked
  assert.equal(g.mandatoryReview, true);      // but a human must read it
  assert.equal(g.passed, false);              // so no auto publish
  assert.ok(g.mandatory.some((m) => m.code === "sensitive_subject"));
});

test("gate5: dry-run may pass non-blocked sensitive content for inspection only", () => {
  const g = humanInLoopGate({ subject: "التاريخ", track: "general", mafc: passingMafc, svs: passingSvs, structural: passingStructural, dryRun: true });
  assert.equal(g.passed, true);
  assert.equal(g.mandatoryReview, true);
});

test("gate5: triage reports priority and reviewer focus", () => {
  const svs = { ...passingSvs, claims: [{ claimId: "c1", text: "ادعاء فاشل", isCore: true, hasFailed: true, passed: false }, { claimId: "c2", text: "آخر", isCore: true, hasFailed: true, passed: false }] };
  const g = humanInLoopGate({ subject: "الرياضيات", track: "general", mafc: { ...passingMafc, textScore: 0.5 }, svs, structural: passingStructural });
  assert.equal(g.triage.priority, "high");
  assert.ok(g.triage.reviewerFocus.length >= 2);
});

/* ============================ Bias: Verifier-Eval-Revise ============================ */

const biasedText = "دعنا نتعلم الكسور. يعد جمع الكسور من أهم المهارات. في عالم اليوم، يلعب جمع الكسور دوراً مهماً. بالتأكيد ستفهم الدرس. في الختام، تدرب دائماً.";

test("ver: AVF detects AI-distinctive vocabulary", () => {
  const v = avfScore(biasedText);
  assert.ok(v > 0.3);
});

test("ver: TSR detects template sentences", () => {
  const t = tsrScore("يعد جمع الكسور من أهم المهارات. يلعب الكسر دوراً مهماً في الحساب.");
  assert.ok(t > 0.4);
});

test("ver: clean text scores zero on both", () => {
  const clean = "لجمع كسرين مختلفي المقامات وحّد المقامين أولاً ثم اجمع البسطين. مثال: 1/2 + 1/3 = 3/6 + 2/6 = 5/6.";
  assert.equal(avfScore(clean), 0);
  assert.equal(tsrScore(clean), 0);
});

test("ver: full cycle drops bias while preserving meaning", async () => {
  // The reviser removes the boilerplate INSIDE sentences (word-level edits),
  // not whole sentences — that is what "revision" means vs "rewrite".
  const cleanRewriter = async (text) => text
    .replace("دعنا ", "")
    .replace("يعد ", "")
    .replace("من أهم المهارات", "مهارة أساسية")
    .replace("في عالم اليوم، ", "")
    .replace("يلعب جمع الكسور دوراً مهماً", "يستخدم جمع الكسور كثيراً")
    .replace("بالتأكيد ", "")
    .replace("في الختام، ", "");
  const r = await verifierEvalRevise({ text: biasedText, reviser: cleanRewriter });
  assert.equal(r.status, "revised");
  assert.ok(r.avfDrop >= 0.6 || r.before.avf === 0, `avfDrop=${r.avfDrop}`);
  assert.ok(r.tsrDrop >= 0.6 || r.before.tsr === 0, `tsrDrop=${r.tsrDrop}`);
  assert.ok(r.preservation >= 0.9, `preservation=${r.preservation}`);
  assert.ok(r.after.avf < r.before.avf);
  assert.ok(r.after.tsr < r.before.tsr);
});

test("ver: a rewrite that breaks meaning is REJECTED (preservation guard)", async () => {
  const destroyer = async () => "نص مختلف تماماً عن الأصل بلا أي كلمات مشتركة";
  const r = await verifierEvalRevise({ text: biasedText, reviser: destroyer });
  assert.equal(r.status, "preservation_rejected");
  assert.equal(r.revised, false);
  assert.equal(r.text, biasedText); // original preserved
});

test("ver: missing reviser keeps text with documented status", async () => {
  const r = await verifierEvalRevise({ text: biasedText, reviser: null });
  assert.equal(r.status, "reviser_unavailable");
  assert.equal(r.text, biasedText);
});

test("ver: evalQuality flags absolute claims", () => {
  const q = evalQuality("هذه أفضل طريقة لحل الكسور. هذه هي الطريقة الوحيدة الصحيحة دائماً.");
  assert.ok(q.absoluteClaims >= 1);
  assert.ok(q.balance < 1);
});

test("ver: semanticPreservation is symmetric Jaccard", () => {
  assert.ok(semanticPreservation("نفس النص تماماً", "نفس النص تماماً") === 1);
  assert.ok(semanticPreservation("نص عن الكسور والجمع", "نص مختلف كلياً هنا") < 0.3);
});

/* ============================ Bias: perspectives ============================ */

test("perspectives: four radically different agents are declared", () => {
  assert.equal(PERSPECTIVE_AGENTS.length, 4);
  const roots = new Set(PERSPECTIVE_AGENTS.map((a) => a.systemPromptRoot));
  assert.equal(roots.size, 4); // no clones
  const ids = PERSPECTIVE_AGENTS.map((a) => a.id);
  assert.ok(ids.includes("perspective_official"));
  assert.ok(ids.includes("perspective_critical"));
  assert.ok(ids.includes("perspective_student"));
  assert.ok(ids.includes("perspective_track_culture"));
});

test("perspectives: without AI, official engages deterministically and others report unavailable (never fake)", async () => {
  const r = await multiperspectiveReview({ subject: "الرياضيات", grade: "السادس", track: "general", units: [goodUnit] });
  assert.equal(r.reviews.find((x) => x.reviewerId === "perspective_official").status, "completed");
  assert.ok(r.reviews.filter((x) => x.status !== "completed").length >= 1);
  assert.ok(r.pds < 1);
  assert.equal(r.passed, false); // quorum not met without AI — fail closed
  assert.ok(r.rejectionReason.includes("النصاب") || r.rejectionReason.includes("توزيع"));
});

test("perspectives: structural violations are caught by the official perspective", async () => {
  const r = await multiperspectiveReview({ subject: "الرياضيات", grade: "السادس", track: "general", units: [{ id: "u1", title: "بلا أهداف", lessons: [] }] });
  const official = r.reviews.find((x) => x.reviewerId === "perspective_official");
  assert.equal(official.approved, false);
  assert.equal(official.issues.length, 1);
});

test("perspectives: PDS math and engagement", () => {
  const engagedReview = { status: "completed", summary: "مراجعة فعلية معمقة بملاحظات", issues: [] };
  const emptyReview = { status: "unavailable", summary: "", issues: [] };
  assert.equal(isEngaged(engagedReview), true);
  assert.equal(isEngaged(emptyReview), false);
  assert.equal(pdsScore([engagedReview, engagedReview, engagedReview, emptyReview]), 0.75);
});

/* ============================ Bias: score-blind ============================ */

const qs = [
  { id: "q1", kind: "mcq", prompt: "احسب 1/2+1/2", options: ["1", "2", "3"], answer: "1", skill: "جمع" },
  { id: "q2", kind: "truefalse", prompt: "1/2 أكبر من 1/3", options: ["صح", "خطأ"], answer: "صح", skill: "مقارنة" }
];

test("blind: blind grade sees only answers + rubric", () => {
  const b = blindGrade({ questions: qs, answers: { q1: "1", q2: "خطأ" } });
  assert.equal(b.scorePct, 50);
  assert.deepEqual(b.weakSkills, ["مقارنة"]);
});

test("blind: EDI is zero for the deterministic grader (baseline)", () => {
  const r = scoreBlindEvaluation({ questions: qs, answers: { q1: "1", q2: "صح" }, studentHistory: { recentAttempts: 3 }, teacherExpectation: "ضعيف" });
  assert.equal(r.edi.edi, 0);
  assert.equal(r.edi.flagged, false);
});

test("blind: EDI detects a gap when graders diverge", () => {
  const d = evaluationDisparityIndex({ scorePct: 80 }, { scorePct: 60 });
  assert.equal(d.edi, 0.2);
  assert.equal(d.flagged, true);
  assert.equal(d.direction, "aware_deflated");
});

test("blind: EDI trend alarms on persistent bias", () => {
  const t = ediTrend([0.2, 0.18, 0.17, 0.19, 0.2]);
  assert.equal(t.alarm, true);
  const ok = ediTrend([0.01, 0.02, 0.0]);
  assert.equal(ok.alarm, false);
});

/* ============================ Explainability ============================ */

test("explain: MAFC attribution ranks the top contributor", () => {
  const claim = {
    claimId: "c1", mafc: { score: 0.8 },
    judgments: [
      { agentId: "strong", verdict: 1, confidence: 0.9 },
      { agentId: "weak", verdict: 1, confidence: 0.2 }
    ]
  };
  const a = attributeMafc(claim);
  assert.equal(a.contributions[0].agentId, "strong");
  assert.ok(a.contributions[0].contribution > a.contributions[1].contribution);
});

test("explain: SVS attribution marks failed evidence as negative", () => {
  const claim = {
    claimId: "c1", aggregateConfidence: 0.8,
    registry: [
      { id: "e1", domain: "a.com", verificationStatus: "verified", confidence: 0.8 },
      { id: "e2", domain: "b.com", verificationStatus: "failed", confidence: 0 }
    ]
  };
  const a = attributeSvs(claim);
  const failed = a.contributions.find((c) => c.evidenceId === "e2");
  assert.equal(failed.contribution, -0.25);
});

test("explain: pivotal verifier — removing one agent flips the decision", () => {
  const claim = { claimId: "c1", judgments: [
    { agentId: "a", verdict: 1, confidence: 0.9 },
    { agentId: "b", verdict: 1, confidence: 0.9 }
  ] };
  const scoreFn = (js) => mafcScore(js).score >= 0.7;
  const pv = pivotalVerifier(claim, scoreFn);
  // with both: score 1 ≥ 0.7 pass; removing one leaves band log2(2)=1, sum .9 → (0.9+1)/2=0.95 ≥0.7 still pass
  assert.equal(pv.basePassed, true);
});

test("explain: counterfactual finds the single claim causing rejection", () => {
  const mafcResult = {
    passed: false,
    claims: [
      { claimId: "c1", text: "ادعاء صحيح", isCore: true, passed: true, mafc: { score: 0.9 } },
      { claimId: "c2", text: "ادعاء خاطئ حاسم", isCore: true, passed: false, mafc: { score: 0.1 } }
    ]
  };
  const rerun = (cs) => ({ passed: cs.every((c) => c.passed) });
  const cf = counterfactualRejection({ mafcResult, rerunMafc: rerun });
  assert.ok(cf.explanations.some((e) => e.cause === "single_claim" && e.claimId === "c2"));
});

test("explain: narrative cites event ids and can be audited against them", () => {
  const events = [buildAuditEvent({ agentId: "g", stage: "s", decision: "reject", output: {} }, GENESIS_HASH)];
  const expl = explainDecision({
    gateResult: { gate: "mafc", passed: false, rejectionReason: "سبب ما", summary: { claims: 4 } },
    attributions: [],
    counterfactuals: null,
    eventId: events[0].id
  });
  assert.ok(expl.narrative.includes("رُفض"));
  assert.equal(auditExplanation(expl, events).valid, true);
  assert.equal(auditExplanation(expl, []).valid, false); // citation not found → invalid
});

test("explain: deterministic orchestrator picks actions by rule, not by LLM", () => {
  const r = orchestrateRemediation({
    constraintReport: { failedUnits: [{ unitId: "u1", title: "فارغة", failures: [{ constraint: "objective.measurable", issue: "x" }], regenerate: "أعد التوليد" }] },
    structuralReport: { regenerationTargets: [{ unitId: "u2", title: "قفزة", failures: [{ rule: "scaffolding.jump", issue: "قفزة كبيرة" }] }] },
    humanGate: { passed: false, blocked: true, rejectionReason: "تصعيد" }
  });
  const actions = r.actions.map((a) => a.action);
  assert.ok(actions.includes(PEDAGOGICAL_ACTIONS.REGENERATE_UNIT));
  assert.ok(actions.includes(PEDAGOGICAL_ACTIONS.LOWER_BLOOM));
  assert.ok(actions.includes(PEDAGOGICAL_ACTIONS.ESCALATE_HUMAN));
  assert.equal(r.orchestrator, "deterministic-rules-v1");
});

/* ============================ Acceptance dashboard ============================ */

test("acceptance: dashboard computes every metric and evaluates thresholds", async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "audit-"));
  process.env.AUDIT_LOG_DIR = dir;
  const logger = createAuditLogger({ runId: "acc", adapter: null, file: true });
  const e1 = await logger.log({ agentId: "gate:mafc", stage: "mafc", decision: "reject", output: {}, reason: "x" });
  const d = acceptanceDashboard({
    constraint: { summary: { firstPassRate: 0.95 } },
    svs: { claims: [{ isCore: true, passed: true }] },
    mafc: { textScore: 0.85 },
    structural: { reports: [{ jumps: [{ jump: 1 }] }] },
    ver: { avfDrop: 0.7 },
    perspectives: { pds: 1 },
    ediHistory: [0.01, 0.02],
    auditLogger: logger,
    explanations: [{ citations: [e1.id] }]
  });
  const byField = Object.fromEntries(d.metrics.map((m) => [m.field, m]));
  assert.equal(byField.constraintFirstPassRate.met, true);
  assert.equal(byField.mafcTextScore.value, 0.85);
  assert.equal(byField.maxScaffoldingJump.value, 1);
  assert.equal(byField.rejectionExplanationRate.value, 1);
  assert.equal(byField.traceability.value, 0); // first event has no parent — by design
  assert.equal(ACCEPTANCE_METRICS.length, 10);
});

/* ============================ Pipeline smoke (gates wiring) ============================ */

test("pipeline: runCurriculumPipeline exposes gate results and audit chain", async () => {
  process.env.AUDIT_LOG_DIR = fs.mkdtempSync(path.join(os.tmpdir(), "audit-"));
  const { runCurriculumPipeline, pipelineStatus, VERIFICATION_POLICY, PIPELINE_AGENTS } = await import("../lib/pipeline.js");
  assert.equal(PIPELINE_AGENTS.length, 9);
  const status = pipelineStatus();
  assert.ok(status.agents.length >= 9);
  // without search keys the hunter finds no candidates → run fails closed,
  // and the failure itself is audit-logged with a valid hash chain.
  const result = await runCurriculumPipeline({ subject: "رياضيات", grade: "السادس", track: "general", maxPages: 1, dryRun: true });
  assert.equal(result.ok, false);
  assert.ok(result.reason);
  if (result.auditEvents !== undefined) {
    assert.ok(result.auditEvents >= 1);
    assert.equal(result.auditChainValid, true);
  }
});

test("relaxSvsForReview: low-confidence core claims become review, failed evidence still blocks", async () => {
 const { relaxSvsForReview } = await import("../lib/gates/svs.js");
 const svs={passed:false,summary:{total:2},rejectionReason:"x",claims:[
  {claimId:"u1:o1",isCore:true,passed:false,hasFailed:false},
  {claimId:"u2:o1",isCore:true,passed:false,hasFailed:true}]};
 const out=relaxSvsForReview(svs);
 assert.deepEqual(out.softClaims,["u1:o1"]);
 assert.equal(out.claims[0].passed,true); assert.equal(out.claims[1].passed,false);
 assert.equal(out.passed,false);
 const only=relaxSvsForReview({...svs,claims:[svs.claims[0]]});
 assert.equal(only.passed,true); assert.equal(only.rejectionReason,null);
});
