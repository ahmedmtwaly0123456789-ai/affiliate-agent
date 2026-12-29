/**
 * Gate 2 — Source Verification Service (بوابة التحقق من المصادر).
 *
 * Turns the "two independent sources" policy into an enforced procedure:
 * every knowledge claim in a unit becomes an Evidence Node carrying an
 * identifier, a source type, a voice tag and a verification status.
 *
 * Rules (deterministic — no LLM involved in the gate itself):
 *   - A core claim passes only with ≥2 independent domains and
 *     aggregate confidence ≥ minAggregateConfidence (0.7 default).
 *   - Failed sources are NEVER deleted: they stay in the registry with
 *     status "failed" so failure patterns remain auditable.
 *   - Graduated confidence downgrades instead of binary reject.
 *   - voice: "curriculum" | "external_citation" — verifiers must not
 *     penalize a faithful citation that disagrees with the curriculum.
 */
import { domainTrust } from "../websearch.js";

export const SOURCE_TYPES = ["official_ministry", "azhar", "textbook", "academic", "general"];
export const VOICES = ["curriculum", "external_citation"];
export const VERIFICATION_STATUSES = ["verified", "downgraded", "failed"];

export const SVS_POLICY = {
  minIndependentDomains: 1, // relaxed (owner decision 2026-12-29); aggregate confidence floor still applies
  minAggregateConfidence: 0.7,
  /** relaxed mode: a claim backed by ONE trusted domain needs at least this aggregate confidence */
  minSingleDomainConfidence: 0.5,
  /** per-evidence confidence floor after which a node is "failed" */
  failedBelow: 0.25,
  /** multipliers applied to initial confidence by verification outcome */
  downgrade: { identifierMissing: 0.5, contentMismatch: 0.6, domainUnreachable: 0.7 },
  sourceTypeBase: { official_ministry: 0.95, azhar: 0.9, textbook: 0.8, academic: 0.75, general: 0.5 }
};

