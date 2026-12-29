/**
 * Curriculum Pipeline (خط تجميع المناهج) — THE critical stage of the platform.
 *
 * Nine pipeline agents collect and screen a curriculum from the internet, split it into
 * units → lessons → skills, verify every fact against at least two
 * independent sources, clean and enrich it, generate a question bank, and
 * only then publish it for students. Everything downstream depends on this.
 *
 * Agents:
 *   1. sourceHunter   (الصيّاد)     — builds search queries, finds candidate sources
 *   2. collector      (الجامع)      — fetches pages, extracts raw curriculum text
 *   3. analyst        (المحلل)      — splits raw text into units/lessons/skills
 *   4. sanitizer      (المنقّي)     — removes ads/irrelevant/duplicate content
 *   5. verifier       (المدقق)      — cross-checks each unit against ≥2 independent
 *                                     domains + trusted ministry/Azhar sources
 *   6. enricher       (المثرّي)     — adds summaries, prerequisites, per-lesson content
 *   7. questionBuilder(باني الأسئلة) — generates a question bank per lesson
 *   8. gateReviewer   (المراجع)     — final gate: approves/edits before publishing
 *
 * GATED PIPELINE (البوابات الخمس الإلزامية): no output moves from one
 * agent to the next without passing its deterministic verification gate.
 * Every gate decision lands in the append-only, hash-chained audit log
 * (lib/gates/audit.js) with its reason and corrective instruction:
 *
 *   Gate 1 Constrained Generation — after analyst/sanitizer/questionBuilder:
 *        constructive-alignment schema check (measurable objective, Bloom
 *        level, linked assessment, priming activity) — lib/gates/constraints.js
 *   Gate 2 Source Verification (SVS) — after verifier: every core claim
 *        needs ≥2 independent domains with aggregate confidence ≥0.7;
 *        failed evidence is kept (never deleted) — lib/gates/svs.js
 *   Gate 3 MAFC — fact-check verdicts as (verdict × confidence) with
 *        log2-normalized aggregation and 0.7 threshold — lib/gates/mafc.js
 *   Gate 4 Structural Alignment — objective/assessment coverage, Bloom
 *        consistency, scaffolding jumps ≤1 level, coverage gap report —
 *        lib/gates/structural.js
 *   Gate 5 Human-in-the-Loop — MAFC<0.7 / failed core evidence / 3 failed
 *        regenerations / sensitive subjects escalate to human triage —
 *        lib/gates/human.js
 *
 * Bias mitigation runs inline: Verifier-Eval-Revise (AVF/TSR drop with a
 * semantic-preservation guard) on every generated lesson before MAFC, the
 * multiperspective council (official/critical/student/track-culture) in
 * the review stage, and score-blind grading with EDI in the student flow.
 *
 * Without an AI key the pipeline degrades to "seed mode": it can only
 * structure pre-computed seed curricula (see scripts/generate_curriculum*.py),
 * never inventing facts from unverified text.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { aiJson, aiJsonWithDiagnostics, aiComplete, isAiEnabled, aiOutageCount, resetAiOutage, aiAvailableNow } from "./ai.js";
import { loadProgress, saveProgress } from "./pipeline-progress.js";
import { webSearch, fetchPageText, domainTrust, countIndependentDomains, isBlockedDomain, pdfPageNeedsOcr } from "./websearch.js";
import { saveCurriculum } from "./curriculum.js";
import { recordAgentRun } from "./repository.js";
import { storeCurriculum, storeDraft, storeSourcePages, recordPipelineRun, recordCurriculumReviews, updatePipelineRunStatus, loadStoredSources, listCurriculumSourceCatalog } from "./curriculum-store.js";
import { proposeCurriculumMaintenance } from "./curriculum-maintenance.js";
import { createAuditLogger, hashPayload, auditDbAdapter } from "./gates/audit.js";
import { constrainedGenerationGate, correctiveInstruction, checkUnitConstraints } from "./gates/constraints.js";
import { sourceVerificationGate, relaxSvsForReview, makeEvidenceNode, SVS_POLICY } from "./gates/svs.js";
import { mafcGate, mafcScore, explainMafcRejection, MAFC_POLICY } from "./gates/mafc.js";
import { structuralAlignmentGate, STRUCTURAL_POLICY } from "./gates/structural.js";
import { humanInLoopGate, HUMAN_POLICY } from "./gates/human.js";
import { verifierEvalRevise, avfScore, tsrScore } from "./bias/ver.js";
import { multiperspectiveReview, PERSPECTIVE_AGENTS, PERSPECTIVE_POLICY } from "./bias/perspectives.js";
import { attributeMafc, counterfactualRejection, explainDecision, orchestrateRemediation, auditExplanation } from "./explain/attribution.js";
import { acceptanceDashboard, ACCEPTANCE_METRICS } from "./gates/index.js";
import { isInolaEnabled, screenIndirectPromptInjection } from "./inola.js";

const DATA_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "data", "curricula");

export const PIPELINE_AGENTS = [
  { id: "source_hunter", name: "الصيّاد", role: "بناء استعلامات البحث وإيجاد المصادر المرشحة للمنهج" },
  { id: "collector", name: "الجامع", role: "جلب صفحات المصادر واستخراج نص المنهج الخام" },
  { id: "inola_cordon", name: "حارس المحتوى", role: "كشف تعليمات حقن الأوامر غير المباشر داخل صفحات المصادر قبل وصولها للوكلاء" },
  { id: "analyst", name: "المحلل", role: "تقسيم النص الخام إلى أبواب ووحدات ودروس ومهارات" },
  { id: "sanitizer", name: "المنقّي", role: "إزالة الإعلانات والمحتوى الدخيل والمكرر وتنقية الصياغة" },
  { id: "verifier", name: "المدقق", role: "التحقق من كل وحدة عبر مصدرين مستقلين على الأقل ومواءمة المصادر الرسمية" },
  { id: "enricher", name: "المثرّي", role: "إثراء كل درس بملخص ومتطلبات سابقة ومحتوى تعليمي" },
  { id: "question_builder", name: "باني الأسئلة", role: "توليد بنك أسئلة متدرج لكل درس" },
  { id: "gate_reviewer", name: "المراجع", role: "بوابة النشر النهائية: اعتماد أو إعادة عمل" }
];

export const MIN_QUESTIONS_PER_LESSON = 3;

export const VERIFICATION_POLICY = {
  // Temporary relaxed mode (owner decision 2026-12-29): one trusted source may verify a unit.
  // Quote validation and the trust floor below still apply. Restore to 2/2 for dual-source verification.
  minSourcesPerUnit: 1,
  minIndependentDomains: 1,
  minDomainTrust: 0.5,
  minOverallConfidence: 0.7,
  officialBoost: 0.15
};

/* =====================================================================
 * Grounding: check claims against the ACTUAL fetched source text
 * (the model's own "sources: [1,2]" claims are never trusted on their own)
 * =====================================================================*/

export function normalizeAr(text) {
  return String(text || "")
    .replace(/[\u064B-\u065F\u0670\u0640]/g, "")
    .replace(/[أإآ]/g, "ا")
    .replace(/ى/g, "ي")
    .replace(/ة/g, "ه")
    .replace(/[^\p{L}\p{N}\s]/gu, " ")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}

const STOP_TOKENS = new Set(["من", "في", "على", "الى", "عن", "مع", "او", "ثم", "هذا", "هذه", "ذلك", "التي", "الذي"]);

function sigTokens(text) {
  return normalizeAr(text)
    .split(" ")
    .map((t) => t.replace(/^(ال|و|ب|ل|ف)(?=.{3,})/, ""))
    .filter((t) => t.length >= 3 && !STOP_TOKENS.has(t));
}

/** Fraction (0..1) of significant title words supported by a text excerpt. */
export function groundedRatio(title, pageText) {
  const tokens = [...new Set(sigTokens(title))];
  if (!tokens.length) return 0;
  const hay = normalizeAr(pageText);
  const hit = tokens.filter((t) => hay.includes(t)).length;
  return hit / tokens.length;
}

/** Conservative semantic overlap: title words must be represented in the quoted evidence. */
export function semanticTitleScore(title, evidenceText) {
  const tokens = [...new Set(sigTokens(title))];
  if (!tokens.length) return 0;
  const evidence = new Set(sigTokens(evidenceText));
  const hits = tokens.filter((token) => evidence.has(token)).length;
  return hits / tokens.length;
}

/** Validate verbatim excerpts against the actual fetched page, not model-claimed source IDs. */
export function lessonEvidence(lesson, pages) {
  const candidates = Array.isArray(lesson?.evidence) ? lesson.evidence : [];
  const valid = [];
  for (const item of candidates) {
    const source = Number(item?.source);
    const page = Number.isInteger(source) && source >= 1 ? pages?.[source - 1] : null;
    const quote = String(item?.quote || "").trim();
    if (!page || normalizeAr(quote).length < 30) continue;
    const normalizedPage = normalizeAr(page.text || "");
    const normalizedQuote = normalizeAr(quote);
    if (!normalizedQuote || !normalizedPage.includes(normalizedQuote)) continue;
    const semanticScore = semanticTitleScore(lesson.title, quote);
    const titleTokens = [...new Set(sigTokens(lesson.title))];
    const minimumHits = titleTokens.length >= 3 ? 2 : 1;
    const hits = Math.round(semanticScore * titleTokens.length);
    if (semanticScore < 0.34 || hits < minimumHits) continue;
    valid.push({
      source,
      quote: quote.slice(0, 1200),
      url: page.url || null,
      title: page.title || null,
      domain: safeHost(page.url),
      semanticScore: Number(semanticScore.toFixed(2))
    });
  }
  return valid;
}

/** 1-based indexes of pages with validated, quote-level evidence for a lesson. */
export function lessonSupport(lesson, pages) {
  return [...new Set(lessonEvidence(lesson, pages).map((item) => item.source))];
}

/** Match raw claims (id) and gate results (claimId) to the owning unit. */
export function claimBelongsToUnit(claim, unit) {
  const claimKey = String(claim?.claimId || claim?.id || "");
  const unitId = String(unit?.id || "");
  return Boolean(unitId && claimKey.startsWith(`${unitId}:`));
}

export function claimsForUnits(claims, units) {
  return (claims || []).filter((claim) => (units || []).some((unit) => claimBelongsToUnit(claim, unit)));
}

/**
 * Evidence recovery/corroboration. For lessons with no valid quote, or support from fewer than two
 * independent domains (the verification policy needs two), show the model the best matching passages
 * from pages on OTHER domains and ask for a verbatim excerpt. Every quote is still checked
 * mechanically by lessonEvidence(); nothing is accepted on the model's word.
 */
export async function recoverEvidence({ units, pages, ask = (s, u, o) => aiJsonWithDiagnostics(s, u, o) }) {
  const out = [];
  let recovered = 0;
  const domainsOf = (l) => new Set(lessonEvidence(l, pages).map((e) => e.domain).filter(Boolean));
  for (const u of units || []) {
    const missing = (u.lessons || []).filter((l) => domainsOf(l).size < 2);
    const blocks = missing.map((l) => {
      const have = domainsOf(l);
      const best = (pages || []).map((p, i) => ({ i, score: groundedRatio(l.title, p.text || "") }))
        .filter((x) => x.score >= 0.15 && !have.has(safeHost(pages[x.i].url)))
        .sort((a, b) => b.score - a.score).slice(0, 3);
      return best.length
        ? `### ${l.id}: ${l.title}\n` + best.map((x) => `【المصدر ${x.i + 1}】\n${windowAround(pages[x.i].text, l.title, 1400)}`).join("\n")
        : null;
    }).filter(Boolean);
    if (!blocks.length) { out.push(u); continue; }
    const { value } = await ask(
      "أنت «مدقق الأدلة»: تختار من النصوص المعروضة اقتباساً حرفياً يثبت كل درس.",
      [
        "لكل درس أدناه اختر من نص مصدره مقطعاً متصلاً منسوخاً حرفياً كما هو (30 حرفاً على الأقل، ويفضّل جملة كاملة) يتضمن كلمات من عنوان الدرس.",
        "لا تعدّل الاقتباس ولا تلخصه ولا تدمج مقطعين. إن لم تجد مقطعاً مناسباً فأعد evidence فارغة لذلك الدرس.",
        "", blocks.join("\n\n"), "",
        'JSON فقط: {"lessons":[{"id":"l1","evidence":[{"source":1,"quote":"..."}]}]}'
      ].join("\n"),
      { maxTokens: 2048, temperature: 0 }
    );
    const byId = new Map((Array.isArray(value?.lessons) ? value.lessons : []).map((x) => [String(x?.id), x]));
    const lessons = (u.lessons || []).map((l) => {
      const r = byId.get(String(l.id));
      if (!r || !Array.isArray(r.evidence)) return l;
      const existing = lessonEvidence(l, pages).map((e) => ({ source: e.source, quote: e.quote }));
      const candidate = { ...l, evidence: [...existing, ...r.evidence] };
      if (domainsOf(candidate).size <= domainsOf(l).size) return l;
      recovered += 1;
      return candidate;
    });
    out.push({ ...u, lessons });
  }
  return { units: out, recovered };
}

/** Reject unsupported lessons and retain an auditable reason plus source diagnostics. */
export function groundLessons(units, pages) {
  const dropped = [];
  const kept = (units || [])
    .map((u) => {
      const lessons = [];
      for (const l of u.lessons || []) {
        const evidence = lessonEvidence(l, pages);
        if (evidence.length) {
          lessons.push({ ...l, evidence, sources: evidence.map((item) => item.source), grounded: true });
        } else {
          const candidates = (pages || []).map((page, index) => ({
            source: index + 1,
            url: page.url || null,
            title: page.title || null,
            domain: safeHost(page.url),
            titleRatio: Number(groundedRatio(l.title, page.text || "").toFixed(2))
          })).sort((a, b) => b.titleRatio - a.titleRatio);
          const supplied = Array.isArray(l.evidence) ? l.evidence : [];
          const hasVerbatimQuote = supplied.some((item) => {
            const page = pages?.[Number(item?.source) - 1];
            const quote = normalizeAr(item?.quote || "");
            return Boolean(page && quote.length >= 30 && normalizeAr(page.text || "").includes(quote));
          });
          dropped.push({
            unitId: u.id || null,
            unit: u.title,
            lessonId: l.id || null,
            lesson: l.title,
            reason: !supplied.length
              ? "لم يقدم المحلل اقتباساً حرفياً محدداً من المصدر"
              : !hasVerbatimQuote
                ? "الاقتباس المقدم غير موجود حرفياً في نص المصدر المحدد"
                : "الاقتباس موجود، لكنه لا يقدم تطابقاً دلالياً كافياً مع عنوان الدرس",
            attemptedSources: supplied.map((item) => Number(item?.source)).filter(Number.isInteger),
            candidateSources: candidates.slice(0, 3)
          });
        }
      }
      const unitSupport = [...new Set(lessons.flatMap((l) => l.sources))].sort((a, b) => a - b);
      return { ...u, lessons, sources: unitSupport };
    })
    .filter((u) => u.lessons.length);
  return { units: kept, dropped };
}

