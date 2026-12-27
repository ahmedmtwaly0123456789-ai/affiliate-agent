/**
 * Curriculum Pipeline (خط تجميع المناهج) — THE critical stage of the platform.
 *
 * Eight AI agents collect a curriculum from the internet, split it into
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
 * Without an AI key the pipeline degrades to "seed mode": it can only
 * structure pre-computed seed curricula (see scripts/generate_curriculum*.py),
 * never inventing facts from unverified text.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { aiJson, aiJsonWithDiagnostics, aiComplete, isAiEnabled } from "./ai.js";
import { webSearch, fetchPageText, domainTrust, countIndependentDomains, isBlockedDomain } from "./websearch.js";
import { saveCurriculum } from "./curriculum.js";
import { recordAgentRun } from "./repository.js";
import { storeCurriculum, recordPipelineRun, recordCurriculumReviews, updatePipelineRunStatus } from "./curriculum-store.js";

const DATA_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "data", "curricula");

export const PIPELINE_AGENTS = [
  { id: "source_hunter", name: "الصيّاد", role: "بناء استعلامات البحث وإيجاد المصادر المرشحة للمنهج" },
  { id: "collector", name: "الجامع", role: "جلب صفحات المصادر واستخراج نص المنهج الخام" },
  { id: "analyst", name: "المحلل", role: "تقسيم النص الخام إلى أبواب ووحدات ودروس ومهارات" },
  { id: "sanitizer", name: "المنقّي", role: "إزالة الإعلانات والمحتوى الدخيل والمكرر وتنقية الصياغة" },
  { id: "verifier", name: "المدقق", role: "التحقق من كل وحدة عبر مصدرين مستقلين على الأقل ومواءمة المصادر الرسمية" },
  { id: "enricher", name: "المثرّي", role: "إثراء كل درس بملخص ومتطلبات سابقة ومحتوى تعليمي" },
  { id: "question_builder", name: "باني الأسئلة", role: "توليد بنك أسئلة متدرج لكل درس" },
  { id: "gate_reviewer", name: "المراجع", role: "بوابة النشر النهائية: اعتماد أو إعادة عمل" }
];

export const MIN_QUESTIONS_PER_LESSON = 3;

export const VERIFICATION_POLICY = {
  minSourcesPerUnit: 2,
  minIndependentDomains: 2,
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

/** Fraction (0..1) of the title's significant words found in the source text. */
export function groundedRatio(title, pageText) {
  const tokens = [...new Set(sigTokens(title))];
  if (!tokens.length) return 0;
  const hay = normalizeAr(pageText);
  const hit = tokens.filter((t) => hay.includes(t)).length;
  return hit / tokens.length;
}

/** 1-based indexes of pages whose text really supports this lesson title. */
export function lessonSupport(lesson, pages, threshold = 0.75) {
  const out = [];
  (pages || []).forEach((p, i) => {
    if (groundedRatio(lesson.title, p.text || "") >= threshold) out.push(i + 1);
  });
  return out;
}

