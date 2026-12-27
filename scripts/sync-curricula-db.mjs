#!/usr/bin/env node
/**
 * Push every curriculum in data/curricula/*.json into Neon.
 * Usage: DATABASE_URL=... node scripts/sync-curricula-db.mjs [--dry-run]
 * Safe to re-run: each subject is replaced atomically.
 */
import { loadCurricula } from "../lib/curriculum.js";
import { storeCurriculum, buildStatements } from "../lib/curriculum-store.js";

const dry = process.argv.includes("--dry-run");
const list = loadCurricula();
if (!dry && !process.env.DATABASE_URL) {
  console.error("DATABASE_URL is required (or pass --dry-run)");
  process.exit(1);
}
let failed = 0;
for (const c of list) {
  try {
    if (dry) {
      const { counts, status } = buildStatements(c);
      console.log(`[dry] ${c.id} (${status}): ${counts.units}u/${counts.lessons}l/${counts.questions}q`);
    } else {
      const r = await storeCurriculum(c);
      console.log(`stored ${r.subjectId} (${r.status}): ${r.units}u/${r.lessons}l/${r.questions}q`);
    }
  } catch (e) {
    failed += 1;
    console.error(`FAILED ${c.id}:`, e?.cause?.message || e?.message || e);
  }
}
console.log(`${list.length - failed}/${list.length} curricula synced`);
process.exit(failed ? 1 : 0);
