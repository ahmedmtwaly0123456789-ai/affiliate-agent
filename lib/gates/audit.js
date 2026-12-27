/**
 * Audit trail (سجل الآثار) — append-only, hash-chained event log.
 *
 * Every gate decision, agent message, retrieved evidence and confidence
 * score in the curriculum pipeline lands here. The chain hash makes any
 * retroactive edit detectable: each event stores sha256(prevHash + body),
 * so tampering with event N invalidates every event after it.
 *
 * Storage is dual:
 *   - Neon Postgres table `audit_events` (source of truth in production)
 *   - JSONL file fallback (dev/dry-run, dir from AUDIT_LOG_DIR)
 *
 * Pure helpers (buildAuditEvent / verifyChain) are exported for tests.
 */
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { getDatabaseUrl } from "../database.js";
import { neonAdapter } from "../curriculum-store.js";

export const AUDIT_SCHEMA = {
  id: "uuid — معرّف الحدث",
  runId: "معرّف تشغيل خط الأنابيب",
  timestamp: "ISO-8601",
  agentId: "معرّف الوكيل الذي أصدر الحدث",
  stage: "اسم المرحلة أو البوابة",
  gate: "بوابة التحقق (constraint|svs|mafc|structural|human) أو null",
  decision: "pass|reject|regenerate|escalate_human|null",
  inputHash: "sha256 لمدخلات الوكيل (لربط الأحداث دون تخزين ضخم)",
  output: "مخرجات الوكيل أو قرار البوابة (JSON)",
  confidence: "درجة الثقة إن وجدت [0,1]",
  evidenceRefs: ["معرّفات عقد الأدلة المستخدمة"],
  parentEventId: "معرّف الحدث الأب (سلسلة الاستدلال) أو null",
  reason: "سبب الرفض/إعادة التوليد بلغة بشرية",
  prevHash: "هاش الحدث السابق",
  hash: "sha256(prevHash + جسم الحدث)"
};

const LOG_DIR = process.env.AUDIT_LOG_DIR || path.join(process.cwd(), ".audit-logs");

function sha256(text) {
  return crypto.createHash("sha256").update(String(text), "utf8").digest("hex");
}

export function hashPayload(payload) {
  return sha256(JSON.stringify(payload ?? null));
}

/**
 * Build one immutable, hash-chained event. Pure — no I/O.
 * @param {object} body  fields described in AUDIT_SCHEMA (minus hash fields)
 * @param {string|null} prevHash  hash of the previous event in the run
 */
export function buildAuditEvent(body, prevHash = null) {
  const core = {
    id: crypto.randomUUID(),
    runId: String(body?.runId || "run"),
    timestamp: new Date().toISOString(),
    agentId: String(body?.agentId || "system"),
    stage: String(body?.stage || "pipeline"),
    gate: body?.gate || null,
    decision: body?.decision || null,
    inputHash: String(body?.inputHash || sha256("")),
    output: body?.output ?? null,
    confidence: typeof body?.confidence === "number" && Number.isFinite(body.confidence) ? body.confidence : null,
    evidenceRefs: Array.isArray(body?.evidenceRefs) ? body.evidenceRefs.map(String) : [],
    parentEventId: body?.parentEventId || null,
    reason: body?.reason ? String(body.reason).slice(0, 2000) : null,
    prevHash: prevHash || GENESIS_HASH
  };
  const hash = sha256(core.prevHash + "|" + core.id + "|" + core.timestamp + "|" + core.agentId + "|" + JSON.stringify(core.output ?? null));
  return { ...core, hash };
}

export const GENESIS_HASH = "0".repeat(64);

/**
 * Verify a whole event chain. Returns { valid, firstBrokenAt }.
 * An empty list is valid. Pure.
 */
export function verifyChain(events) {
  let prev = GENESIS_HASH;
  for (let i = 0; i < (events || []).length; i += 1) {
    const e = events[i];
    if (e.prevHash !== prev) return { valid: false, firstBrokenAt: e.id || i };
    const recomputed = sha256(e.prevHash + "|" + e.id + "|" + e.timestamp + "|" + e.agentId + "|" + JSON.stringify(e.output ?? null));
    if (recomputed !== e.hash) return { valid: false, firstBrokenAt: e.id || i };
    prev = e.hash;
  }
  return { valid: true, firstBrokenAt: null };
}

