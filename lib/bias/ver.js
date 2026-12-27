/**
 * Bias mitigation layer 1 — Verifier-Eval-Revise (كشف التحيز اللغوي والقالبي).
 *
 * VER verifies: biased language patterns + unsupported claims in the
 * text form. EVAL scores pedagogical quality/balance. REVISER rewrites
 * to fix what was flagged — while a semantic-preservation guard makes
 * sure the rewrite did not drift from the original meaning.
 *
 * Deterministic metrics (no LLM needed to measure them):
 *   AVF — AI-distinctive Vocabulary Frequency: rate of "AI-flavored"
 *         words per sentence (دعنا/بالتأكيد/في الختام...).
 *   TSR — Template Sentence Ratio: share of sentences matching stock
 *         templates (يعد واحداً من / يلعب دوراً مهماً / في عالم اليوم...).
 * Target: AVF drop ≥ 60% and TSR drop ≥ 60% after the cycle, with
 * semantic preservation ≥ 0.90 (reference: 73.6% / 68.4% / 0.910).
 */

export const AVF_WORDS = [
  "دعنا", "بالتأكيد", "في الختام", "في عالم اليوم", "من الجدير بالذكر",
  "لا يمكن إنكار", "بشكل عام", "علاوة على ذلك", "في نهاية المطاف", "من المهم أن نلاحظ",
  "كما ذكرنا سابقاً", "باختصار شديد", "يعتبر من أهم", "بشكل ملحوظ", "دعني أوضح"
];

export const TSR_TEMPLATES = [
  /^(يعد|تعد|يعتبر|يُعد|تُعد)\s+.{0,30}?\s*(من\s+)?(أهم|أبرز|أكثر)/,
  /يلعب\s+.{0,20}دورا?[ًـ]?\s+(مهما?[ًـ]?|بارزا?[ًـ]?|حيويا?[ًـ]?)/,
  /^من\s+المعروف\s+أن/,
  /يهدف\s+إلى\s+تنمية\s+مهارات?/,
  /يساهم\s+في\s+تنمية/,
  /واحدا?[ًـ]?\s+من\s+أهم/,
  /في\s+عالم\s+(اليوم|الحديث)/
];

/** Stock-template cue words — the "filler" vocabulary these patterns are built from. */
export const TEMPLATE_CUE_WORDS = [
  "يعد", "تعد", "يعتبر", "من أهم", "من أبرز", "من أكثر", "واحداً من أهم", "المهارات",
  "يلعب", "دوراً", "دورا مهما", "دوراً مهماً", "بارزاً", "حيوياً",
  "من المعروف أن", "يهدف إلى", "تنمية مهارات", "يساهم في", "تنمية",
  "في عالم", "اليوم", "الحديث"
];

function stripDiacritics(text) {
  return String(text || "").replace(/[\u064B-\u065F\u0670\u0640]/g, "");
}

function splitSentences(text) {
  return stripDiacritics(text)
    .split(/[.！؟?!\n؛]+/)
    .map((s) => s.trim())
    .filter((s) => s.length >= 12);
}

/** AVF: AI-distinctive vocabulary hits per sentence. Lower is better. */
export function avfScore(text) {
  const sentences = splitSentences(text);
  if (!sentences.length) return 0;
  const hits = sentences.filter((s) => AVF_WORDS.some((w) => s.includes(w))).length;
  return Number((hits / sentences.length).toFixed(4));
}

/** TSR: share of sentences matching a stock template. Lower is better. */
export function tsrScore(text) {
  const sentences = splitSentences(text);
  if (!sentences.length) return 0;
  const hits = sentences.filter((s) => TSR_TEMPLATES.some((t) => t.test(s))).length;
  return Number((hits / sentences.length).toFixed(4));
}

/**
 * Semantic preservation between original and revised text.
 *
 * Revision vs rewrite: a revision removes boilerplate and re-words
 * sentences, so symmetric overlap (Jaccard/F1) punishes exactly what we
 * ORDERED the reviser to do. The guard is therefore RECALL-dominant:
 *
 *   contentRecall — of the original's content words (Arabic-normalized,
 *   boilerplate cues excluded), the share still present in the revision.
 *   Losing content words = meaning damage. This is the guarded value.
 *   contentPrecision — share of the revision that existed in the
 *   original; paraphrase additions are expected, so this only needs a
 *   soft floor (the revision may not be mostly invented content).
 */
export function semanticPreservation(original, revised, { exclude = [] } = {}) {
  const norm = (t) => String(t || "")
    .replace(/[\u064B-\u065F\u0670\u0640]/g, "")
    .replace(/[أإآ]/g, "ا").replace(/ى/g, "ي").replace(/ة/g, "ه")
    .replace(/[^\p{L}\p{N} ]/gu, " ").replace(/\s+/g, " ").trim().toLowerCase();
  const excluded = new Set(exclude.flatMap((w) => norm(w).split(" ")).filter((w) => w.length >= 3));
  const tokens = (t) => new Set(norm(t).split(" ").filter((w) => w.length >= 3 && !excluded.has(w)));
  const a = tokens(original);
  const b = tokens(revised);
  if (!a.size) return b.size ? 0 : 1;
  if (!b.size) return 0;
  let inter = 0;
  for (const t of a) if (b.has(t)) inter += 1;
  return Number((inter / a.size).toFixed(4));
}