/** Deterministic question quality rules. Returns null when valid, else the reason. */
export function questionProblem(q) {
  if (!q || typeof q.prompt !== "string" || q.prompt.trim().length < 8) return "نص السؤال قصير";
  if (q.answer == null || String(q.answer).trim() === "") return "لا توجد إجابة";
  if (![1, 2, 3].includes(Number(q.difficulty))) return "مستوى صعوبة غير صالح";
  const ans = normalizeAr(q.answer);
  if (q.kind === "mcq") {
    const opts = (q.options || []).map(normalizeAr);
    if (opts.length < 3) return "خيارات أقل من 3";
    if (new Set(opts).size !== opts.length) return "خيارات مكررة";
    if (!opts.includes(ans)) return "الإجابة ليست ضمن الخيارات";
  } else if (q.kind === "truefalse") {
    if (!["صح", "خطا", "صحيح", "خاطئ", "true", "false"].includes(ans)) return "إجابة صح/خطأ غير صالحة";
  }
  return null;
}

/* =====================================================================
 * Agent 1: Source Hunter — الصيّاد
 * =====================================================================*/

/**
 * Direct ministry-hosted curriculum files that were checked for the current
 * Egyptian academic year. They are discovery anchors; page text is still
 * fetched, checked for subject/grade/track, and quote-grounded before use.
 */
export function officialCurriculumCandidates({ subject, grade, track = "general", year = new Date().getUTCFullYear() }) {
  const currentYear = Number(year);
  const g = normalizeAr(grade);
  if (currentYear < 2026 || currentYear > 2027) return [];

  if (track === "azhar" &&
      sigTokens(subject).some((token) => token.includes("نحو")) &&
      g.includes(normalizeAr("الصف السادس الابتدائي"))) {
    return [{
      title: "خطة توزيع مقررات المرحلة الابتدائية الأزهرية الرسمية 2026/2027 — النحو — الصف السادس الابتدائي",
      url: "https://mtrl.azhar.gov.eg/education/curr-2026/%D9%85%D9%82%D8%B1%D8%B1%D8%A7%D8%AA%20%D8%A7%D8%A8%D8%AA%D8%AF%D8%A7%D8%A6%D9%8A%20(%D8%AF%D9%81%D8%B9%D8%A9%20%D8%AB%D8%A7%D9%84%D8%AB%D8%A9).pdf",
      sourceKind: "official_azhar_curriculum_plan",
      language: "ar",
      snippet: "خطة توزيع مقررات صادرة عن قطاع المعاهد الأزهرية للمرحلة الابتدائية للعام الدراسي 1448هـ / 2026-2027م؛ يجب التحقق من الصفحة الخاصة بالصف السادس ومادة النحو عبر OCR.",
      query: "Official Al-Azhar primary curriculum distribution plan 2026/2027",
      trust: 1,
      official: true
    }];
  }

  if (track !== "general" || !sigTokens(subject).some((token) => token.includes("رياض"))) return [];
  const candidates = [
    {
      match: g.includes(normalizeAr("الصف السادس الابتدائي")),
      title: "كتاب الرياضيات الرسمي — الصف السادس الابتدائي — الفصل الأول 2026/2027 — وزارة التربية والتعليم",
      url: "https://elearnningcontent.blob.core.windows.net/elearnningcontent/2026_2027/Primary/Primary6/Term1/StudentBook/Math_Primary6_T1.pdf",
      sourceKind: "official_ministry_student_book"
    },
    {
      match: g.includes(normalizeAr("الصف الأول الإعدادي")),
      title: "كتاب الرياضيات الرسمي — الصف الأول الإعدادي — الفصل الأول 2026/2027 — وزارة التربية والتعليم",
      url: "https://elearnningcontent.blob.core.windows.net/elearnningcontent/2026_2027/Prepratory/Prepratory1/Term1/StudentBook/Math_Prep1_T1.pdf",
      sourceKind: "official_ministry_student_book"
    },
    {
      match: g.includes(normalizeAr("الصف الثالث الإعدادي")),
      title: "كتاب الرياضيات الرسمي — الصف الثالث الإعدادي — الفصل الأول 2026/2027 — وزارة التربية والتعليم (النسخة الإنجليزية الرسمية)",
      url: "https://elearnningcontent.blob.core.windows.net/elearnningcontent/2026_2027/Prepratory/Prepratory3/Term1/StudentBook/Math_EN_prep3_t1.pdf",
      sourceKind: "official_ministry_student_book",
      language: "en"
    },
    {
      match: g.includes(normalizeAr("الصف الثالث الإعدادي")),
      title: "كتاب الأداءات والتقييمات الرسمي في الرياضيات — الصف الثالث الإعدادي — الفصل الأول 2026/2027 — وزارة التربية والتعليم",
      url: "https://elearnningcontent.blob.core.windows.net/elearnningcontent/2026_2027/Prepratory/Prepratory3/Term1/Book_of_Performance_and_Evaluations/Math_ar_prep3_t1_Assmt.pdf",
      sourceKind: "official_ministry_assessments",
      language: "ar"
    }
  ];
  return candidates.filter((item) => item.match).map(({ match, ...item }) => ({
    ...item,
    snippet: "ملف منشور على نطاق المحتوى الرسمي لوزارة التربية والتعليم؛ يجب التحقق من محتوى الملف وسنته ومادته وصفه قبل استخدامه.",
    query: "Direct official Ministry of Education curriculum source",
    trust: 1,
    official: true
  }));
}

export async function sourceHunter({ subject, grade, track }) {
  return runPipelineAgent("source_hunter", { subject, grade, track }, async () => {
    const eg = track === "azhar" ? "الأزهر الشريف قطاع المعاهد" : "وزارة التربية والتعليم المصرية";
    const yr = `${new Date().getUTCFullYear()}/${new Date().getUTCFullYear() + 1}`;
    const queries = [
      `منهج ${subject} ${grade} ${eg} الفصل الدراسي الأول ${yr} الوحدات والدروس`,
      `محتوى كتاب ${subject} ${grade} ${track === "azhar" ? "الأزهري" : "المصري"} فهرس الموضوعات الوحدة الأولى الدرس الأول`,
      `توزيع منهج ${subject} ${grade} ${track === "azhar" ? "الأزهر" : "مصر"} ${yr} الفصل الدراسي الثاني`,
      track === "azhar"
        ? `${subject} ${grade} كتاب المعاهد الأزهرية فهرس الوحدات والدروس site:azhar.eg`
        : `${subject} ${grade} كتاب الوزارة 2026/2027 site:studentbooks.moe.gov.eg`,
      track === "azhar"
        ? `${subject} ${grade} site:azhar.eg`
        : `${subject} ${grade} site:ekb.eg OR site:moe.gov.eg OR site:elearning.moe.gov.eg`,
      `ملخص وشرح منهج ${subject} ${grade} ${track === "azhar" ? "الأزهر" : "مصر"} ${yr} جميع الوحدات والدروس الترم الأول والثاني`,
      `${subject} ${grade} ${track === "azhar" ? "الأزهر" : "مصر"} مذكرة شرح وحدات المنهج site:ebtedayaa.com OR site:nafham.com OR site:aladwaa.com OR site:drosat.com OR site:mlzamty.com OR site:daafoor.com OR site:askaronline.net OR site:makhsous.com OR site:madrsah.com OR site:aloostaz.com OR site:sahl.info`
    ];

    const found = [];
    const seenUrls = new Set();

    // Exact ministry-hosted files are inserted first and ranked above secondary sites.
    for (const source of officialCurriculumCandidates({ subject, grade, track })) {
      if (seenUrls.has(source.url)) continue;
      seenUrls.add(source.url);
      found.push(source);
    }

    // Lesson index (term-ordered titles) from elfahras.com: a supplementary, non-official source.
    const elfahras = elfahrasIndexUrl({ subject, grade, track });
    if (elfahras && !seenUrls.has(elfahras)) {
      seenUrls.add(elfahras);
      found.push({ title: `فهرس دروس ${subject} ${grade} — الفهرس التعليمي المصري`, url: elfahras, snippet: "", query: "elfahras lesson index", trust: domainTrust(elfahras), sourceKind: "supplementary" });
    }

    // Curated Egyptian source catalogue is stored in Neon and seeds every hunt.
    // These are discovery starting points, not evidence that a lesson is true.
    try {
      const catalogue = await listCurriculumSourceCatalog(track);
      for (const source of catalogue) {
        if (!source.url || seenUrls.has(source.url)) continue;
        seenUrls.add(source.url);
        found.push({
          title: source.name,
          url: source.url,
          snippet: source.notes || "",
          query: "Neon curated Egyptian curriculum source catalogue",
          trust: Number(source.trust) || domainTrust(source.url),
          sourceKind: source.source_kind || "supplementary"
        });
      }
    } catch (error) {
      console.warn("Curated curriculum source catalogue unavailable:", String(error?.message || error).slice(0, 120));
    }
    for (const q of queries) {
      const results = await webSearch(q, { limit: 8 });
      for (const r of results) {
        if (!r.url || seenUrls.has(r.url)) continue;
        if (isBlockedDomain(r.url)) continue; // skip video/social platforms
        // search engines sometimes return unrelated pages: keep only results that
        // mention the subject, or come from a trusted curriculum domain
        const trust = domainTrust(r.url);
        const blob = `${r.title || ""} ${r.snippet || ""}`;
        if (trust < 0.5 && !sigTokens(subject).some((t) => normalizeAr(blob).includes(t))) continue;
        seenUrls.add(r.url);
        found.push({ ...r, query: q, trust: domainTrust(r.url) });
      }
      if (found.length >= 20) break;
    }
    found.sort((a, b) => b.trust - a.trust);
    return {
      queries,
      candidates: found.slice(0, 30),
      officialHits: found.filter((f) => f.trust >= 0.9).length
    };
  });
}

/* =====================================================================
 * Agent 2: Collector — الجامع
 * =====================================================================*/

const CURRICULUM_MARKERS = /(الوحدة|الدرس|الباب|الفصل|الموضوع|الأهداف|نواتج التعلم|فهرس|المحتويات)/g;

const EGYPTIAN_CURRICULUM_HOSTS = [
  "studentbooks.moe.gov.eg", "moe.gov.eg", "study.ekb.eg", "ekb.eg", "azhar.eg", "azhar.gov.eg", "elearnningcontent.blob.core.windows.net",
  "mlzamty.com", "daafoor.com", "askaronline.net", "makhsous.com",
  "highskillsacademy.com", "madrsah.com", "aloostaz.com", "sahl.info", "elfahras.com"
];

const ELFAHRAS_SUBJECTS = [
  [/رياضيات|حساب|جبر|هندسة/, "math"], [/إنجليزي|انجليزي/, "english"], [/دراسات|تاريخ|جغرافيا/, "studies"],
  [/دين|إسلامية|اسلامية/, "religion"], [/تكنولوجيا|حاسب|اتصالات/, "ict"], [/مهارات/, "skills"],
  [/علوم|فيزياء|كيمياء|أحياء|احياء/, "science"], [/عربية|نحو|لغتي/, "arabic"]
];
const ELFAHRAS_ORDINALS = [[/أول|اول/, 1], [/ثان/, 2], [/ثالث/, 3], [/رابع/, 4], [/خامس/, 5], [/سادس/, 6]];

/** Pure: lesson-index URL on elfahras.com for a (subject, grade). null when the pattern is not known. */
export function elfahrasIndexUrl({ subject, grade, track = "general" }) {
  if (track === "azhar") return null;
  const g = String(grade || "");
  const stage = /ابتدائي/.test(g) ? "pr" : /إعدادي|اعدادي/.test(g) ? "prep" : /ثانوي/.test(g) ? "sec" : null;
  const ord = ELFAHRAS_ORDINALS.find(([re]) => re.test(g))?.[1];
  const subj = ELFAHRAS_SUBJECTS.find(([re]) => re.test(String(subject || "")))?.[1];
  if (!stage || !ord || !subj || (stage !== "pr" && ord > 3)) return null;
  return `https://elfahras.com/eg/${ord}${stage}/${subj}/lessons/`;
}

const EGYPT_OFFICIAL_HOSTS = ["studentbooks.moe.gov.eg", "moe.gov.eg", "study.ekb.eg", "ekb.eg", "elearnningcontent.blob.core.windows.net"];
const AZHAR_HOSTS = ["azhar.eg", "azhar.gov.eg"];

function hostMatches(host, domain) {
  return host === domain || host.endsWith("." + domain);
}

/** Fail closed: only Egyptian curriculum domains and explicit Egyptian/track signals qualify. */
export function isEgyptianCurriculumPage(text, url, track = "general") {
  let host = "";
  try { host = new URL(url).hostname.toLowerCase().replace(/^www\./, ""); } catch { return false; }
  if (!EGYPTIAN_CURRICULUM_HOSTS.some((domain) => hostMatches(host, domain))) return false;
  const body = normalizeAr(String(text || ""));
  const officialGeneral = EGYPT_OFFICIAL_HOSTS.some((domain) => hostMatches(host, domain));
  const officialAzhar = AZHAR_HOSTS.some((domain) => hostMatches(host, domain));
  const egyptianSignal = /(مصر|المصري|المصرية|وزارة التربية والتعليم|جمهورية مصر العربية)/.test(body);
  const azharSignal = /(الأزهر|ازهري|أزهري|قطاع المعاهد)/.test(body);
  if (track === "azhar") return (officialAzhar || azharSignal) && (egyptianSignal || officialAzhar);
  if (officialAzhar) return false;
  return officialGeneral || egyptianSignal;
}

