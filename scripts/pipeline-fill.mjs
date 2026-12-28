#!/usr/bin/env node
/**
 * Fill missing curricula from the curriculum map.
 * Reads data/curriculum-map.json, finds subjects that have no curriculum file
 * yet, and runs the collection pipeline on them one by one (most important
 * first: core subjects of earlier grades).
 *
 * Resumable: subjects with saved progress come first; stops cleanly when AI quota is exhausted.
 * Usage: node scripts/pipeline-fill.mjs [--limit 3] [--max-minutes 240] [--dry-run]
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { runCurriculumPipeline } from "../lib/pipeline.js";
import { loadProgress, saveProgress, listProgress, listPublishedIds } from "../lib/pipeline-progress.js";
import { aiAvailableNow, isAiEnabled } from "../lib/ai.js";

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const MAP_FILE = path.join(ROOT, "data", "curriculum-map.json");
const CURRICULA_DIR = path.join(ROOT, "data", "curricula");

const GRADE_ORDER = ["g1", "g2", "g3", "g4", "g5", "g6", "g7", "g8", "g9"];
const SUBJECT_PRIORITY = ["math", "arabic", "quran", "nahw", "fiqh", "science", "social", "tawhid", "english", "ict", "sarf", "tajwid"];

function parseArgs() {
  const a = process.argv.slice(2);
  const get = (k, d) => { const i = a.indexOf(`--${k}`); return i >= 0 ? Number(a[i + 1]) : d; };
  return { limit: get("limit", 3), maxMinutes: get("max-minutes", 240), dryRun: a.includes("--dry-run") };
}

function fileIds() {
  const ids = new Set();
  if (fs.existsSync(CURRICULA_DIR)) for (const f of fs.readdirSync(CURRICULA_DIR)) if (f.endsWith(".json")) ids.add(f.replace(/\.json$/, ""));
  return ids;
}

const DAY = 86400000;

async function main() {
  const { limit, maxMinutes, dryRun } = parseArgs();
  const started = Date.now();
  const map = JSON.parse(fs.readFileSync(MAP_FILE, "utf8"));
  const published = new Set([...fileIds(), ...(await listPublishedIds().catch(() => new Set()))]);
  const progressRows = await listProgress().catch(() => []);
  const progress = new Map(progressRows.map((r) => [r.subject_id, r]));

  const pending = [];
  for (const track of map.tracks) {
    for (const gKey of GRADE_ORDER) {
      for (const subj of track.grades[gKey] || []) {
        const subjectId = `${subj}-${gKey}-${track.id}`;
        if (published.has(subjectId)) continue;
        const pr = progress.get(subjectId);
        const recentlyBlocked = pr && pr.status === "blocked" && pr.attempts >= 3 && Date.now() - new Date(pr.updated_at) < 14 * DAY;
        if (recentlyBlocked) continue; // needs attention, not more quota
        pending.push({ track: track.id, trackName: track.name, gradeKey: gKey, gradeName: map.grades[gKey],
          subjectKey: subj, subjectName: map.subjects[subj], subjectId, resume: Boolean(pr && Object.keys(pr.state?.units || {}).length) });
      }
    }
  }
  // resume partially-built subjects first, then core subjects of earlier grades
  pending.sort((a, b) => Number(b.resume) - Number(a.resume)
    || SUBJECT_PRIORITY.indexOf(a.subjectKey) - SUBJECT_PRIORITY.indexOf(b.subjectKey)
    || GRADE_ORDER.indexOf(a.gradeKey) - GRADE_ORDER.indexOf(b.gradeKey));

  console.log(`Pending curricula: ${pending.length} | published: ${published.size} | resumable: ${pending.filter((p) => p.resume).length}`);
  if (dryRun) {
    for (const p of pending.slice(0, 20)) console.log(`  would run: ${p.subjectId} — ${p.subjectName} ${p.gradeName}${p.resume ? " (resume)" : ""}`);
    return;
  }
  if (!isAiEnabled()) { console.log("⏸ لا يوجد مزود ذكاء اصطناعي مهيأ"); return; }

  let ok = 0, failed = 0, paused = false, attempted = 0;
  for (const p of pending) {
    if (attempted >= limit) break;
    if ((Date.now() - started) / 60000 > maxMinutes) { console.log("⏱ انتهت ميزانية الوقت"); break; }
    if (!aiAvailableNow()) { paused = true; console.log("⏸ كل مزودي الذكاء الاصطناعي في فترة انتظار — إيقاف هادئ"); break; }
    attempted += 1;
    console.log(`\n▶ ${p.subjectName} — ${p.gradeName} (${p.trackName}) → ${p.subjectId}${p.resume ? " [استئناف]" : ""}`);
    try {
      const result = await runCurriculumPipeline({ subject: p.subjectName, grade: p.gradeName, track: p.track, subjectId: p.subjectId, maxPages: 10 });
      for (const step of result.steps || []) console.log(`  [${step.agent}] ${step.status} — ${step.detail}`);
      if (result.published) {
        ok += 1;
        console.log(`  ✅ نُشر (${result.published.lessons} درساً، ${result.published.questions} سؤالاً)`);
      } else if (result.paused) {
        paused = true;
        console.log(`  ⏸ ${result.reason}`);
        break; // no point burning more quota today
      } else {
        failed += 1;
        const reason = result.reason || result.gate?.blockers?.join("؛ ") || "غير معروف";
        console.log(`  ❌ ${reason}`);
        const prev = await loadProgress(p.subjectId).catch(() => null);
        await saveProgress(p.subjectId, { state: prev?.state || {}, status: "blocked", reason: reason.slice(0, 500), bumpAttempt: true }).catch(() => {});
      }
    } catch (e) {
      failed += 1;
      console.log(`  ❌ error: ${e.message}`);
    }
  }
  console.log(`\nSUMMARY ok=${ok} blocked=${failed} paused=${paused} attempted=${attempted} remaining=${Math.max(pending.length - ok, 0)}`);
}

main().catch((e) => { console.error("pipeline-fill failed:", e); process.exit(1); });