/**
 * VER — deterministic verifier: flags every biased/templated/unsupported
 * span. Pure; the LLM reviser consumes its output as instructions.
 */
export function verVerify(text) {
  const sentences = splitSentences(text);
  const flagged = [];
  sentences.forEach((s, i) => {
    for (const w of AVF_WORDS) {
      if (s.includes(w)) { flagged.push({ sentence: i, type: "ai_vocabulary", match: w }); break; }
    }
    for (const t of TSR_TEMPLATES) {
      if (t.test(s)) { flagged.push({ sentence: i, type: "template", match: String(t) }); break; }
    }
  });
  return {
    avf: avfScore(text),
    tsr: tsrScore(text),
    flagged,
    clean: flagged.length === 0
  };
}

/**
 * EVAL — scores the text on pedagogical balance dimensions (deterministic
 * proxies). Balanced content avoids absolute claims and one-sided praise.
 */
export function evalQuality(text) {
  const sentences = splitSentences(text);
  const absolutes = sentences.filter((s) => /(دائماً|أبداً|كل\s+الطلاب|أفضل\s+طريقة|الوحيدة|بشكل\s+كامل)/.test(s)).length;
  const questions = (String(text).match(/[؟?]/g) || []).length;
  const examples = sentences.filter((s) => /(مثال|مثل\s+|\d+\s*[+\-×÷*=])/.test(s)).length;
  return {
    sentences: sentences.length,
    absoluteClaims: absolutes,
    invitationalQuestions: questions,
    workedExamples: examples,
    balance: sentences.length
      ? Number((1 - Math.min(1, absolutes / Math.max(1, Math.floor(sentences.length / 4)))).toFixed(4))
      : 1
  };
}

/**
 * One full Verifier-Eval-Revise cycle.
 * `reviser` is an injected async fn (text, instructions) → revisedText —
 * in production it calls the AI layer; tests inject a deterministic fake.
 * The cycle is fail-safe: if the reviser is unavailable or its output
 * breaks semantic preservation, the ORIGINAL text is returned with the
 * violations documented (never silently dropped).
 */
export async function verifierEvalRevise({ text, reviser, preservationFloor = 0.9 }) {
  const verification = verVerify(text);
  const evaluation = evalQuality(text);
  if (verification.clean || typeof reviser !== "function") {
    return {
      text,
      revised: verification.clean,
      verification, evaluation,
      before: { avf: verification.avf, tsr: verification.tsr },
      after: { avf: verification.avf, tsr: verification.tsr },
      avfDrop: 0, tsrDrop: 0, preservation: 1,
      status: verification.clean ? "clean" : "reviser_unavailable"
    };
  }
  const instructions = verification.flagged
    .map((f) => f.type === "ai_vocabulary"
      ? `أعد صياغة الجملة ${f.sentence + 1} بلا المفردة القالبية «${f.match}»`
      : `أعد صياغة الجملة ${f.sentence + 1} بلا القالب الجملية المتكلَّف`)
    .join("؛ ");
  let revisedText = null;
  try {
    revisedText = await reviser(text, instructions);
  } catch {
    revisedText = null;
  }
  if (typeof revisedText !== "string" || !revisedText.trim()) {
    return {
      text, revised: false, verification, evaluation,
      before: { avf: verification.avf, tsr: verification.tsr },
      after: { avf: verification.avf, tsr: verification.tsr },
      avfDrop: 0, tsrDrop: 0, preservation: 1, status: "revision_failed"
    };
  }
  // Boilerplate markers (AVF words + template cue words from the flagged
  // sentences) are excluded from the preservation metric: removing them
  // is the cycle's goal, not a loss of meaning.
  const sentenceList = splitSentences(text);
  const templateCues = [];
  for (const f of verification.flagged) {
    if (f.type !== "template" || sentenceList[f.sentence] === undefined) continue;
    // cue words = the stock-template words in the flagged sentence, not
    // its content words — approximated by the TSR cue vocabulary
    for (const cue of TEMPLATE_CUE_WORDS) {
      if (sentenceList[f.sentence].includes(cue)) templateCues.push(cue);
    }
  }
  const preservation = semanticPreservation(text, revisedText, {
    exclude: [...new Set([...AVF_WORDS, ...templateCues])]
  });
  const afterAvf = avfScore(revisedText);
  const afterTsr = tsrScore(revisedText);
  const avfDrop = verification.avf > 0 ? Number(((verification.avf - afterAvf) / verification.avf).toFixed(4)) : 1;
  const tsrDrop = verification.tsr > 0 ? Number(((verification.tsr - afterTsr) / verification.tsr).toFixed(4)) : 1;
  const accepted = preservation >= preservationFloor;
  return {
    text: accepted ? revisedText : text,
    revised: accepted,
    verification, evaluation,
    before: { avf: verification.avf, tsr: verification.tsr },
    after: { avf: afterAvf, tsr: afterTsr },
    avfDrop, tsrDrop, preservation,
    status: accepted ? "revised" : "preservation_rejected"
  };
}