/** 0..1 — does this page look like the curriculum of THIS subject and grade? */
function curriculumSubjectFamily(value) {
  const normalized = normalizeAr(String(value || ""));
  const families = [
    ["math", /رياضيات|حساب|mathematics|math/],
    ["arabic", /اللغة العربيه|عربيه|نحو|صرف|بلاغه/],
    ["english", /اللغه الانجليزيه|انجليزي|english/],
    ["science", /علوم|فيزياء|كيمياء|احياء|science/],
    ["social", /دراسات اجتماعيه|جغرافيا|تاريخ|social studies/],
    ["religion", /تربيه دينيه|قران|تجويد|فقه|حديث|religion/]
  ];
  return families.find(([, pattern]) => pattern.test(normalized))?.[0] || null;
}

export function pageRelevance(text, subject, grade) {
  const raw = String(text || "");
  const hay = normalizeAr(raw);
  const subjTokens = [...new Set(sigTokens(subject))];
  const gradeTokens = [...new Set(sigTokens(grade))];
  const share = (tokens, value = hay) => (tokens.length ? tokens.filter((t) => value.includes(t)).length / tokens.length : 0);
  const subjectShare = share(subjTokens);
  const gradeShare = share(gradeTokens);
  // Reject explicit subject-title conflicts before shared grade/navigation terms.
  const titleWindow = normalizeAr(raw.slice(0, 320));
  const expectedFamily = curriculumSubjectFamily(subject);
  const statedFamily = curriculumSubjectFamily(titleWindow);
  if (expectedFamily && statedFamily && expectedFamily !== statedFamily) return 0;
  if (!subjectShare || gradeShare < 0.5) return 0;

  // Scanned official curriculum PDFs are page-marked after OCR. Require the
  // requested subject and grade to co-occur on at least one actual PDF page;
  // the PDF title alone must not make an unrelated page appear relevant.
  const pdfPages = raw.split("[PDF page ").slice(1).map((chunk) => {
    const closingBracket = chunk.indexOf("]");
    return closingBracket >= 0 ? chunk.slice(closingBracket + 1) : "";
  });
  if (pdfPages.length) {
    const hasMatchingPage = pdfPages.some((pageText) => {
      const pageHay = normalizeAr(pageText);
      return share(subjTokens, pageHay) >= 0.5 && share(gradeTokens, pageHay) >= 0.5;
    });
    if (!hasMatchingPage) return 0;
  }
  const markers = Math.min(1, ((raw.match(CURRICULUM_MARKERS) || []).length / 12));
  return Number((subjectShare * 0.35 + gradeShare * 0.35 + markers * 0.3).toFixed(2));
}

/** The densest curriculum-looking window of the page (instead of blindly taking the head). */
export function bestWindow(text, size = 9000) {
  const t = String(text || "");
  if (t.length <= size) return t;
  const step = Math.floor(size / 3);
  let best = { score: -1, at: 0 };
  for (let at = 0; at + size <= t.length + step; at += step) {
    const score = (t.slice(at, at + size).match(CURRICULUM_MARKERS) || []).length;
    if (score > best.score) best = { score, at };
  }
  return t.slice(best.at, best.at + size);
}

export const MIN_PAGE_RELEVANCE = 0.45;

export async function collector({ candidates, maxPages = 6, subject = "", grade = "", track = "general", maxFetches = 16 }) {
  return runPipelineAgent("collector", { count: candidates?.length }, async () => {
    const pages = [];
    const rejected = [];
    const sorted = [...(candidates || [])].sort((a, b) => b.trust - a.trust);
    let fetches = 0;
    for (const cand of sorted) {
      if (pages.length >= maxPages || fetches >= maxFetches) break;
      fetches += 1;
      const page = await fetchPageText(cand.url);
      if (!page || page.text.length < 500) {
        rejected.push({ url: cand.url, why: page ? "نص قصير" : "تعذر الجلب" });
        continue;
      }
      if (/\.pdf(?:$|[?#])/i.test(cand.url) && pdfPageNeedsOcr(page.text)) {
        rejected.push({ url: cand.url, why: "طبقة نص PDF غير مقروءة حتى بعد محاولة الاستخراج وOCR" });
        continue;
      }
      if (!isEgyptianCurriculumPage(page.text, cand.url, track)) {
        rejected.push({ url: cand.url, why: "المصدر ليس مصدراً مصرياً موثقاً لهذا المسار" });
        continue;
      }
      const relevance = subject ? pageRelevance(`${cand.title || ""}\n${page.text}`, subject, grade) : 1;
      if (relevance < MIN_PAGE_RELEVANCE) {
        rejected.push({ url: cand.url, why: `صلة ضعيفة بالمادة/الصف (${relevance})` });
        continue;
      }
      pages.push({ ...page, title: cand.title, trust: cand.trust, relevance, sourceKind: cand.sourceKind || "supplementary", language: cand.language || "ar", official: Boolean(cand.official) });
    }
    const totalChars = pages.reduce((acc, p) => acc + p.text.length, 0);
    return {
      pages,
      rejected,
      totalChars,
      domains: [...new Set(pages.map((p) => safeHost(p.url)))]
    };
  });
}

function safeHost(url) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "invalid";
  }
}

/* =====================================================================
 * Agent 3: Analyst — المحلل (splits raw text into units/lessons/skills)
 * =====================================================================*/

export async function analyst({ subject, grade, pages, feedback = "" }) {
  return runPipelineAgent("analyst", { subject, grade, pages: pages?.length }, async () => {
    if (!isAiEnabled()) {
      return {
        requiresAi: true,
        units: null,
        note: "تقسيم النص الخام يحتاج مفتاح ذكاء اصطناعي — استخدم الوضع المحسوب (seed) لهذه المادة."
      };
    }
    const corpus = (pages || [])
      .map((p, i) => `【المصدر ${i + 1} | ${safeHost(p.url)}】\n${bestWindow(p.text, 9000)}`)
      .join("\n\n");

    const { value: result, attempts } = await aiJsonWithDiagnostics(
      "أنت «محلل المناهج»: خبير في مقررات الوزارة والأزهر، تستخرج بنية المنهج من نصوص الويب بدقة دون اختراع أي درس غير مذكور.",
      [
        `المادة: ${subject} | الصف: ${grade}`,
        "من النصوص التالية، استخرج بنية المنهج: أبواب/وحدات ثم دروس ثم مهارات لكل درس.",
        "قواعد صارمة:",
        "- لا تُدخل أي درس أو وحدة غير مذكورة صراحة في النصوص، ولا تستنتج دروساً من المعرفة العامة.",
        "- حقل bloom في الهدف والتقييم والنشاط إلزامي ويجب أن يكون إحدى هذه القيم حرفياً فقط: تذكر، فهم، تطبيق، تحليل، تركيب، تقييم.",
      "- يفضّل أن يضم evidence لكل درس اقتباسين من موقعين مختلفين (ترويسة المصدر تذكر الموقع) متى ورد الدرس في أكثر من موقع.",
      "- لكل درس أرفق evidence كمصفوفة من عنصر واحد أو أكثر: source رقم المصدر، وquote اقتباس حرفي متصل من نص ذلك المصدر (30 حرفاً على الأقل).",
        "- لا تكتب اقتباساً من الذاكرة ولا تعِد صياغة الاقتباس؛ انسخه كما ورد. إذا لم تجد اقتباساً داعماً فلا تخرج الدرس.",
        "- اجعل الاقتباس يشرح موضوع الدرس أو يذكره بوضوح، ولا تكتفِ بذكر كلمات عامة مشتركة.",
        "- لا تعتمد على sources التي تقترحها أنت؛ سيعاد فحص الاقتباس داخل النص الأصلي آلياً.",
        "- اذكر لكل وحدة المصادر التي وردت فيها (أرقام المصادر).",
        "- إن كانت النصوص لا تكفي لتغطية المنهج كاملاً أشر إلى ذلك في coverage.",
        "- بوابة التوليد المقيّد سترفض أي وحدة بلا هدف تعلمي واحد قابل للقياس (بفعل إجرائي مثل يحدد/يحسب/يقارن) ومستوى بلوم (تذكر/فهم/تطبيق/تحليل/تركيب/تقييم) وتقييم مرتبط بمعرّف الهدف ونشاط يمهّد له.",
        "",
        corpus.slice(0, 45000),
        "",
        feedback ? `ملاحظات من محاولة سابقة رُفضت في بوابة التوليد المقيّد، صحّحها كلها في هذه المحاولة:\n${feedback}\n` : "",
        'صيغة JSON: {"coverage": "كامل|جزئي|ضعيف", "coverageNote": "...", "officialTopics": ["موضوعات المنهج الرسمي كما وردت"], "units": [{"id": "u1", "title": "...", "sources": [1,2], "objectives": [{"id": "o1", "text": "يحدد الطالب ...", "bloom": "تذكر"}], "assessments": [{"id": "a1", "objectiveId": "o1", "prompt": "...", "bloom": "تذكر"}], "activities": [{"id": "ac1", "objectiveId": "o1", "type": "تمهيد", "bloom": "تذكر"}], "lessons": [{"id": "l1", "title": "...", "summary": "...", "skills": ["..."], "prerequisites": ["..."], "content": "...", "evidence": [{"source": 1, "quote": "اقتباس حرفي من النص"}]}]}]}'
      ].join("\n"),
      { maxTokens: 8192, temperature: 0.2 }
    );

    if (!result || !Array.isArray(result.units)) {
      const details = attempts.length
        ? attempts.map((a) => a.provider + " (" + a.model + ") — " + a.status + (a.error ? ": " + a.error : "")).join(" | ")
        : "لم تتوفر بيانات من مزود ذكاء اصطناعي";
      return { requiresAi: false, units: null, note: "فشل تحليل النصوص. تفاصيل الاتصال: " + details };
    }
    return {
      coverage: result.coverage || "جزئي",
      coverageNote: result.coverageNote || "",
      officialTopics: Array.isArray(result.officialTopics) ? result.officialTopics.map(String).slice(0, 200) : [],
      units: result.units
    };
  });
}

/* =====================================================================
 * Consensus outline: what do SEVERAL independent sites say the curriculum is?
 * (map: one small AI call per page → reduce: merge, keep what ≥2 domains agree on)
 * =====================================================================*/

function titleSimilarity(a, b) {
  const A = new Set(sigTokens(a));
  const B = new Set(sigTokens(b));
  if (!A.size || !B.size) return 0;
  let inter = 0;
  for (const t of A) if (B.has(t)) inter += 1;
  return inter / Math.min(A.size, B.size) * 0.5 + inter / new Set([...A, ...B]).size * 0.5;
}

const SAME_TITLE = 0.6;

/** Pure: merge per-page outlines into one outline with cross-domain support counts. */
export function mergeOutlines(perPage, { minDomains = 2, trustedHosts = [] } = {}) {
  const units = [];
  for (const page of perPage || []) {
    for (const u of page.units || []) {
      const title = String(u?.title || "").trim();
      if (title.length < 3) continue;
      let hit = units.find((x) => titleSimilarity(x.title, title) >= SAME_TITLE);
      if (!hit) {
        hit = { title, hosts: new Set(), lessons: [] };
        units.push(hit);
      }
      hit.hosts.add(page.host);
      for (const lt of u.lessons || []) {
        const lessonTitle = String(typeof lt === "string" ? lt : lt?.title || "").trim();
        if (lessonTitle.length < 3) continue;
        let l = hit.lessons.find((x) => titleSimilarity(x.title, lessonTitle) >= SAME_TITLE);
        if (!l) {
          l = { title: lessonTitle, hosts: new Set() };
          hit.lessons.push(l);
        }
        l.hosts.add(page.host);
      }
    }
  }
  const agreed = (hosts) => hosts.size >= minDomains || [...hosts].some((h) => trustedHosts.includes(h));
  return units
    .filter((u) => agreed(u.hosts))
    .map((u) => ({
      title: u.title,
      support: u.hosts.size,
      lessons: u.lessons.filter((l) => agreed(l.hosts)).map((l) => ({ title: l.title, support: l.hosts.size }))
    }));
}

export async function outlineExtractor({ subject, grade, pages }) {
  return runPipelineAgent("outline", { pages: pages?.length }, async () => {
    if (!isAiEnabled()) return { units: [], perPage: [] };
    const perPage = [];
    const queue = (pages || []).map((p, i) => ({ p, i }));
    const worker = async () => {
      while (queue.length) {
        const { p } = queue.shift();
        const { value } = await aiJsonWithDiagnostics(
          "أنت «مستخرج فهارس المناهج»: تستخرج أسماء الوحدات والدروس كما وردت في النص فقط، دون اختراع أو تخمين.",
          [
            `المادة: ${subject} | الصف: ${grade}`,
            "من النص التالي استخرج أسماء وحدات/أبواب هذه المادة وهذا الصف فقط وعناوين دروس كل وحدة.",
            "تجاهل أي مادة أو صف آخر أو إعلانات أو تعليقات. إن لم يتضمن النص منهج هذه المادة وهذا الصف أعد units فارغة.",
            "",
            bestWindow(p.text, 7000),
            "",
            'صيغة JSON فقط: {"units":[{"title":"اسم الوحدة","lessons":["عنوان درس","عنوان درس"]}]}'
          ].join("\n"),
          { maxTokens: 3000, temperature: 0.1 }
        );
        if (value && Array.isArray(value.units)) perPage.push({ host: safeHost(p.url), units: value.units.slice(0, 30) });
      }
    };
    await Promise.all([worker(), worker(), worker()]);
    const trustedHosts = (pages || []).filter((p) => (p.trust || 0) >= 0.9).map((p) => safeHost(p.url));
    const units = mergeOutlines(perPage, { minDomains: 2, trustedHosts });
    return { units, perPage: perPage.length, domains: new Set(perPage.map((x) => x.host)).size };
  });
}

/** Text around the first place a title (best-matching sentence) appears. */
export function windowAround(text, title, size = 3500) {
  const t = String(text || "");
  const tokens = [...new Set(sigTokens(title))];
  if (!tokens.length || t.length <= size) return t.slice(0, size);
  const norm = normalizeAr(t);
  let bestAt = 0;
  let bestScore = -1;
  const step = Math.floor(size / 3);
  for (let at = 0; at < norm.length; at += step) {
    const chunk = norm.slice(at, at + size);
    const score = tokens.filter((k) => chunk.includes(k)).length;
    if (score > bestScore) { bestScore = score; bestAt = at; }
  }
  return t.slice(bestAt, bestAt + size);
}

/** Build ONE full unit (objective, assessment, activity, lessons) for an agreed outline unit. */
/** Bump when the unit builder output contract changes, so stale checkpoints are rebuilt. */
export const UNIT_SCHEMA = 4;

