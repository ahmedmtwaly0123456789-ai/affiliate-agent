#!/usr/bin/env node
/**
 * Fill missing curricula from the curriculum map.
 * Reads data/curriculum-map.json, finds subjects that have no curriculum file
 * yet, and runs the collection pipeline on them one by one (most important
 * first: core subjects of earlier grades).
 *
 * Usage: node scripts/pipeline-fill.mjs [--limit 3] [--dry-run]
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { runCurriculumPipeline } from "../lib/pipeline.js";

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const MAP_FILE = path.join(ROOT, "data", "curriculum-map.json");
const CURRICULA_DIR = path.join(ROOT, "data", "curricula");

const GRADE_ORDER = ["g1", "g2", "g3", "g4", "g5", "g6", "g7", "g8", "g9"];
const SUBJECT_PRIORITY = ["math", "arabic", "quran", "nahw", "fiqh", "science", "social", "tawhid", "english", "ict", "sarf", "tajwid"];

function parseArgs() {
  const args = {};
  for (let i = 2; i < process.argv.length; i += 1) {
    const a = process.argv[i];
    if (a === "--limit") {
      args.limit = Number(process.argv[++i]);
    } else if (a === "--dry-run") {
      args.dryRun = true;
    }
  }
  return { limit: args.limit || 3, dryRun: Boolean(args.dryRun) };
}

function existingCurriculaIds() {
  const ids = new Set();
  if (fs.existsSync(CURRICULA_DIR)) {
    for (const f of fs.readdirSync(CURRICULA_DIR)) {
      if (f.endsWith(".json")) ids.add(f.replace(/\.json$/, ""));
    }
  }
  return ids;
}

function gradeCodeToId(gradeKey, trackId) {
  // map key (g5) → subject id suffix (g5); subject → prefix (math-g5-national)
  const map = JSON.parse(fs.readFileSync(MAP_FILE, "utf8"));
  return map;
}

async function main() {
  const { limit, dryRun } = parseArgs();
  const map = JSON.parse(fs.readFileSync(MAP_FILE, "utf8"));
  const existing = existingCurriculaIds();

  // Build the pending queue: (track, grade, subject) with no curriculum file
  const pending = [];
  for (const track of map.tracks) {
    for (const gKey of GRADE_ORDER) {
      const subjects = track.grades[gKey] || [];
      for (const subj of subjects) {
        const subjectId = `${subj}-${gKey}-${track.id}`;
        if (existing.has(subjectId)) continue;
        pending.push({
          track: track.id,
          trackName: track.name,
          gradeKey: gKey,
          gradeName: map.grades[gKey],
          subjectKey: subj,
          subjectName: map.subjects[subj],
          subjectId
        });
      }
    }
  }

  // priority: core subjects first, then by grade order
  pending.sort((a, b) => {
    const pa = SUBJECT_PRIORITY.indexOf(a.subjectKey);
    const pb = SUBJECT_PRIORITY.indexOf(b.subjectKey);
    if (pa !== pb) return pa - pb;
    return GRADE_ORDER.indexOf(a.gradeKey) - GRADE_ORDER.indexOf(b.gradeKey);
  });

  console.log(`Map: ${map.tracks.length} tracks × ${GRADE_ORDER.length} grades`);
  console.log(`Pending curricula: ${pending.length} | existing: ${existing.size}`);

  if (dryRun) {
    for (const p of pending.slice(0, 20)) {
      console.log(`  would collect: ${p.subjectId} — ${p.subjectName} ${p.gradeName} (${p.trackName})`);
    }
    return;
  }

  let published = 0;
  let failed = 0;
  for (const p of pending.slice(0, limit)) {
    console.log(`\n▶ Collecting: ${p.subjectName} — ${p.gradeName} (${p.trackName}) → ${p.subjectId}`);
    try {
      const result = await runCurriculumPipeline({
        subject: p.subjectName,
        grade: p.gradeName,
        track: p.track,
        subjectId: p.subjectId,
        maxPages: 6
      });
      for (const step of result.steps || []) {
        console.log(`  [${step.agent}] ${step.status} — ${step.detail}`);
      }
      if (result.published) {
        published += 1;
        console.log(`  ✅ published (${result.published.lessons} lessons, ${result.published.questions} questions)`);
      } else {
        failed += 1;
        console.log(`  ❌ ${result.reason || result.gate?.blockers?.join("؛ ")}`);
      }
    } catch (e) {
      failed += 1;
      console.log(`  ❌ error: ${e.message}`);
    }
  }

  console.log(`\nDone: ${published} published, ${failed} not published (of ${Math.min(limit, pending.length)} attempted).`);
}

main().catch((e) => {
  console.error("pipeline-fill failed:", e);
  process.exit(1);
});