/** Drop lessons not found in any fetched source; keep a record of what was dropped. */
export function groundLessons(units, pages) {
  const dropped = [];
  const kept = (units || [])
    .map((u) => {
      const lessons = [];
      for (const l of u.lessons || []) {
        const support = lessonSupport(l, pages);
        if (support.length) lessons.push({ ...l, sources: support, grounded: true });
        else dropped.push({ unit: u.title, lesson: l.title });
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

export async function sourceHunter({ subject, grade, track }) {
  return runPipelineAgent("source_hunter", { subject, grade, track }, async () => {
    const queries = [
      `منهج ${subject} ${grade} ${track === "azhar" ? "أزهري" : "مصر"} وحدات دروس الفصل الدراسي الأول`,
      `فهرس كتاب ${subject} ${grade} ${track === "azhar" ? "الأزهري" : ""} 2026`,
      `توزيع منهج ${subject} ${grade} ${track === "azhar" ? "الأزهر" : ""} وحدة أولى وحدة ثانية`,
      `${subject} ${grade} site:ekb.moe.gov.eg`,
      track === "azhar" ? `${subject} ${grade} site:azhar.eg` : `${subject} ${grade} المنهج المصري وحدات`
    ];

    const found = [];
    const seenUrls = new Set();
    for (const q of queries) {
      const results = await webSearch(q, { limit: 6 });
      for (const r of results) {
        if (!r.url || seenUrls.has(r.url)) continue;
        if (isBlockedDomain(r.url)) continue; // skip video/social platforms
        seenUrls.add(r.url);
        found.push({ ...r, query: q, trust: domainTrust(r.url) });
      }
      if (found.length >= 20) break;
    }
    found.sort((a, b) => b.trust - a.trust);
    return {
      queries,
      candidates: found.slice(0, 15),
      officialHits: found.filter((f) => f.trust >= 0.9).length
    };
  });
}

/* =====================================================================
 * Agent 2: Collector — الجامع
 * =====================================================================*/

export async function collector({ candidates, maxPages = 6 }) {
  return runPipelineAgent("collector", { count: candidates?.length }, async () => {
    const pages = [];
    const sorted = [...(candidates || [])].sort((a, b) => b.trust - a.trust);
    for (const cand of sorted) {
      if (pages.length >= maxPages) break;
      const page = await fetchPageText(cand.url);
      if (page && page.text.length >= 500) {
        pages.push({ ...page, title: cand.title, trust: cand.trust });
      }
    }
    const totalChars = pages.reduce((acc, p) => acc + p.text.length, 0);
    return {
      pages,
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

export async function analyst({ subject, grade, pages }) {
  return runPipelineAgent("analyst", { subject, grade, pages: pages?.length }, async () => {
    if (!isAiEnabled()) {
      return {
        requiresAi: true,
        units: null,
        note: "تقسيم النص الخام يحتاج مفتاح ذكاء اصطناعي — استخدم الوضع المحسوب (seed) لهذه المادة."
      };
    }
    const corpus = (pages || [])
      .map((p, i) => `【المصدر ${i + 1} | ${safeHost(p.url)}】\n${p.text.slice(0, 9000)}`)
      .join("\n\n");

    const { value: result, attempts } = await aiJsonWithDiagnostics(
      "أنت «محلل المناهج»: خبير في مقررات الوزارة والأزهر، تستخرج بنية المنهج من نصوص الويب بدقة دون اختراع أي درس غير مذكور.",
      [
        `المادة: ${subject} | الصف: ${grade}`,
        "من النصوص التالية، استخرج بنية المنهج: أبواب/وحدات ثم دروس ثم مهارات لكل درس.",
        "قواعد صارمة:",
        "- لا تُدخل أي درس أو وحدة غير مذكورة صراحة في النصوص.",
        "- اذكر لكل وحدة المصادر التي وردت فيها (أرقام المصادر).",
        "- إن كانت النصوص لا تكفي لتغطية المنهج كاملاً أشر إلى ذلك في coverage.",
        "",
        corpus.slice(0, 45000),
        "",
        'صيغة JSON: {"coverage": "كامل|جزئي|ضعيف", "coverageNote": "...", "units": [{"id": "u1", "title": "...", "sources": [1,2], "lessons": [{"id": "l1", "title": "...", "summary": "...", "skills": ["..."], "prerequisites": ["..."], "content": "...", "sources": [1]}]}]}'
      ].join("\\n"),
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
      units: result.units
    };
  });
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
    for (const unit of units || []) {
      const lessons = [];
      for (const lesson of unit.lessons || []) {
        let questions = [];
        if (isAiEnabled()) {
          const ai = await aiJson(
            "أنت «باني أسئلة»: تولّد لكل درس 9 أسئلة متدرجة (3 سهلة + 3 متوسطة + 3 تحدٍّ) متنوعة بين اختيار من متعدد وصح/خطأ وإجابة قصيرة، مع إجابة نموذجية وتفسير لكل سؤال.",
            `المادة: ${subject} | الصف: ${grade} | الدرس: ${lesson.title}
             المهارات: ${(lesson.skills || []).join("، ")}
             المحتوى: ${(lesson.content || "").slice(0, 3000)}
             أعد JSON: {"questions": [{"kind": "mcq|truefalse|short", "difficulty": 1|2|3, "prompt": "...", "options": ["..."], "answer": "...", "explanation": "...", "skill": "..."}]}`,
            { maxTokens: 6144, temperature: 0.5 }
          );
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
        lessons.push({ ...lesson, questions, questionsRejected: rejected.length });
      }
      outUnits.push({ ...unit, lessons });
    }
    const totalQuestions = outUnits.reduce(
      (a, u) => a + u.lessons.reduce((b, l) => b + l.questions.length, 0),
      0
    );
    return { units: outUnits, totalQuestions };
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

function normalizeReview(raw, reviewerId) {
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
  return {
    reviewerId,
    status: raw ? "completed" : "unavailable",
    approved: Boolean(raw?.approved) && !issues.some((x) => x.severity === "critical" || x.severity === "major"),
    summary: String(raw?.summary || "").slice(0, 2000),
    issues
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
    const raw = await runPipelineAgent(spec.id, { subject, grade, units: units?.length }, async () =>
      aiJson(spec.system, common, { maxTokens: 4096, temperature: 0.15 })
    );
    return normalizeReview(raw, spec.id);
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
 * Full pipeline orchestration
 * =====================================================================*/

export async function runCurriculumPipeline({ subject, grade, track, subjectId, maxPages = 6, dryRun = false }) {
  const started = Date.now();
  const steps = [];

  const log = (agent, status, detail) => {
    steps.push({ agent, status, detail, at: new Date().toISOString() });
  };

  const failRun = async (reason) => {
    const failed = { ok: false, subject, grade, track, reason, steps, durationMs: Date.now() - started };
    try {
      failed.runId = await recordPipelineRun(failed, { subjectId: subjectId || null });
      if (!failed.runId) failed.databaseError = "قاعدة البيانات غير مهيأة؛ تعذر حفظ سجل التشغيل.";
    } catch (error) {
      failed.databaseError = String(error?.message || error);
    }
    return failed;
  };

  // 1) hunt sources
  const hunted = await sourceHunter({ subject, grade, track });
  log("source_hunter", hunted.candidates.length ? "ok" : "empty", `${hunted.candidates.length} مصدراً مرشحاً`);
  if (!hunted.candidates.length) {
    return await failRun("لم يُعثر على مصادر");
  }

  // 2) collect pages
  const collected = await collector({ candidates: hunted.candidates, maxPages });
  log("collector", collected.pages.length ? "ok" : "empty", `${collected.pages.length} صفحات (${collected.totalChars} حرفاً)`);

  // 3) analyze structure
  const analyzed = await analyst({ subject, grade, pages: collected.pages });
  if (!analyzed.units) {
    log("analyst", "failed", analyzed.note || "تعذر التحليل");
    return await failRun(analyzed.note || "تعذر تحليل المصادر");
  }
  log("analyst", "ok", `${analyzed.units.length} وحدات · تغطية: ${analyzed.coverage}`);

  // 4) sanitize
  const sanitized = await sanitizer({ units: analyzed.units, pages: collected.pages });
  log("sanitizer", "ok", `حُذف ${sanitized.removedCount} عنصراً دخيلاً/مكرراً`);

  // 4b) grounding: every lesson must really appear in a fetched source text
  const grounded = groundLessons(sanitized.units, collected.pages);
  log("grounding", grounded.units.length ? "ok" : "empty", `حُذف ${grounded.dropped.length} درساً غير مذكور في أي مصدر`);
  if (!grounded.units.length) {
    return await failRun("لا درس واحد وُجد فعلياً في نصوص المصادر");
  }

  // 5) verify (dual-source policy)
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

  // 6) enrich
  const enriched = await enricher({ subject, grade, units: keepUnits });
  log("enricher", "ok", `${enriched.units.length} وحدات بعد الإثراء`);

  // 7) build questions
  const withQuestions = await questionBuilder({ subject, grade, units: enriched.units });
  log("question_builder", "ok", `${withQuestions.totalQuestions} سؤالاً`);

  // 8) three independent reviewers examine the complete candidate before publication.
  let reviewedUnits = withQuestions.units;
  const initialPeerReviews = await peerReviewCurriculum({
    subject, grade, track, units: reviewedUnits, pages: collected.pages, verification: verified
  });
  log("peer_review", initialPeerReviews.completed === 3 ? "ok" : "incomplete",
    `مراجعون مكتملون: ${initialPeerReviews.completed}/3 · ملاحظات حرجة: ${initialPeerReviews.issueCounts.critical || 0} · جوهرية: ${initialPeerReviews.issueCounts.major || 0}`);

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
    ok: gate.approved,
    subject,
    grade,
    track,
    steps,
    sources: collected.pages.map((p) => ({ url: p.url, title: p.title, trust: p.trust })),
    verification: verified,
    droppedLessons: grounded.dropped,
    gate,
    peerReviews,
    revision: { status: revision.status, applied: revision.applied, appliedCount: revision.appliedCount, reason: revision.reason || null, initialIssueCounts: initialPeerReviews.issueCounts },
    durationMs: Date.now() - started
  };

  let curriculum = null;
  if (gate.approved && (subjectId || dryRun)) {
    curriculum = {
      id: subjectId || `dry-run-${Date.now()}`,
      name: `${subject} — ${grade}`,
      grade,
      curriculum: track === "azhar" ? "azhar" : "national",
      description: `جُمّع بواسطة خط تجميع المناهج وتحقق عبر ${verified.summary.verified + verified.summary.needsReview} وحدة بمصادر متعددة في ${new Date().toISOString().slice(0, 10)}`,
      units: reviewedUnits.map((u, ui) => ({
        id: u.id || `u${ui + 1}`,
        title: u.title,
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
        revision: { status: revision.status, applied: revision.applied, appliedCount: revision.appliedCount },
        pipeline: "v3-multi-review-revision"
      }
    };
    curriculum.units = curriculum.units.map((u) => {
      const r = verified.unitReports.find((x) => x.unitId === u.id);
      return r ? { ...u, verification: { confidence: r.confidence, domains: r.domains, status: r.status } } : u;
    });
  } else if (gate.approved && !subjectId && !dryRun) {
    result.ok = false;
    result.reason = "يلزم subjectId لحفظ المنهج المعتمد بصورة دائمة";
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
    } else if (result.ok && curriculum) {
      const stored = await storeCurriculum(curriculum, { run: { id: runId } });
      if (!stored) throw new Error("تعذر حفظ المنهج في قاعدة البيانات");
      result.published = { subjectId, lessons: gate.stats.lessons, questions: gate.stats.questions, database: stored };
      await updatePipelineRunStatus(runId, "published", null);
      try {
        const file = saveCurriculum(curriculum);
        result.published.file = path.basename(file);
      } catch (fileError) {
        result.publishWarning = `حُفظ المنهج في قاعدة البيانات لكن تعذر تحديث النسخة المحلية: ${String(fileError?.message || fileError)}`;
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