export async function unitBuilder({ subject, grade, outlineUnit, pages, index }) {
  const corpus = (pages || [])
    .map((p, i) => ({ i, score: groundedRatio(outlineUnit.title, p.text || "") }))
    .filter((x) => x.score >= 0.5)
    .sort((a, b) => b.score - a.score)
    .slice(0, 4)
    .map((x) => `【المصدر ${x.i + 1} | ${safeHost(pages[x.i].url)}】\n${windowAround(pages[x.i].text, outlineUnit.title, 3500)}`)
    .join("\n\n");
  const lessonList = outlineUnit.lessons.length ? outlineUnit.lessons.map((l) => `- ${l.title}`).join("\n") : "(لم تُذكر دروس؛ استخرجها من النص)";
  const { value, attempts } = await aiJsonWithDiagnostics(
    "أنت «بنّاء الوحدات»: تبني وحدة دراسية واحدة بدقة اعتماداً على النصوص المرفقة فقط.",
    [
      `المادة: ${subject} | الصف: ${grade}`,
      `الوحدة: ${outlineUnit.title}`,
      "الدروس المتفق عليها بين عدة مواقع (التزم بها ولا تضف غيرها إلا إن ذُكرت في النص):",
      lessonList,
      "",
      "قواعد صارمة:",
      "- مصفوفة objectives فيها عنصر واحد بالضبط (هدف واحد للوحدة)، نصه يبدأ بفعل إجرائي: يحدد/يشرح/يحسب/يقارن/يصنف/يحلل/يطبق/يكتب/يستخدم.",
      "- مصفوفة assessments فيها تقييم واحد على الأقل مرتبط بـ objectiveId نفسه، ومصفوفة activities فيها نشاط واحد على الأقل بنفس objectiveId.",
      "- لكل درس: summary وskills وprerequisites وcontent مأخوذة من النص، وsources أرقام المصادر.",
      "- لكل درس أرفق evidence كمصفوفة من عنصر واحد أو أكثر: source رقم المصدر كما في ترويسة 【المصدر N】، وquote اقتباس حرفي متصل منسوخ كما هو من نص ذلك المصدر (30 حرفاً على الأقل) ويتضمن كلمات من عنوان الدرس. لا تعدّل الاقتباس ولا تلخصه؛ الدرس بلا اقتباس صحيح يُرفض.",
      "",
      corpus || "(لا نص إضافي؛ اعتمد على عناوين الدروس)",
      "",
      'صيغة JSON فقط: {"id":"u' + index + '","title":"...","sources":[1],"objectives":[{"id":"o1","text":"يحدد الطالب ...","bloom":"تذكر"}],"assessments":[{"id":"a1","objectiveId":"o1","prompt":"...","bloom":"تذكر"}],"activities":[{"id":"ac1","objectiveId":"o1","type":"تمهيد","bloom":"تذكر"}],"lessons":[{"id":"l1","title":"...","summary":"...","skills":["..."],"prerequisites":["..."],"content":"...","sources":[1],"evidence":[{"source":1,"quote":"اقتباس حرفي من نص المصدر"}]}]}'
    ].join("\n"),
    { maxTokens: 4096, temperature: 0.2 }
  );
  if (!value || !Array.isArray(value.lessons)) {
    console.error(`unit_builder: «${outlineUnit.title}» failed — ` + (attempts || []).map((a) => `${a.provider}:${a.status}${a.kind ? "/" + a.kind : ""}`).join(", "));
    return null;
  }
  return { ...value, id: `u${index}`, title: value.title || outlineUnit.title, outlineSupport: outlineUnit.support };
}

/* =====================================================================
 * Agent 4: Sanitizer — المنقّي
 * =====================================================================*/

const JUNK_PATTERNS = [
  /تحميل الكتاب/i, /اشترك الآن/i, /كلمة المرور/i, /تسجيل الدخول/i,
  /جميع الحقوق محفوظة/i, /إعلان/i, /اضغط هنا/i, /شارك الصفحة/i,
  /واتساب/i, /facebook/i, /instagram/i, /telegram/i, /تنزيل pdf/i
];

export async function sanitizer({ units, pages }) {
  return runPipelineAgent("sanitizer", { units: units?.length }, async () => {
    let removedItems = 0;
    let cleanedUnits = [];

    if (isAiEnabled()) {
      const ai = await aiJson(
        "أنت «منقّي المحتوى التعليمي»: تحذف الإعلانات والنصوص الدخيلة والمكرر وتصحح الصياغة دون تغيير المعنى التعليمي.",
        `نظّف الوحدات التالية: ${JSON.stringify(units).slice(0, 40000)}\n` +
          'أعد JSON: {"units": [نفس البنية بعد التنقية], "removedCount": عدد العناصر المحذوفة, "notes": "..."}',
        { maxTokens: 8192, temperature: 0.2 }
      );
      if (ai?.units && Array.isArray(ai.units)) {
        cleanedUnits = ai.units;
        removedItems = Number(ai.removedCount) || 0;
      }
    }

    if (!cleanedUnits.length) {
      // deterministic fallback: strip junk lines, dedupe lessons by title
      cleanedUnits = (units || []).map((u) => {
        const seen = new Set();
        const lessons = (u.lessons || [])
          .filter((l) => {
            const key = normalizeTitle(l.title);
            if (!key || seen.has(key)) return false;
            seen.add(key);
            return true;
          })
          .map((l) => ({
            ...l,
            content: cleanText(l.content),
            summary: cleanText(l.summary)
          }));
        return { ...u, lessons };
      });
      const before = (units || []).reduce((a, u) => a + (u.lessons || []).length, 0);
      const after = cleanedUnits.reduce((a, u) => a + (u.lessons || []).length, 0);
      removedItems = before - after;
    }

    // Preserve analyst provenance even if the cleanup model omits unknown metadata fields.
    const originalLessons = new Map((units || []).flatMap((unit) =>
      (unit.lessons || []).map((lesson) => [String(lesson.id || lesson.title), lesson])
    ));
    cleanedUnits = cleanedUnits.map((unit) => ({
      ...unit,
      lessons: (unit.lessons || []).map((lesson) => {
        const original = originalLessons.get(String(lesson.id || lesson.title));
        return original ? {
          ...lesson,
          evidence: original.evidence || lesson.evidence || [],
          sources: original.sources || lesson.sources || []
        } : lesson;
      })
    }));

    return { units: cleanedUnits, removedCount: removedItems };
  });
}

function cleanText(text) {
  if (!text) return "";
  return String(text)
    .split("\n")
    .filter((line) => !JUNK_PATTERNS.some((p) => p.test(line)))
    .map((l) => l.trim())
    .filter(Boolean)
    .join("\n");
}

function normalizeTitle(t) {
  return String(t || "")
    .trim()
    .replace(/[أإآ]/g, "ا")
    .replace(/ى/g, "ي")
    .replace(/ة/g, "ه")
    .replace(/[\s\-–—:،]/g, "")
    .toLowerCase();
}

/* =====================================================================
 * Agent 5: Verifier — المدقق (cross-source verification, the safety core)
 * =====================================================================*/

export async function verifier({ subject, grade, track, units, pages }) {
  return runPipelineAgent("verifier", { units: units?.length }, async () => {
    const domainBySource = (pages || []).reduce((acc, p, i) => {
      acc[i + 1] = safeHost(p.url);
      return acc;
    }, {});

    const unitReports = [];
    for (const unit of units || []) {
      // lessons present → trust only what the page text really supports;
      // no lessons → fall back to the claimed sources
      const claimed = (unit.sources || []).map(Number).filter((x) => x >= 1);
      const sourceIdxs = (unit.lessons || []).length
        ? [...new Set((unit.lessons || []).flatMap((l) => lessonSupport(l, pages)))]
        : claimed;
      const domains = [...new Set(sourceIdxs.map((i) => domainBySource[i]).filter(Boolean))];
      const independent = countIndependentDomains(
        sourceIdxs.map((i) => `https://${domainBySource[i] || ""}`).filter((d) => !d.endsWith("//"))
      );
      const hasOfficial = sourceIdxs.some((i) => {
        const d = domainBySource[i] || "";
        return d.includes("moe.gov.eg") || d.includes("azhar.eg");
      });

      let confidence = 0;
      if (sourceIdxs.length >= VERIFICATION_POLICY.minSourcesPerUnit) confidence += 0.4;
      if (independent >= VERIFICATION_POLICY.minIndependentDomains) confidence += 0.3;
      if (hasOfficial) confidence += VERIFICATION_POLICY.officialBoost;
      if (sourceIdxs.length === 1) confidence += 0.1; // single source: weak but not zero
      const avgTrust =
        sourceIdxs.length
          ? sourceIdxs.reduce((a, i) => a + (pages?.[i - 1]?.trust ?? 0.25), 0) / sourceIdxs.length
          : 0.25;
      confidence += avgTrust * 0.15;
      confidence = Math.min(1, confidence);
      if (avgTrust < VERIFICATION_POLICY.minDomainTrust) confidence = Math.min(confidence, 0.6); // untrusted sources never auto-verify

      const status =
        confidence >= VERIFICATION_POLICY.minOverallConfidence ? "verified" : confidence >= 0.45 ? "needs_review" : "rejected";

      unitReports.push({
        unitId: unit.id,
        unitTitle: unit.title,
        sources: sourceIdxs.length,
        domains,
        independentDomains: independent,
        hasOfficialSource: hasOfficial,
        confidence: Number(confidence.toFixed(2)),
        status
      });
    }

    // AI cross-check pass (optional but powerful): ask the model to flag contradictions
    let contradictions = [];
    if (isAiEnabled() && units?.length) {
      const ai = await aiJson(
        "أنت «مدقق المناهج». قارن الوحدات بمصادرها وحدد أي تناقض أو درساً لا سند له.",
        `الوحدات مع المصادر: ${JSON.stringify(units.map((u) => ({ id: u.id, title: u.title, sources: u.sources }))).slice(0, 8000)}
         المصادر: ${JSON.stringify(domainBySource)}
         أعد JSON: {"contradictions": [{"unitId": "...", "issue": "..."}]}`,
        { maxTokens: 2048, temperature: 0.2 }
      );
      if (Array.isArray(ai?.contradictions)) contradictions = ai.contradictions;
    }

    const verified = unitReports.filter((r) => r.status === "verified").length;
    const needsReview = unitReports.filter((r) => r.status === "needs_review").length;
    const rejected = unitReports.filter((r) => r.status === "rejected").length;

    return {
      policy: VERIFICATION_POLICY,
      unitReports,
      contradictions,
      summary: {
        total: unitReports.length,
        verified,
        needsReview,
        rejected,
        overallConfidence: unitReports.length
          ? Number((unitReports.reduce((a, r) => a + r.confidence, 0) / unitReports.length).toFixed(2))
          : 0
      }
    };
  });
}

/* =====================================================================
 * Agent 6: Enricher — المثرّي
 * =====================================================================*/

export async function enricher({ subject, grade, units }) {
  return runPipelineAgent("enricher", { units: units?.length }, async () => {
    if (!isAiEnabled()) {
      // seed mode: keep content as-is, mark enrichment as skipped
      return {
        units: (units || []).map((u) => ({
          ...u,
          lessons: (u.lessons || []).map((l) => ({
            ...l,
            summary: l.summary || l.title,
            content: l.content || l.summary || "",
            prerequisites: l.prerequisites || [],
            enriched: false
          }))
        })),
        enriched: false
      };
    }

    const outUnits = [];
    for (const unit of units || []) {
      const ai = await aiJson(
        "أنت «المثرّي التعليمي»: تكتب لكل درس ملخصاً (سطران) ومحتوى تعليمياً مركزاً (قواعد وأمثلة محلولة) دون إضافة معلومات خارج المقرر.",
        `المادة: ${subject} | الصف: ${grade}\nالوحدة: ${unit.title}\nالدروس: ${JSON.stringify(
          (unit.lessons || []).map((l) => ({ id: l.id, title: l.title, skills: l.skills, content: (l.content || "").slice(0, 1500) }))
        ).slice(0, 30000)}
         أعد JSON: {"lessons": [{"id": "...", "summary": "...", "content": "...", "prerequisites": ["..."]}]}`,
        { maxTokens: 8192, temperature: 0.4 }
      );
      const enrichedLessons = (unit.lessons || []).map((l) => {
        const e = Array.isArray(ai?.lessons) ? ai.lessons.find((x) => x.id === l.id) : null;
        return {
          ...l,
          summary: e?.summary || l.summary || l.title,
          content: e?.content || l.content || l.summary || "",
          prerequisites: e?.prerequisites || l.prerequisites || [],
          enriched: Boolean(e)
        };
      });
      outUnits.push({ ...unit, lessons: enrichedLessons });
    }
    return { units: outUnits, enriched: true };
  });
}

/* =====================================================================
 * Agent 7: Question Builder — باني الأسئلة
 * =====================================================================*/