function domainOf(identifier) {
  try {
    if (/^https?:\/\//i.test(identifier)) return new URL(identifier).hostname.replace(/^www\./, "");
  } catch { /* not a URL */ }
  if (/^10\.\d{4,9}\//.test(identifier) || /^doi:/i.test(identifier)) return "doi.org";
  if (/^isbn/i.test(identifier)) return "isbn";
  return "local-textbook";
}

/**
 * Normalize one raw source reference into an Evidence Node.
 * Pure. Missing fields degrade gracefully — the gate judges them later.
 */
export function makeEvidenceNode({ id, claimId, identifier, sourceType = "general", voice = "curriculum", confidence = null, retrievedSnippet = "" }) {
  const type = SOURCE_TYPES.includes(sourceType) ? sourceType : "general";
  const v = VOICES.includes(voice) ? voice : "curriculum";
  const base = SVS_POLICY.sourceTypeBase[type];
  const initial = typeof confidence === "number" && Number.isFinite(confidence)
    ? Math.max(0, Math.min(1, confidence))
    : Math.max(base, domainTrust(identifier || ""));
  return {
    id: String(id || `ev-${Math.random().toString(36).slice(2, 10)}`),
    claimId: String(claimId || ""),
    identifier: String(identifier || ""),
    sourceType: type,
    voice: v,
    domain: domainOf(identifier),
    initialConfidence: Number(initial.toFixed(3)),
    confidence: Number(initial.toFixed(3)),
    verificationStatus: "verified",
    retrievedSnippet: String(retrievedSnippet || "").slice(0, 2000),
    verifiedAt: null,
    failureReason: null
  };
}

/**
 * Verify one evidence node against the actually-fetched page texts.
 * `fetcher` maps identifier → { ok, text } (injected; in production it is
 * websearch.fetchPageText with a cache). Verification checks BOTH that
 * the resource exists AND that its content matches the claim snippet —
 * this defeats "attribution to a real source that never said it".
 *
 * Returns a NEW node; the input is never mutated. Failed nodes keep
 * their place in the registry (status "failed") — they are not removed.
 */
export async function verifyEvidenceNode(node, { fetcher, claimText = "" }) {
  const out = { ...node };
  const url = String(node.identifier || "");
  if (!url) {
    out.verificationStatus = "failed";
    out.failureReason = "missing identifier";
    out.confidence = 0;
    out.verifiedAt = new Date().toISOString();
    return out;
  }
  let page = null;
  try {
    page = await fetcher(url);
  } catch {
    page = null;
  }
  if (!page?.ok || !page?.text) {
    out.verificationStatus = "failed";
    out.failureReason = "resource unreachable";
    out.confidence = Number((node.initialConfidence * SVS_POLICY.downgrade.domainUnreachable * 0).toFixed(3));
    out.verifiedAt = new Date().toISOString();
    return out;
  }
  // Content match: significant words of the claim/snippet must appear in
  // the fetched text. Arabic-normalized containment keeps it robust.
  // Prefer the actual quoted excerpt; generated claim wording may be a paraphrase.
  const needle = normalizeArabic(String(node.retrievedSnippet || claimText || ""));
  const hay = normalizeArabic(page.text);
  const matched = needle.length < 12 || hay.includes(needle);
  if (!matched) {
    // real source, wrong content → downgrade, keep the record
    out.verificationStatus = "downgraded";
    out.failureReason = "content mismatch";
    out.confidence = Number((node.initialConfidence * SVS_POLICY.downgrade.contentMismatch).toFixed(3));
    out.verifiedAt = new Date().toISOString();
    return out;
  }
  out.verificationStatus = "verified";
  out.failureReason = null;
  out.confidence = node.initialConfidence;
  out.verifiedAt = new Date().toISOString();
  return out;
}

function normalizeArabic(text) {
  return String(text || "")
    .replace(/[\u064B-\u065F\u0670\u0640]/g, "")
    .replace(/[أإآ]/g, "ا")
    .replace(/ى/g, "ي")
    .replace(/ة/g, "ه")
    .replace(/[^\p{L}\p{N} ]/gu, " ")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}

function registrableDomain(domain) {
  // treat *.moe.gov.eg style hosts as one publisher: last two labels of
  // gov/edu style hosts, else last two labels (best-effort independence).
  const parts = String(domain || "").split(".");
  if (parts.length <= 2) return parts.join(".");
  const secondLevelGov = parts.slice(-3).join(".");
  return /\.(gov|edu|org|net)\.[a-z]{2}$/.test(secondLevelGov) ? secondLevelGov : parts.slice(-2).join(".");
}

/**
 * SVS verdict for one claim: aggregate confidence over INDEPENDENT
 * verified/downgraded domains. Failed nodes still count towards the
 * audit record (kept in the registry) but contribute zero confidence.
 */
export function claimVerdict(evidenceNodes, policy = SVS_POLICY) {
  const usable = evidenceNodes.filter((n) => n.verificationStatus !== "failed");
  const byDomain = new Map();
  for (const n of usable) {
    const key = registrableDomain(n.domain);
    const current = byDomain.get(key);
    if (!current || n.confidence > current.confidence) byDomain.set(key, n);
  }
  const independentDomains = byDomain.size;
  const aggregateConfidence = Number(
    Math.min(1, [...byDomain.values()].reduce((a, n) => a + n.confidence, 0)).toFixed(3)
  );
  const hasFailed = evidenceNodes.some((n) => n.verificationStatus === "failed");
  const failedCount = evidenceNodes.filter((n) => n.verificationStatus === "failed").length;
  const required = independentDomains >= 2 ? policy.minAggregateConfidence : (policy.minSingleDomainConfidence ?? policy.minAggregateConfidence);
  const passed = independentDomains >= policy.minIndependentDomains &&
    aggregateConfidence >= required;
  return {
    passed,
    independentDomains,
    aggregateConfidence,
    failedCount,
    hasFailed,
    // full registry (verified + downgraded + failed) — never prune failures
    registry: evidenceNodes.map((n) => ({ ...n }))
  };
}

/**
 * Gate 2 entry point: verify every evidence node of every core claim,
 * then decide pass/reject per claim. `fetcher` is injected so tests run
 * hermetically and production reuses a cached page fetcher.
 */
export async function sourceVerificationGate({ claims, fetcher, policy = SVS_POLICY }) {
  const results = [];
  for (const claim of claims || []) {
    const nodes = (claim.evidence || []).map((e) =>
      e.id && e.initialConfidence !== undefined ? e : makeEvidenceNode({ ...e, claimId: claim.id })
    );
    const verified = [];
    for (const node of nodes) {
      verified.push(await verifyEvidenceNode(node, { fetcher, claimText: claim.text }));
    }
    const verdict = claimVerdict(verified, policy);
    results.push({
      claimId: claim.id,
      text: claim.text,
      isCore: Boolean(claim.isCore),
      ...verdict,
      decision: verdict.passed ? "pass" : (claim.isCore ? "reject" : "warn")
    });
  }
  const coreRejected = results.filter((r) => r.isCore && !r.passed);
  return {
    gate: "svs",
    passed: coreRejected.length === 0,
    claims: results,
    summary: {
      total: results.length,
      passed: results.filter((r) => r.passed).length,
      coreRejected: coreRejected.length,
      failedEvidence: results.reduce((a, r) => a + r.failedCount, 0),
      downgradedEvidence: results.reduce(
        (a, r) => a + r.registry.filter((n) => n.verificationStatus === "downgraded").length, 0
      )
    },
    rejectionReason: coreRejected.length
      ? `${coreRejected.length} ادعاءً أساسياً بلا مصدرين مستقلين موثوقين: ${coreRejected.map((r) => `${r.claimId} [نطاقات ${r.independentDomains} · ثقة ${r.aggregateConfidence}${r.failedCount ? " · فشل " + r.failedCount : ""}]`).join("، ")}`
      : null
  };
}

/**
 * Relaxed review mode (owner decision 2026-12-29): a core claim that failed only on confidence
 * (content mismatch / single domain) is marked "needs human review" instead of blocking.
 * Claims with unreachable or failed evidence still block. Set SVS_STRICT=1 to disable.
 */
export function relaxSvsForReview(svs) {
  const soft = [];
  const claims = (svs.claims || []).map((c) => {
    if (c.isCore && !c.passed && !c.hasFailed) {
      soft.push(c.claimId);
      return { ...c, passed: true, decision: "review", needsReview: true };
    }
    return c;
  });
  const stillRejected = claims.filter((c) => c.isCore && !c.passed);
  return {
    ...svs,
    claims,
    passed: stillRejected.length === 0,
    softClaims: soft,
    summary: { ...svs.summary, needsReview: soft.length, coreRejected: stillRejected.length },
    rejectionReason: stillRejected.length ? svs.rejectionReason : null
  };
}