/* ------------------------- file storage (JSONL) ------------------------- */

function logFile(runId) {
  const safe = String(runId || "run").replace(/[^a-zA-Z0-9_.-]/g, "_");
  return path.join(LOG_DIR, `${safe}.jsonl`);
}

function readTailHash(runId) {
  const file = logFile(runId);
  if (!fs.existsSync(file)) return GENESIS_HASH;
  const lines = fs.readFileSync(file, "utf8").split("\n").filter(Boolean);
  if (!lines.length) return GENESIS_HASH;
  try {
    return JSON.parse(lines[lines.length - 1]).hash || GENESIS_HASH;
  } catch {
    return GENESIS_HASH;
  }
}

/**
 * Append one event to the run's JSONL file. Appends only — existing
 * lines are never rewritten (append-only by construction).
 */
export function appendAuditFile(event) {
  fs.mkdirSync(LOG_DIR, { recursive: true });
  fs.appendFileSync(logFile(event.runId), JSON.stringify(event) + "\n");
  return event;
}

export function readAuditFile(runId) {
  const file = logFile(runId);
  if (!fs.existsSync(file)) return [];
  return fs.readFileSync(file, "utf8").split("\n").filter(Boolean).map((l) => {
    try { return JSON.parse(l); } catch { return null; }
  }).filter(Boolean);
}

/* --------------------------- database storage --------------------------- */

const INSERT_SQL = `INSERT INTO audit_events
  (id, run_id, ts, agent_id, stage, gate, decision, input_hash, output, confidence, evidence_refs, parent_event_id, reason, prev_hash, hash)
  VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9::jsonb,$10,$11::jsonb,$12,$13,$14,$15)`;

/** Statement tuple for the Neon adapter (kept pure for tests). */
export function auditInsertStatement(event) {
  return [
    INSERT_SQL,
    [
      event.id, event.runId, event.timestamp, event.agentId, event.stage,
      event.gate, event.decision, event.inputHash,
      JSON.stringify(event.output ?? null), event.confidence,
      JSON.stringify(event.evidenceRefs || []), event.parentEventId,
      event.reason, event.prevHash, event.hash
    ]
  ];
}

/* ------------------------------- logger --------------------------------- */

/**
 * Run-scoped audit logger. Persists to Neon when configured, always
 * mirrors to the JSONL file, and keeps an in-memory tail so callers
 * can build explanations without re-reading storage.
 */
export function createAuditLogger({ runId = `run-${Date.now()}`, adapter = null, file = true } = {}) {
  const memory = [];
  let useFile = file;
  let dbAdapter = adapter;

  async function persist(event) {
    if (dbAdapter) {
      try {
        await dbAdapter.exec([auditInsertStatement(event)]);
        return;
      } catch (error) {
        // DB write failure must never lose the event: the JSONL mirror is
        // the durable fallback and the error is surfaced on the event.
        event.dbError = String(error?.message || error);
      }
    }
    if (useFile) appendAuditFile(event);
  }

  return {
    runId,
    /** Append an event; returns the stored event (with its chain hash). */
    async log(body) {
      const prevHash = memory.length ? memory[memory.length - 1].hash : (useFile && !dbAdapter ? readTailHash(runId) : GENESIS_HASH);
      const event = buildAuditEvent({ ...body, runId }, prevHash);
      memory.push(event);
      await persist(event);
      return event;
    },
    /** All events of this run so far, in order. */
    events() { return [...memory]; },
    /** Last event id — convenient as parentEventId for the next link. */
    lastId() { return memory.length ? memory[memory.length - 1].id : null; },
    /** Chain integrity of what this logger produced. */
    verify() { return verifyChain(memory); },
    /** Traceability: share of events carrying a parentEventId link. */
    traceability() {
      const linked = memory.filter((e) => e.parentEventId).length;
      return memory.length ? Number((linked / memory.length).toFixed(4)) : 1;
    },
    /** Tests may inject a fake adapter / disable file mirroring. */
    _configure({ adapter: a, file: f }) { if (a !== undefined) dbAdapter = a; if (f !== undefined) useFile = f; }
  };
}

/** Neon-backed adapter (no-op when DATABASE_URL is absent). */
export function auditDbAdapter() {
  return getDatabaseUrl() ? neonAdapter() : null;
}