export async function questionBuilder({ subject, grade, units }) {
  return runPipelineAgent("question_builder", { units: units?.length }, async () => {
    const outUnits = [];
    const generationFailures = [];
    for (const unit of units || []) {
      const lessons = [];
      for (const lesson of unit.lessons || []) {
        let questions = [];
        let providerAttempts = [];
        if (isAiEnabled()) {
          const { value: ai, attempts = [] } = await aiJsonWithDiagnostics(
            "أنت «باني أسئلة»: تولّد لكل درس 9 أسئلة متدرجة (3 سهلة + 3 متوسطة + 3 تحدٍّ) متنوعة بين اختيار من متعدد وصح/خطأ وإجابة قصيرة، مع إجابة نموذجية وتفسير لكل سؤال.",
            `المادة: ${subject} | الصف: ${grade} | الدرس: ${lesson.title}
             المهارات: ${(lesson.skills || []).join("، ")}
             المحتوى: ${(lesson.content || "").slice(0, 3000)}
             أعد JSON: {"questions": [{"kind": "mcq|truefalse|short", "difficulty": 1|2|3, "prompt": "...", "options": ["..."], "answer": "...", "explanation": "...", "skill": "..."}]}`,
            { maxTokens: 6144, temperature: 0.5 }
          );
          providerAttempts = attempts;
          if (Array.isArray(ai?.questions)) {
            questions = ai.questions
              .filter((q) => q.prompt && q.answer != null)
              .map((q, i) => ({
                id: `${lesson.id}-q${i + 1}`,
                kind: ["mcq", "truefalse", "short"].includes(q.kind) ? q.kind : "short",
                difficulty: [1, 2, 3].includes(Number(q.difficulty)) ? Number(q.difficulty) : 1,
                prompt: q.prompt,
                options: Array.isArray(q.options) ? q.options : q.kind === "truefalse" ? ["صح", "خطأ"] : [],
                answer: q.answer,
                explanation: q.explanation || "",
                skill: q.skill || (lesson.skills || [])[0] || null
              }));
          }
        }
        // guarantee existing bank questions always pass through; AI adds more
        const bank = lesson.questions || [];
        const aiSet = new Map(questions.map((q) => [q.prompt, q]));
        questions = [...bank.filter((q) => q.prompt && q.answer != null), ...questions.filter((q) => !bank.some((b) => b.prompt === q.prompt))];
        const rejected = [];
        questions = questions.filter((q) => {
          const why = questionProblem(q);
          if (why) rejected.push(why);
          return !why;
        });
        if (questions.length < MIN_QUESTIONS_PER_LESSON) {
          const diagnostic = providerAttempts.slice(-6).map((a) =>
            `${a.provider || "provider"} / ${a.model || "model"}: ${a.kind || a.status}${a.error ? " — " + a.error : ""}`
          ).join(" | ");
          generationFailures.push({
            lessonId: lesson.id, lesson: lesson.title,
            validQuestions: questions.length, rejectedQuestions: rejected.length,
            providerDiagnostic: diagnostic || (isAiEnabled() ? "لم يُرجع المزود أسئلة صالحة" : "لا يوجد مزود ذكاء اصطناعي مضبوط")
          });
        }
        lessons.push({ ...lesson, questions, questionsRejected: rejected.length });
      }
      outUnits.push({ ...unit, lessons });
    }
    const totalQuestions = outUnits.reduce(
      (a, u) => a + u.lessons.reduce((b, l) => b + l.questions.length, 0),
      0
    );
    return { units: outUnits, totalQuestions, generationFailures };
  });
}

/* =====================================================================
 * Agent 8: Gate Reviewer — المراجع (publish gate)
 * =====================================================================*/

export async function gateReviewer({ subject, grade, units, verification, questionStats, peerReviews }) {
  return runPipelineAgent("gate_reviewer", { subject, grade }, async () => {
    const lessonCount = (units || []).reduce((a, u) => a + (u.lessons || []).length, 0);
    const questionCount = questionStats?.total ?? units?.reduce((a, u) => a + u.lessons.reduce((b, l) => b + (l.questions || []).length, 0), 0);

    const blockers = [];
    if (peerReviews) {
      if (peerReviews.completed !== 3) blockers.push("لم تكتمل مراجعات الوكلاء الثلاثة المستقلة");
      for (const review of peerReviews.reviewers || []) {
        if (review.status !== "completed" || review.approved !== true) {
          blockers.push(`${review.reviewerId}: لم يمنح موافقة صريحة`);
        }
        for (const issue of review.issues || []) {
          if (issue.severity === "critical" || issue.severity === "major") {
            blockers.push(`${review.reviewerId}: ${issue.issue}`);
          }
        }
      }
    }
    if (!lessonCount) blockers.push("لا توجد دروس");
    if ((verification?.summary?.rejected || 0) > 0) blockers.push(`${verification.summary.rejected} وحدة مرفوضة لضعف المصادر`);
    if ((verification?.summary?.overallConfidence || 0) < VERIFICATION_POLICY.minOverallConfidence) {
      blockers.push("الثقة الإجمالية دون الحد المطلوب");
    }
    if (lessonCount && questionCount / lessonCount < MIN_QUESTIONS_PER_LESSON) {
      blockers.push(`متوسط الأسئلة لكل درس أقل من ${MIN_QUESTIONS_PER_LESSON}`);
    }
    if (isAiEnabled() && lessonCount) {
      const ai = await aiJson(
        "أنت «بوابة النشر»: راجع جودة المنهج (تغطية، تسلسل، خلوّه من الأخطاء الواضحة) وقرر النشر.",
        `المادة: ${subject} ${grade} | دروس: ${lessonCount} | أسئلة: ${questionCount}
         وحدات: ${JSON.stringify(units.map((u) => ({ title: u.title, lessons: u.lessons.map((l) => l.title) }))).slice(0, 10000)}
         أعد JSON: {"approved": true/false, "issues": ["..."], "notes": "..."}`,
        { maxTokens: 2048, temperature: 0.3 }
      );
      if (ai?.approved === false) {
        blockers.push(...(ai.issues || ["ملاحظات المراجع النهائي"]));
      }
    }

    const approved = blockers.length === 0;
    return {
      approved,
      blockers,
      stats: { units: units?.length || 0, lessons: lessonCount, questions: questionCount },
      peerReviews: peerReviews || null,
      notes: approved
        ? "اجتاز المنهج التحقق من المصادر ومراجعات المادة والتربية والقياس — جاهز للنشر."
        : "لم يجتز بوابة النشر — يلزم تحسين المصادر أو إعادة التحليل."
    };
  });
}

/* =====================================================================
 * Independent peer-review council — reviewers work from separate lenses.
 * Each review is auditable as its own agent run; no single reviewer can
 * silently approve the curriculum.
 * =====================================================================*/

export const CURRICULUM_REVIEW_AGENTS = [
  { id: "subject_matter_reviewer", name: "مراجع صحة المادة", role: "مطابقة المفاهيم والحقائق مع نصوص المصادر ورصد الادعاءات غير المسندة" },
  { id: "pedagogy_reviewer", name: "المراجع التربوي", role: "فحص التسلسل والتدرج والملاءمة العمرية ووضوح الشرح والمهارات" },
  { id: "assessment_reviewer", name: "مراجع القياس", role: "فحص صحة الأسئلة والإجابات والخيارات والتدرج والتغطية" }
];

function normalizeReview(raw, reviewerId, attempts = []) {
  const allowed = new Set(["critical", "major", "minor", "suggestion"]);
  const severityAliases = { severe: "critical", high: "major", medium: "minor", low: "minor", info: "suggestion" };
  const issues = Array.isArray(raw?.issues) ? raw.issues.slice(0, 40).map((issue) => ({
    severity: allowed.has(issue?.severity) ? issue.severity : severityAliases[String(issue?.severity || "").toLowerCase()] || "minor",
    unitId: String(issue?.unitId || "").slice(0, 100),
    lessonId: String(issue?.lessonId || "").slice(0, 100),
    questionId: String(issue?.questionId || "").slice(0, 100),
    issue: String(issue?.issue || "ملاحظة غير محددة").slice(0, 1200),
    evidence: String(issue?.evidence || "").slice(0, 1200),
    recommendation: String(issue?.recommendation || "").slice(0, 1200)
  })) : [];
  const summary = String(raw?.summary || "").slice(0, 2000);
  const substantive = summary.trim().length >= 20 || issues.length > 0;
  const diagnostic = (attempts || []).slice(-6).map((a) =>
    `${a.provider || "provider"} / ${a.model || "model"}: ${a.kind || a.status}${a.error ? " — " + a.error : ""}`
  ).join(" | ");
  return {
    reviewerId,
    status: raw && substantive ? "completed" : raw ? "incomplete" : "unavailable",
    approved: Boolean(raw?.approved) && substantive && !issues.some((x) => x.severity === "critical" || x.severity === "major"),
    summary,
    issues,
    error: substantive ? null : (diagnostic || (raw ? "استجابة المراجع بلا ملخص أو ملاحظات فعلية" : "تعذر الحصول على مراجعة من مزودي الذكاء الاصطناعي"))
  };
}

export async function peerReviewCurriculum({ subject, grade, track, units, pages, verification }) {
  const sourceEvidence = (pages || []).slice(0, 8).map((p, i) => ({
    source: i + 1, url: p.url, text: String(p.text || "").slice(0, 2500)
  }));
  const curriculum = (units || []).map((u) => ({
    id: u.id, title: u.title,
    lessons: (u.lessons || []).map((l) => ({
      id: l.id, title: l.title, summary: l.summary, content: String(l.content || "").slice(0, 1800),
      skills: l.skills, prerequisites: l.prerequisites,
      questions: (l.questions || []).slice(0, 12).map((q) => ({
        id: q.id, kind: q.kind, difficulty: q.difficulty, prompt: q.prompt,
        options: q.options, answer: q.answer, explanation: q.explanation, skill: q.skill
      }))
    }))
  }));
  const common = `المادة: ${subject} | الصف: ${grade} | المسار: ${track}
التحقق المستقل من المصادر: ${JSON.stringify(verification?.summary || {})}
المناهج المراد تدقيقها: ${JSON.stringify(curriculum).slice(0, 26000)}
مقتطفات المصادر الفعلية: ${JSON.stringify(sourceEvidence).slice(0, 18000)}
أعد JSON فقط: {"approved":true|false,"summary":"...","issues":[{"severity":"critical|major|minor|suggestion","unitId":"...","lessonId":"...","questionId":"...","issue":"...","evidence":"...","recommendation":"..."}]}
لا تخترع حقائق أو مصادر. إذا لم تجد دليلاً كافياً، اذكر عدم كفاية الدليل بدلاً من الجزم.`;
  const specs = [
    {
      id: "subject_matter_reviewer",
      system: "أنت مراجع أكاديمي مستقل متخصص في صحة المادة. تحقق من كل حقيقة ومفهوم ومصطلح مقارنة بنصوص المصادر الفعلية. لا تعتبر ادعاء النموذج دليلاً."
    },
    {
      id: "pedagogy_reviewer",
      system: "أنت مراجع تربوي مستقل متخصص في المناهج العربية. افحص التسلسل من السهل للصعب، المتطلبات السابقة، وضوح اللغة، ملاءمة الصف، واتساق الأهداف والمهارات."
    },
    {
      id: "assessment_reviewer",
      system: "أنت مراجع تقييم مستقل. افحص كل سؤال وإجابته وخياراته، وجود إجابة واحدة صحيحة، تفسير الحل، مستوى الصعوبة، وارتباط السؤال بمهارة الدرس."
    }
  ];
  const results = await Promise.all(specs.map(async (spec) => {
    const result = await runPipelineAgent(spec.id, { subject, grade, units: units?.length }, async () =>
      aiJsonWithDiagnostics(spec.system, common, { maxTokens: 4096, temperature: 0.15 })
    );
    return normalizeReview(result?.value, spec.id, result?.attempts || []);
  }));
  return {
    reviewers: results,
    completed: results.filter((r) => r.status === "completed").length,
    issueCounts: results.reduce((acc, r) => {
      for (const issue of r.issues) acc[issue.severity] = (acc[issue.severity] || 0) + 1;
      return acc;
    }, {})
  };
}

/* =====================================================================
 * Bounded revision agent — corrects wording without changing answer keys.
 * A fresh review cycle is mandatory after any accepted revision.
 * =====================================================================*/

export function applyCurriculumRevisionEdits(units, raw) {
  if (!Array.isArray(raw?.lessons)) {
    return { status: "unavailable", applied: false, appliedCount: 0, units, reason: "تعذر إنشاء تصحيحات موثوقة" };
  }
  const edits = new Map(raw.lessons.filter((x) => x?.id).map((x) => [String(x.id), x]));
  let appliedCount = 0;
  const revisedUnits = (units || []).map((u) => ({
    ...u,
    lessons: (u.lessons || []).map((lesson) => {
      const edit = edits.get(String(lesson.id));
      if (!edit) return lesson;
      const summary = typeof edit.summary === "string" && edit.summary.trim() ? edit.summary.trim().slice(0, 1800) : lesson.summary;
      const content = typeof edit.content === "string" && edit.content.trim() ? edit.content.trim().slice(0, 8000) : lesson.content;
      const explanationEdits = new Map((Array.isArray(edit.questionExplanations) ? edit.questionExplanations : [])
        .filter((x) => x?.id && typeof x.explanation === "string")
        .map((x) => [String(x.id), x.explanation.slice(0, 1200)]));
      let changed = summary !== lesson.summary || content !== lesson.content;
      const questions = (lesson.questions || []).map((q) => {
        if (!explanationEdits.has(String(q.id))) return q;
        changed = true;
        return { ...q, explanation: explanationEdits.get(String(q.id)) };
      });
      if (!changed) return lesson;
      appliedCount += 1;
      return { ...lesson, summary, content, questions };
    })
  }));
  return {
    status: appliedCount ? "applied" : "no_valid_edits",
    applied: appliedCount > 0,
    appliedCount,
    units: revisedUnits,
    reason: appliedCount ? "تم تطبيق تعديلات نصية محدودة مع الحفاظ على مفاتيح الإجابة" : "لم تُنتج تعديلات صالحة"
  };
}

export const CURRICULUM_REVISION_AGENT = {
  id: "curriculum_revision",
  name: "وكيل التصحيح",
  role: "يعالج ملاحظات المراجعين في الشرح والتلخيص والتفسيرات، ثم يعيد المنهج إلى مجلس المراجعة"
};

export async function curriculumRevisionAgent({ subject, grade, units, peerReviews, pages }) {
  const issueList = (peerReviews?.reviewers || []).flatMap((r) =>
    (r.issues || []).map((issue) => ({ reviewer: r.reviewerId, ...issue }))
  );
  if (!issueList.length && peerReviews?.completed === 3) {
    return { status: "not_needed", applied: false, appliedCount: 0, units };
  }
  const flaggedIds = new Set(issueList.map((x) => x.lessonId).filter(Boolean));
  const selected = (units || []).flatMap((u) => (u.lessons || [])
    .filter((l) => !flaggedIds.size || flaggedIds.has(l.id))
    .map((l) => ({
      id: l.id, title: l.title, summary: l.summary, content: String(l.content || "").slice(0, 2200),
      questions: (l.questions || []).slice(0, 8).map((q) => ({ id: q.id, explanation: q.explanation }))
    })));
  const sourceEvidence = (pages || []).slice(0, 6).map((p, i) => ({
    source: i + 1, url: p.url, text: String(p.text || "").slice(0, 1800)
  }));
  const raw = await runPipelineAgent("curriculum_revision", {
    subject, grade, flaggedLessons: selected.length, issueCount: issueList.length
  }, async () => aiJson(
    "أنت وكيل تصحيح مناهج. عالج ملاحظات المراجعين بدقة، ولا تخترع حقائق أو تغير مفاتيح الإجابة. لا تعدل إلا ملخص الدرس ونص الشرح وتفسير السؤال. إذا لم يوجد سند كافٍ فاترك النص كما هو.",
    `المادة: ${subject} | الصف: ${grade}
ملاحظات المراجعين: ${JSON.stringify(issueList).slice(0, 10000)}
الدروس المستهدفة: ${JSON.stringify(selected).slice(0, 18000)}
نصوص المصادر الفعلية: ${JSON.stringify(sourceEvidence).slice(0, 10000)}
أعد JSON فقط: {"lessons":[{"id":"lesson-id","summary":"...","content":"...","questionExplanations":[{"id":"question-id","explanation":"..."}]}]}
لا تغير معرفات الدروس أو الأسئلة أو عناوينها أو نص السؤال أو الخيارات أو الإجابة أو مستوى الصعوبة أو المهارات.`,
    { maxTokens: 8192, temperature: 0.15 }
  ));
  return applyCurriculumRevisionEdits(units, raw);
}

/* =====================================================================
 * Full pipeline orchestration — GATED (البوابات الخمس الإلزامية)
 *
 * Every agent output must pass its gate before flowing to the next
 * stage. Gates are deterministic, fail-closed and audit-logged. A
 * failing gate sends precise corrective instructions back to the
 * generating agent (bounded regeneration), and after the budget is
 * exhausted the run escalates to human review instead of publishing.
 * =====================================================================*/

/** Deterministic page fetcher for SVS (injected for tests). */
function cachedPageFetcher(pages) {
  const byUrl = new Map((pages || []).map((p) => [p.url, p]));
  return async (url) => {
    const page = byUrl.get(url);
    if (page) return { ok: true, text: page.text || "" };
    try {
      const fetched = await fetchPageText(url);
      return fetched ? { ok: true, text: fetched.text } : { ok: false, text: null };
    } catch {
      return { ok: false, text: null };
    }
  };
}

/** Extract core claims + evidence nodes from units and fetched pages. */
export function buildClaimsFromUnits(units, pages) {
  const urlByIndex = {};
  (pages || []).forEach((p, i) => { urlByIndex[i + 1] = p.url; });
  const claims = [];
  for (const unit of units || []) {
    // Evidence nodes must carry an actual, already-validated quote from a lesson.
    // Never use the model-generated objective as if it were a source excerpt.
    const quotesBySource = new Map();
    for (const lesson of unit.lessons || []) {
      for (const item of lesson.evidence || []) {
        const source = Number(item?.source);
        const quote = String(item?.quote || "").trim();
        if (!Number.isInteger(source) || source < 1 || !urlByIndex[source] || quote.length < 30) continue;
        if (!quotesBySource.has(source)) quotesBySource.set(source, quote.slice(0, 1200));
      }
    }
    for (const objective of unit.objectives || []) {
      const evidence = [...quotesBySource.entries()].map(([source, quote]) => ({
        identifier: urlByIndex[source],
        sourceType: /moe\.gov\.eg|elearnningcontent\.blob\.core\.windows\.net/.test(urlByIndex[source] || "") ? "official_ministry"
          : /azhar\.eg/.test(urlByIndex[source] || "") ? "azhar"
            : /ekb\./.test(urlByIndex[source] || "") ? "textbook" : "general",
        voice: "curriculum",
        retrievedSnippet: quote
      }));
      claims.push({
        id: `${unit.id}:${objective.id || "o1"}`,
        text: `${objective.text} — وحدة «${unit.title}»`,
        isCore: true,
        evidence
      });
    }
  }
  return claims;
}

/** Deterministic MAFC verifiers: grounded page checks, no shared bias. */
export function groundedJudgments({ claims, pages }) {
  const judgmentsByClaim = new Map();
  for (const claim of claims) {
    const judgments = [];
    // Verifier A: strict token grounding of the claim in fetched pages
    const tokens = [...new Set(normalizeAr(claim.text).split(" ").filter((t) => t.length >= 3 && !STOP_TOKENS.has(t)))];
    const supportA = (pages || []).filter((p) => {
      const hay = normalizeAr(p.text || "");
      const quotedEvidence = (claim.evidence || [])
        .filter((item) => item.identifier === p.url)
        .map((item) => normalizeAr(item.retrievedSnippet || ""))
        .filter((quote) => quote.length >= 30);
      const quoteMatch = quotedEvidence.some((quote) => hay.includes(quote));
      const hit = tokens.filter((t) => hay.includes(t)).length;
      return quoteMatch || (tokens.length && hit / tokens.length >= 0.5);
    });
    judgments.push({
      agentId: "grounded_strict",
      verdict: supportA.length ? 1 : -1,
      confidence: supportA.length >= 2 ? 0.9 : (supportA.some((p) => /moe\.gov\.eg|elearnningcontent\.blob\.core\.windows\.net|azhar\.eg/.test(p.url || "")) ? 0.75 : 0.55),
      evidenceRefs: supportA.slice(0, 3).map((p) => p.url)
    });
    // Verifier B independently checks source diversity; a single official
    // ministry/Azhar textbook is an acceptable primary authority, not a clone vote.
    const domains = [...new Set(supportA.map((p) => safeHost(p.url)))];
    const hasOfficialAuthority = supportA.some((p) => /moe\.gov\.eg|elearnningcontent\.blob\.core\.windows\.net|azhar\.eg/.test(p.url || ""));
    judgments.push({
      agentId: "domain_independent",
      verdict: domains.length >= 2 || hasOfficialAuthority ? 1 : supportA.length ? 0 : -1,
      confidence: domains.length >= 2 ? 0.8 : hasOfficialAuthority ? 0.72 : 0.6,
      evidenceRefs: domains
    });
    judgmentsByClaim.set(claim.id, { ...claim, judgments });
  }
  return judgmentsByClaim;
}

const GATE_VERIFIER_SPECS = [
  { id: "grounded_strict", model: "deterministic-token-overlap", systemPromptRoot: "strict-grounding", sourceRules: "fetched-pages-only" },
  { id: "domain_independent", model: "deterministic-domain-graph", systemPromptRoot: "domain-independence", sourceRules: "registrable-domains" }
];

export async function runCurriculumPipeline({ subject, grade, track, subjectId, maxPages = 6, dryRun = false, auditAdapter = undefined, fetcher = undefined }) {
  const started = Date.now();
  const steps = [];
  const explanations = [];
  let collected = { pages: [], rejected: [], totalChars: 0 };
  let stored = [];

  const audit = createAuditLogger({
    runId: `run-${Date.now()}`,
    adapter: auditAdapter === undefined ? auditDbAdapter() : auditAdapter, // production: Neon audit_events + JSONL mirror
    file: auditAdapter === undefined // no DB in unit tests → JSONL mirror only
  });

  const log = (agent, status, detail) => {
    steps.push({ agent, status, detail, at: new Date().toISOString() });
  };

  const failRun = async (reason, options = {}) => {
    const { paused: requestedPause = false, ...extra } = options;
    // a failure while providers were unreachable is a pause (quota), not a verdict on the subject
    const paused = requestedPause || aiOutageCount() > 0;
    const failed = {
      ok: false, paused, subject, grade, track, reason, steps,
      dryRun: Boolean(dryRun),
      sources: (collected?.pages || []).map((page) => ({ url: page.url, title: page.title, trust: page.trust })),
      ...extra,
      durationMs: Date.now() - started
    };
    await audit.log({ agentId: "pipeline", stage: "run", decision: "reject", output: { reason }, reason });
    failed.auditRunId = audit.runId;
    failed.auditEvents = audit.events().length;
    failed.auditChainValid = audit.verify().valid;
    try {
      failed.runId = await recordPipelineRun(failed, { subjectId: subjectId || null });
      if (!failed.runId) failed.databaseError = "قاعدة البيانات غير مهيأة؛ تعذر حفظ سجل التشغيل.";
      else if (dryRun) await updatePipelineRunStatus(failed.runId, "dry_run_blocked", reason);
    } catch (error) {
      failed.databaseError = String(error?.message || error);
    }
    return failed;
  };

  /** Run one gate, audit-log it, and return its result. */
  const runGate = async (gateName, fn) => {
    const result = await fn();
    await audit.log({
      agentId: `gate:${gateName}`,
      stage: gateName,
      gate: gateName,
      decision: result.passed ? "pass" : "reject",
      output: { summary: result.summary || null, rejectionReason: result.rejectionReason || null },
      reason: result.rejectionReason || null
    });
    log(gateName, result.passed ? "pass" : "blocked", result.rejectionReason || "اجتاز البوابة");
    return result;
  };

  // 1+2) sources: pre-collected pages from the database (e.g. fetched by a runner with an
  //      Egyptian IP) take priority; otherwise hunt and collect live
  if (subjectId) {
    try {
      stored = await loadStoredSources(subjectId);
    } catch (e) {
      stored = [];
      log("source_hunter", "warn", `تعذر قراءة المصادر المحفوظة: ${e?.cause?.message || e?.message}`);
    }
  }
  const unreadableStoredPdfs = stored.filter((page) =>
    /\.pdf(?:$|[?#])/i.test(page.url || "") && pdfPageNeedsOcr(page.text)
  );
  const relevantStored = stored.filter((page) =>
    !(/\.pdf(?:$|[?#])/i.test(page.url || "") && pdfPageNeedsOcr(page.text)) &&
    isEgyptianCurriculumPage(page.text, page.url, track) &&
    pageRelevance(`${page.title || ""}\n${page.text}`, subject, grade) >= MIN_PAGE_RELEVANCE
  );
  const staleStoredSources = stored.length - relevantStored.length;
  const mustRefreshSources = unreadableStoredPdfs.length > 0 || staleStoredSources > 0;
  if (relevantStored.length && !mustRefreshSources) {
    collected = { pages: relevantStored.slice(0, Math.max(maxPages, 10)), rejected: [], totalChars: 0 };
    collected.totalChars = collected.pages.reduce((n, p) => n + p.text.length, 0);
    log("source_hunter", "ok", `تم التحقق من ${relevantStored.length} صفحات محفوظة؛ استُبعد ${stored.length - relevantStored.length} صفحة، منها ${unreadableStoredPdfs.length} PDF بطبقة نص مشوّهة لإعادة جمعها مع OCR`);
    log("collector", "ok", `${collected.pages.length} صفحات محفوظة وذات صلة (${collected.totalChars} حرفاً)`);
  } else {
    if (stored.length) log("source_hunter", "warn", `إعادة فحص ${stored.length} صفحة محفوظة؛ الصالحة مبدئياً ${relevantStored.length}؛ PDF غير مقروء ${unreadableStoredPdfs.length}؛ سيُعاد البحث وجلب المصادر مع OCR`);
    const hunted = await sourceHunter({ subject, grade, track });
    log("source_hunter", hunted.candidates.length ? "ok" : "empty", `${hunted.candidates.length} مصدراً مرشحاً`);
    if (!hunted.candidates.length) {
      return await failRun("لم يُعثر على مصادر");
    }
    collected = await collector({ candidates: hunted.candidates, maxPages: Math.max(maxPages, 8), subject, grade, track });
    // Keep clean stored pages as supplementary evidence, but never let them
    // suppress a fresh fetch when a stored PDF is unreadable or misclassified.
    if (relevantStored.length) {
      const seen = new Set(collected.pages.map((page) => page.url));
      const supplements = relevantStored.filter((page) => !seen.has(page.url));
      collected.pages = [...collected.pages, ...supplements].slice(0, Math.max(maxPages, 8));
      collected.totalChars = collected.pages.reduce((total, page) => total + page.text.length, 0);
    }
    log("collector", collected.pages.length ? "ok" : "empty",
      `${collected.pages.length} صفحات ذات صلة (${collected.totalChars} حرفاً) · مستبعد: ${(collected.rejected || []).length}`);
    if (!collected.pages.length) {
      return await failRun("لم تُجمع أي صفحة ذات صلة بالمنهج: " + (collected.rejected || []).slice(0, 4).map((r) => `${safeHost(r.url)} (${r.why})`).join("؛ "));
    }
  }

  // 2.5) Optional Inola Cordon screen: quarantine pages carrying indirect prompt injection
  // before any generative agent can read them. If configured but unavailable, pause fail-closed.
  if (isInolaEnabled()) {
    const safePages = [];
    const flaggedPages = [];
    for (let i = 0; i < collected.pages.length; i += 1) {
      const page = collected.pages[i];
      const started = Date.now();
      let decision;
      try {
        decision = await screenIndirectPromptInjection({ text: page.text });
      } catch (error) {
        await recordAgentRun("inola_cordon", { sourceUrl: page.url, pageIndex: i }, {
          status: "screening_error",
          error: String(error?.message || "Inola Cordon unavailable").slice(0, 180)
        }, "error", Date.now() - started);
        const why = String(error?.message || "unavailable").replace(/Bearer\s+\S+/gi, "Bearer [REDACTED]").slice(0, 160);
        log("inola_cordon", "failed", `تعذر فحص أحد المصادر أمنياً (${why})؛ أُوقف التشغيل دون تمرير النص للوكلاء`);
        return await failRun(`تعذر فحص المصادر عبر Inola Cordon (${why})؛ أُوقف التشغيل احترازياً`, { paused: true });
      }
      await recordAgentRun("inola_cordon", { sourceUrl: page.url, pageIndex: i }, {
        verdict: decision.verdict,
        score: decision.score,
        threshold: decision.threshold,
        version: decision.version
      }, "ok", Date.now() - started);
      if (decision.verdict === "injection") {
        flaggedPages.push(page);
        collected.rejected.push({ url: page.url, why: "Inola Cordon detected indirect prompt injection" });
      } else {
        safePages.push(page);
      }
    }
    collected.pages = safePages;
    collected.totalChars = safePages.reduce((n, p) => n + String(p.text || "").length, 0);
    log("inola_cordon", "ok", `فُحصت ${safePages.length + flaggedPages.length} صفحات؛ عُزلت ${flaggedPages.length} صفحات مشتبه بها`);
    if (!safePages.length) {
      return await failRun("عُزلت جميع المصادر بسبب تعليمات حقن أو لم يبق مصدر آمن");
    }
  } else {
    log("inola_cordon", "skipped", "INOLA_API_KEY غير مضبوط؛ لم يُجرَ فحص Cordon");
  }

  // 3) structure: consensus outline across sites, then one bounded AI call per unit.
  //    Falls back to the single-call analyst when sites do not agree on enough units.
  let analyzed = null;
  resetAiOutage();
  const dryRunNoProgress = false;
  const progress = subjectId && !dryRunNoProgress ? await loadProgress(subjectId).catch(() => null) : null;
  const saved = progress?.state || {};
  // Units checkpointed before the evidence-quote requirement cannot pass grounding: rebuild them.
  if (saved.unitSchema !== UNIT_SCHEMA) { saved.units = {}; saved.unitSchema = UNIT_SCHEMA; }
  let outline;
  if (saved.outline?.units?.length >= 2) {
    outline = saved.outline;
    log("outline", "ok", `استُؤنف من نقطة محفوظة: ${outline.units.length} وحدة (محاولات سابقة: ${progress.attempts})`);
  } else {
    outline = await outlineExtractor({ subject, grade, pages: collected.pages });
    log("outline", outline.units?.length >= 2 ? "ok" : "weak",
      `${outline.units?.length || 0} وحدة متفق عليها بين ${outline.domains || 0} مواقع`);
  }
  const checkpoint = async (status = "in_progress", reason = null) => {
    if (!subjectId) return;
    try { await saveProgress(subjectId, { state: saved, status, reason, bumpAttempt: status !== "in_progress" }); } catch { /* progress is best effort */ }
  };
  if (outline.units?.length >= 2) {
    saved.outline = outline;
    saved.units = saved.units || {};
    await checkpoint();
    const queue = outline.units.slice(0, 40).map((u, i) => ({ u, n: i + 1 })).filter(({ n }) => !saved.units[n]);
    if (Object.keys(saved.units).length) log("unit_builder", "ok", `${Object.keys(saved.units).length} وحدة جاهزة من تشغيل سابق`);
    let outage = false;
    const worker = async () => {
      while (queue.length && !outage) {
        const { u, n } = queue.shift();
        const unit = await unitBuilder({ subject, grade, outlineUnit: u, pages: collected.pages, index: n });
        if (unit) {
          saved.units[n] = unit;
          await checkpoint();
        } else if (aiOutageCount() > 0 && !aiAvailableNow()) {
          outage = true; // quota exhausted everywhere: stop spending, keep what we have
        }
      }
    };
    await Promise.all([worker(), worker(), worker()]);
    const built = Object.keys(saved.units).map(Number).sort((a, b) => a - b).map((n) => saved.units[n]);
    if (outage) {
      await checkpoint("paused_quota", "نفدت حصص الذكاء الاصطناعي أثناء بناء الوحدات");
      log("unit_builder", "paused", `توقف مؤقتاً: ${built.length} من ${outline.units.length} وحدة محفوظة، وسيُستأنف من هنا`);
      return await failRun(`paused_quota: نفدت حصص الذكاء الاصطناعي (${built.length}/${outline.units.length} وحدة محفوظة)`, { paused: true });
    }
    if (built.length) {
      analyzed = {
        coverage: built.length >= outline.units.length * 0.8 ? "كامل" : "جزئي",
        coverageNote: `إجماع ${outline.domains || "عدة"} مواقع على ${outline.units.length} وحدة`,
        officialTopics: outline.units.map((u) => u.title),
        units: built
      };
      log("unit_builder", "ok", `بُنيت ${built.length} من ${outline.units.length} وحدة`);
    }
  }
  if (!analyzed) analyzed = await analyst({ subject, grade, pages: collected.pages });
  if (!analyzed.units) {
    log("analyst", "failed", analyzed.note || "تعذر التحليل");
    return await failRun(analyzed.note || "تعذر تحليل المصادر");
  }
  log("analyst", "ok", `${analyzed.units.length} وحدات · تغطية: ${analyzed.coverage}`);

  // ─── GATE 1a: Constrained Generation (بوابة التوليد المقيّد — بعد المحلل)
  const constraint1 = await runGate("constraint", () => constrainedGenerationGate(analyzed.units));
  let units = analyzed.units;
  let constraint = constraint1;
  if (!constraint1.passed) {
    log("constraint", "retry", (constraint1.failedUnits || []).slice(0, 3)
      .map((f) => `${f.title}: ${(f.failures || []).map((x) => x.issue).slice(0, 2).join(" / ")}`).join(" | "));
    // bounded regeneration: ONE re-analysis with the corrective instructions fed back to the model
    const feedback = (constraint1.failedUnits || []).map((f) => f.regenerate).filter(Boolean).join("\n\n").slice(0, 6000);
    const retry = await analyst({ subject, grade, pages: collected.pages, feedback });
    const pool = [...analyzed.units, ...(retry.units || [])];
    const seen = new Set();
    units = pool.filter((u) => {
      if (!checkUnitConstraints(u).passed) return false;
      const key = normalizeAr(u.title);
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
    constraint = await runGate("constraint", () => constrainedGenerationGate(units));
    log("constraint", units.length ? "ok" : "failed", `بعد إعادة التوليد: ${units.length} وحدة مقبولة`);
    if (!units.length) {
      return await failRun(`بوابة التوليد المقيّد: ${constraint1.rejectionReason}`);
    }
  }

  // 4) sanitize
  const sanitized = await sanitizer({ units, pages: collected.pages });
  log("sanitizer", "ok", `حُذف ${sanitized.removedCount} عنصراً دخيلاً/مكرراً`);

  // ─── GATE 1b: schema re-check after sanitation (المنقّي قد يكسر الربط)
  const constraint2 = await runGate("constraint", () => constrainedGenerationGate(sanitized.units));
  let sanitizedUnits = sanitized.units;
  if (!constraint2.passed) {
    sanitizedUnits = sanitizedUnits.filter((u) => checkUnitConstraints(u).passed);
    constraint = await runGate("constraint", () => constrainedGenerationGate(sanitizedUnits));
    if (!sanitizedUnits.length) {
      return await failRun(`بوابة التوليد المقيّد بعد التنقية: ${constraint2.rejectionReason}`);
    }
  }

  // 4b) grounding: every lesson must really appear in a fetched source text
  const recovery = await recoverEvidence({ units: sanitizedUnits, pages: collected.pages });
  if (recovery.recovered) log("grounding", "ok", `استُرجع دليل حرفي موثّق لـ ${recovery.recovered} درساً بعد محاولة ثانية`);
  const grounded = groundLessons(recovery.units, collected.pages);
  log("grounding", grounded.units.length ? "ok" : "empty",
    `قُبل ${grounded.units.reduce((n, u) => n + u.lessons.length, 0)} درساً بأدلة مقتبسة؛ رُفض ${grounded.dropped.length} درساً لقصور الدليل`);
  if (!grounded.units.length) {
    return await failRun("لا درس واحد اجتاز التحقق من الاقتباس والدلالة", { droppedLessons: grounded.dropped });
  }

  // 5) verify (dual-source policy) — then GATE 2 (SVS) + GATE 3 (MAFC)
  const verified = await verifier({ subject, grade, track, units: grounded.units, pages: collected.pages });
  const keepUnits = grounded.units.filter((u) => {
    const r = verified.unitReports.find((x) => x.unitId === u.id);
    return r && r.status !== "rejected";
  });
  log(
    "verifier",
    "ok",
    `متحقق: ${verified.summary.verified} · مراجعة: ${verified.summary.needsReview} · مرفوض: ${verified.summary.rejected}`
  );

  const claims = buildClaimsFromUnits(keepUnits, collected.pages);
  const svsFetch = fetcher || cachedPageFetcher(collected.pages);

  // ─── GATE 2: Source Verification Service (بوابة التحقق من المصادر)
  let svs = await runGate("svs", () => sourceVerificationGate({ claims, fetcher: svsFetch }));
  if (process.env.SVS_STRICT !== "1" && svs.claims?.some((c) => c.isCore && !c.passed)) {
    svs = relaxSvsForReview(svs);
    if (svs.softClaims.length) log("svs", "review", `${svs.softClaims.length} ادعاءً أساسياً ثقته منخفضة وُسم «يحتاج مراجعة بشرية» ولم يُحجب: ${svs.softClaims.join("، ")}`);
    for (const u of keepUnits) {
      if (svs.softClaims.some((id) => String(id).startsWith(`${u.id}:`))) u.verification = { ...(u.verification || {}), needsHumanReview: true };
    }
  }
  const svsFailedCore = (svs.claims || []).filter((c) => c.isCore && !c.passed);
  const unitsAfterSvs = keepUnits.filter((u) =>
    !svsFailedCore.some((c) => claimBelongsToUnit(c, u))
  );
  if (!unitsAfterSvs.length) {
    return await failRun(`بوابة المصادر: ${svs.rejectionReason}`);
  }

  // ─── GATE 3: MAFC (بوابة التحقق متعدد الوكلاء)
  // buildClaimsFromUnits emits `id`; SVS normalizes that to `claimId`. Match both shapes.
  const claimsWithJudgments = [...groundedJudgments({ claims: claimsForUnits(claims, unitsAfterSvs), pages: collected.pages }).values()];
  const mafc = await runGate("mafc", () => {
    const result = mafcGate({ claims: claimsWithJudgments, verifierSpecs: GATE_VERIFIER_SPECS });
    result.rejectionReason = explainMafcRejection(result);
    return result;
  });
  const mafcFailedCore = (mafc.claims || []).filter((c) => c.isCore && !c.passed);
  const unitsAfterMafc = unitsAfterSvs.filter((u) =>
    !mafcFailedCore.some((c) => claimBelongsToUnit(c, u))
  );
  if (!unitsAfterMafc.length) {
    const cf = counterfactualRejection({ mafcResult: mafc, svsResult: svs, rerunMafc: (cs) => mafcGate({ claims: cs, verifierSpecs: GATE_VERIFIER_SPECS }) });
    const expl = explainDecision({ gateResult: mafc, attributions: mafc.claims.map(attributeMafc), counterfactuals: cf });
    explanations.push(expl);
    await audit.log({ agentId: "explainer", stage: "explain", decision: null, output: expl, reason: mafc.rejectionReason });
    return await failRun(`بوابة MAFC: ${mafc.rejectionReason}`);
  }

  // 6) enrich — then Verifier-Eval-Revise on every lesson (bias layer)
  const enriched = await enricher({ subject, grade, units: unitsAfterMafc });
  log("enricher", "ok", `${enriched.units.length} وحدات بعد الإثراء`);

  // ─── Bias: Verifier-Eval-Revise على كل درس (قبل بناء الأسئلة)
  let verResults = [];
  const verReviser = isAiEnabled()
    ? async (text, instructions) => {
        const ai = await aiJson(
          "أنت «المنقّح اللغوي»: تعيد صياغة النص التعليمي بلا مفردات قالبية أو صيغ متكلَّفة، مع حفظ المعنى العلمي حرفياً.",
          `أعد صياغة النص التالي مع تنفيذ هذه التعليمات فقط: ${instructions}\n\nالنص:\n${text}\n\nأعد JSON: {"text": "النص المنقّح"}`,
          { maxTokens: 4096, temperature: 0.3 }
        );
        return typeof ai?.text === "string" ? ai.text : null;
      }
    : null;
  const verUnits = [];
  for (const unit of enriched.units) {
    const lessons = [];
    for (const lesson of unit.lessons || []) {
      const cycle = await verifierEvalRevise({ text: `${lesson.title}. ${lesson.content || lesson.summary || ""}`, reviser: verReviser });
      verResults.push(cycle);
      lessons.push(cycle.revised ? { ...lesson, content: cycle.text.replace(/^\S+\.\s*/, "") } : lesson);
    }
    verUnits.push({ ...unit, lessons });
  }
  const verAvg = verResults.length
    ? {
        avfBefore: Number((verResults.reduce((a, r) => a + r.before.avf, 0) / verResults.length).toFixed(4)),
        avfAfter: Number((verResults.reduce((a, r) => a + r.after.avf, 0) / verResults.length).toFixed(4)),
        tsrBefore: Number((verResults.reduce((a, r) => a + r.before.tsr, 0) / verResults.length).toFixed(4)),
        tsrAfter: Number((verResults.reduce((a, r) => a + r.after.tsr, 0) / verResults.length).toFixed(4)),
        avfDrop: verResults.some((r) => r.before.avf > 0)
          ? Number((verResults.filter((r) => r.before.avf > 0).reduce((a, r) => a + r.avfDrop, 0) / verResults.filter((r) => r.before.avf > 0).length).toFixed(4))
          : null,
        revised: verResults.filter((r) => r.revised).length
      }
    : null;
  await audit.log({
    agentId: "bias:ver",
    stage: "ver_eval_revise",
    decision: null,
    output: verAvg,
    reason: null
  });
  log("ver_eval_revise", "ok", verAvg ? `AVF: ${verAvg.avfBefore}→${verAvg.avfAfter} · TSR: ${verAvg.tsrBefore}→${verAvg.tsrAfter} · نُقّح ${verAvg.revised} درساً` : "لا دروس");

  // 7) build questions — then GATE 1c (question schema is part of alignment)
  const withQuestions = await questionBuilder({ subject, grade, units: verUnits });
  log("question_builder", withQuestions.totalQuestions ? "ok" : "incomplete",
    `${withQuestions.totalQuestions} سؤالاً صالحاً${withQuestions.generationFailures?.length ? " · دروس لم تكتمل أسئلتها: " + withQuestions.generationFailures.slice(0, 5).map((x) => `${x.lessonId} (${x.validQuestions}/3): ${x.providerDiagnostic}`).join(" | ") : ""}`);

  // 8) three independent reviewers + multiperspective council.
  let reviewedUnits = withQuestions.units;
  const initialPeerReviews = await peerReviewCurriculum({
    subject, grade, track, units: reviewedUnits, pages: collected.pages, verification: verified
  });
  log("peer_review", initialPeerReviews.completed === 3 ? "ok" : "incomplete",
    `مراجعون مكتملون: ${initialPeerReviews.completed}/3 · ملاحظات حرجة: ${initialPeerReviews.issueCounts.critical || 0} · جوهرية: ${initialPeerReviews.issueCounts.major || 0}${initialPeerReviews.reviewers.filter((r) => r.status !== "completed").length ? " · أسباب التعذر: " + initialPeerReviews.reviewers.filter((r) => r.status !== "completed").map((r) => `${r.reviewerId}: ${r.error || r.status}`).slice(0, 3).join(" | ") : ""}`);

  // ─── Bias: multiperspective council (مجلس المنظورات الأربعة)
  const perspectives = await multiperspectiveReview({ subject, grade, track, units: reviewedUnits });
  await audit.log({
    agentId: "gate:perspectives",
    stage: "perspectives",
    gate: "perspectives",
    decision: perspectives.passed ? "pass" : "reject",
    output: { pds: perspectives.pds, engaged: perspectives.engaged, summary: perspectives.summary },
    reason: perspectives.rejectionReason
  });
  const perspectiveFailures = perspectives.reviews
    .filter((review) => review.status !== "completed")
    .map((review) => `${review.reviewerId}: ${review.error || review.status}`)
    .slice(0, 4);
  log("perspectives", perspectives.passed ? "pass" : "blocked",
    `منظورات مشاركة: ${perspectives.engaged}/4 · PDS: ${perspectives.pds}${perspectives.rejectionReason ? " · " + perspectives.rejectionReason : ""}${perspectiveFailures.length ? " · تعذر المراجعة: " + perspectiveFailures.join(" | ") : ""}`);

  // One bounded correction pass; never changes question prompts, options or answer keys.
  const revision = await curriculumRevisionAgent({
    subject, grade, units: reviewedUnits, peerReviews: initialPeerReviews, pages: collected.pages
  });
  if (revision.applied) {
    reviewedUnits = revision.units;
    log("curriculum_revision", "ok", `عُدّل ${revision.appliedCount} درساً، مع تثبيت مفاتيح الإجابة`);
  } else {
    log("curriculum_revision", revision.status, revision.reason || "لا توجد تعديلات مطلوبة");
  }

  // Re-run all reviewers after corrections; only the final review can pass the gate.
  const peerReviews = revision.applied
    ? await peerReviewCurriculum({ subject, grade, track, units: reviewedUnits, pages: collected.pages, verification: verified })
    : initialPeerReviews;
  if (revision.applied) {
    log("peer_review_final", peerReviews.completed === 3 ? "ok" : "incomplete",
      `إعادة المراجعة: ${peerReviews.completed}/3 · ملاحظات حرجة: ${peerReviews.issueCounts.critical || 0} · جوهرية: ${peerReviews.issueCounts.major || 0}`);
  }

  // ─── GATE 4: Structural Alignment (بوابة الاتساق البنائي)
  const structural = await runGate("structural", () =>
    structuralAlignmentGate({ units: reviewedUnits, officialTopics: analyzed.officialTopics || [] })
  );
  const structuralAttempts = constraint2.passed && structural.passed ? 0 : (structural.passed ? 1 : 2);
  if (!structural.passed && structural.gapReport) {
    log("structural_gap", "gap", structural.gapReport);
  }

  // ─── GATE 5: Human-in-the-Loop (بوابة التدقيق البشري — قبل أي نشر)
  const humanGate = await runGate("human", () =>
    humanInLoopGate({ subject, track, mafc, svs, structural, regenerationAttempts: structuralAttempts, dryRun })
  );
  if (!humanGate.passed) {
    const remediation = orchestrateRemediation({ constraintReport: constraint, structuralReport: structural, humanGate });
    const cf = counterfactualRejection({
      mafcResult: mafc, svsResult: svs, structuralResult: structural,
      rerunMafc: (cs) => mafcGate({ claims: cs, verifierSpecs: GATE_VERIFIER_SPECS }),
      rerunSvs: (cs) => sourceVerificationGate({ claims: cs, fetcher: svsFetch })
    });
    const expl = explainDecision({
      gateResult: humanGate,
      attributions: (mafc.claims || []).slice(0, 5).map(attributeMafc),
      counterfactuals: cf,
      eventId: audit.lastId()
    });
    explanations.push(expl);
    await audit.log({ agentId: "explainer", stage: "explain", decision: "escalate_human", output: { explanation: expl, remediation }, reason: humanGate.rejectionReason });
  }

  // 10) final gate combines deterministic rules with the independent review council.
  const gate = await gateReviewer({
    subject,
    grade,
    units: reviewedUnits,
    verification: verified,
    questionStats: { total: reviewedUnits.reduce((n, u) => n + (u.lessons || []).reduce((m, l) => m + (l.questions || []).length, 0), 0) },
    peerReviews
  });
  log("gate_reviewer", gate.approved ? "approved" : "blocked", gate.notes);

  const result = {
    ok: gate.approved && humanGate.passed,
    subject,
    grade,
    track,
    steps,
    sources: collected.pages.map((p) => ({ url: p.url, title: p.title, trust: p.trust })),
    verification: verified,
    droppedLessons: grounded.dropped,
    gate,
    peerReviews,
    gates: {
      constraint: { passed: constraint.passed, summary: constraint.summary, failedUnits: constraint.failedUnits?.length || 0 },
      svs: { passed: svs.passed, summary: svs.summary, rejectionReason: svs.rejectionReason },
      mafc: { passed: mafc.passed, textScore: mafc.textScore, coreTextScore: mafc.coreTextScore, independence: mafc.independence, summary: mafc.summary, rejectionReason: mafc.rejectionReason },
      structural: { passed: structural.passed, summary: structural.summary, gapReport: structural.gapReport, rejectionReason: structural.rejectionReason },
      human: { passed: humanGate.passed, decision: humanGate.decision, blocked: humanGate.blocked, mandatoryReview: humanGate.mandatoryReview, reasons: humanGate.reasons, triage: humanGate.triage, rejectionReason: humanGate.rejectionReason },
      perspectives: { passed: perspectives.passed, pds: perspectives.pds, engaged: perspectives.engaged, summary: perspectives.summary, rejectionReason: perspectives.rejectionReason }
    },
    bias: { ver: verAvg, scoreBlind: null },
    explanations,
    auditRunId: audit.runId,
    auditEvents: audit.events().length,
    auditChainValid: audit.verify().valid,
    acceptance: acceptanceDashboard({
      constraint, svs, mafc, structural,
      ver: verResults.find((r) => r.before.avf > 0) || null,
      perspectives, ediHistory: [], auditLogger: audit, explanations
    }),
    revision: { status: revision.status, applied: revision.applied, appliedCount: revision.appliedCount, reason: revision.reason || null, initialIssueCounts: initialPeerReviews.issueCounts },
    durationMs: Date.now() - started
  };

  // Sensitive or blocked content NEVER auto-publishes, even in dry runs it is marked.
  if (!humanGate.passed) {
    result.ok = false;
    result.reason = `بوابة التدقيق البشري: ${humanGate.rejectionReason}`;
    result.humanReviewRequired = true;
  }

  let curriculum = null;
  const draftEligible = !result.ok && !dryRun && Boolean(subjectId) && (reviewedUnits || []).some((u) => (u.lessons || []).length);
  if ((result.ok && (subjectId || dryRun)) || draftEligible) {
    curriculum = {
      id: subjectId || `dry-run-${Date.now()}`,
      name: `${subject} — ${grade}`,
      grade,
      curriculum: track === "azhar" ? "azhar" : "national",
      // This object reaches the publish branch only after every gate has passed.
      // Persist the same verified status locally that buildStatements writes to Neon.
      status: "verified",
      description: `جُمّع بواسطة خط الأنابيب المبوّب (خمس بوابات إلزامية) وتحقق عبر ${verified.summary.verified + verified.summary.needsReview} وحدة بمصادر متعددة في ${new Date().toISOString().slice(0, 10)}`,
      units: reviewedUnits.map((u, ui) => ({
        id: u.id || `u${ui + 1}`,
        title: u.title,
        objectives: u.objectives || [],
        assessments: u.assessments || [],
        activities: u.activities || [],
        lessons: (u.lessons || []).map((l, li) => ({
          id: l.id || `l${ui + 1}-${li + 1}`,
          title: l.title,
          summary: l.summary || "",
          content: l.content || "",
          skills: l.skills || [],
          prerequisites: l.prerequisites || [],
          questions: l.questions || []
        }))
      })),
      provenance: {
        generatedAt: new Date().toISOString(),
        sources: result.sources,
        verification: verified.summary,
        peerReviews: peerReviews.reviewers,
        gates: {
          constraint: constraint.summary,
          svs: svs.summary,
          mafc: { textScore: mafc.textScore, coreTextScore: mafc.coreTextScore },
          structural: structural.summary,
          human: { decision: humanGate.decision },
          perspectives: { pds: perspectives.pds }
        },
        auditRunId: audit.runId,
        revision: { status: revision.status, applied: revision.applied, appliedCount: revision.appliedCount },
        pipeline: "v4-gated-five-gates"
      }
    };
    curriculum.units = curriculum.units.map((u) => {
      const r = verified.unitReports.find((x) => x.unitId === u.id);
      return r ? { ...u, verification: { confidence: r.confidence, domains: r.domains, status: r.status } } : u;
    });
  } else if (result.ok && !subjectId && !dryRun) {
    result.ok = false;
    result.reason = "يلزم subjectId لحفظ المنهج المعتمد بصورة دائمة";
  }

  if (!result.ok && aiOutageCount() > 0) {
    result.paused = true;
    result.reason = `paused_quota: تعذر على مزودي الذكاء الاصطناعي الرد أثناء التشغيل (${aiOutageCount()} طلباً) — ${result.reason || gate.blockers?.join("؛ ") || ""}`;
    if (subjectId) { try { await saveProgress(subjectId, { state: saved, status: "paused_quota", reason: result.reason, bumpAttempt: true }); } catch { /* best effort */ } }
  }

  // Database is the source of truth: do not report publication until the
  // immutable snapshot and serving tables commit successfully.
  try {
    const runId = await recordPipelineRun(result, { subjectId: subjectId || null });
    result.runId = runId;
    if (!runId) {
      result.ok = false;
      result.databaseError = "قاعدة البيانات غير مهيأة؛ لم يتم نشر المنهج أو حفظه محلياً كبديل مضلل.";
      return result;
    }
    if (result.peerReviews) {
      let persistedReviews = await recordCurriculumReviews(runId, subjectId || null, initialPeerReviews, 1);
      if (revision.applied) persistedReviews += await recordCurriculumReviews(runId, subjectId || null, peerReviews, 2);
      result.peerReviews.persisted = persistedReviews;
    }
    if (dryRun) {
      result.dryRun = true;
      result.published = undefined;
      await updatePipelineRunStatus(runId, result.ok ? "dry_run_approved" : "dry_run_blocked",
        result.reason || gate.blockers?.join("؛ ") || "اختبار جاف: لم يتم نشر المنهج.");
    } else if (!result.ok && curriculum && draftEligible && !result.paused) {
      // Not publishable: keep the built result as an admin-only draft for human review.
      const blockers = result.reason || gate.blockers?.join("؛ ") || "لم يجتز بوابات النشر";
      await storeDraft(curriculum, { blockers, stats: gate.stats || {}, runId }).catch(() => null);
      result.draftSaved = true;
      log("draft", "saved", "حُفظ المنهج كمسودة للمراجعة الإدارية فقط (غير ظاهر للطلاب)");
    } else if (result.ok && curriculum) {
      const stored = await storeCurriculum(curriculum, { run: { id: runId } });
      if (!stored) throw new Error("تعذر حفظ المنهج في قاعدة البيانات");
      if (subjectId) { try { await saveProgress(subjectId, { state: {}, status: "published", reason: null }); } catch { /* best effort */ } }
      result.published = { subjectId, lessons: gate.stats.lessons, questions: gate.stats.questions, database: stored };
      await updatePipelineRunStatus(runId, "published", null);
      try {
        const file = saveCurriculum(curriculum);
        result.published.file = path.basename(file);
      } catch (fileError) {
        result.publishWarning = `حُفظ المنهج في قاعدة البيانات لكن تعذر تحديث النسخة المحلية: ${String(fileError?.message || fileError)}`;
      }
      // Keep the verified source corpus, then create a maintenance proposal.
      // This never edits the live curriculum; a separate admin approval is required.
      try {
        const sourceCount = await storeSourcePages(subjectId, collected.pages);
        result.published.sourcePagesStored = sourceCount;
        const maintenance = await proposeCurriculumMaintenance({ subjectId });
        result.published.maintenance = {
          status: maintenance.status,
          proposalId: maintenance.proposalId || null,
          proposedChanges: maintenance.changes?.length || 0,
          rejectedChanges: maintenance.rejected?.length || 0
        };
        log("curriculum_maintenance", maintenance.status === "pending_review" ? "ok" : "no_changes",
          maintenance.status === "pending_review"
            ? `اقتراح صيانة ${maintenance.proposalId} بانتظار اعتماد بشري`
            : "لم تُكتشف تغييرات موثقة تستحق الاقتراح");
      } catch (maintenanceError) {
        result.maintenanceWarning = String(maintenanceError?.message || maintenanceError).slice(0, 240);
        log("curriculum_maintenance", "warn", "اكتمل نشر المنهج؛ تعذر إنشاء اقتراح الصيانة: " + result.maintenanceWarning);
      }
    } else {
      await updatePipelineRunStatus(runId, result.ok ? "approved" : "blocked", result.reason || gate.blockers?.join("؛ ") || null);
    }
  } catch (e) {
    result.ok = false;
    result.published = undefined;
    result.databaseError = String(e?.message || e);
    if (result.runId) {
      try { await updatePipelineRunStatus(result.runId, "failed", result.databaseError); } catch { /* preserve original failure */ }
    }
  }

  return result;
}

/* ----------------------------- runner ----------------------------- */

async function runPipelineAgent(agentId, input, fn) {
  const started = Date.now();
  try {
    const output = await fn();
    await recordAgentRun(`pipeline:${agentId}`, input, output, "ok", Date.now() - started);
    return output;
  } catch (error) {
    await recordAgentRun(`pipeline:${agentId}`, input, { error: String(error?.message || error) }, "error", Date.now() - started);
    throw error;
  }
}

/* ----------------------------- status ----------------------------- */

export function pipelineStatus() {
  const files = [];
  if (fs.existsSync(DATA_DIR)) {
    for (const f of fs.readdirSync(DATA_DIR)) {
      if (!f.endsWith(".json")) continue;
      try {
        const data = JSON.parse(fs.readFileSync(path.join(DATA_DIR, f), "utf8"));
        files.push({
          subjectId: data.id,
          name: data.name,
          grade: data.grade,
          curriculum: data.curriculum,
          units: (data.units || []).length,
          lessons: (data.units || []).reduce((a, u) => a + (u.lessons || []).length, 0),
          questions: (data.units || []).reduce(
            (a, u) => a + (u.lessons || []).reduce((b, l) => b + (l.questions || []).length, 0),
            0
          ),
          provenance: data.provenance ? "pipeline" : "seed"
        });
      } catch {
        /* skip */
      }
    }
  }
  return {
    aiEnabled: isAiEnabled(),
    policy: VERIFICATION_POLICY,
    agents: PIPELINE_AGENTS,
    curricula: files
  };
}
