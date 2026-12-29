#!/usr/bin/env node
/**
 * Initial curriculum import: only seeds Neon when the live subjects table is empty.
 * This intentionally refuses to overwrite existing curricula or approved edits.
 */
import { neon } from "@neondatabase/serverless";
import { loadCurricula } from "../lib/curriculum.js";
import { storeCurriculum } from "../lib/curriculum-store.js";

const databaseUrl = String(process.env.DATABASE_URL || "").trim();
if (!databaseUrl) {
  console.error("DATABASE_URL is required");
  process.exit(1);
}

const sql = neon(databaseUrl);
const rows = await sql.query("SELECT COUNT(*)::int AS count FROM subjects");
const row = Array.isArray(rows) ? rows[0] : rows.rows?.[0];
const existing = Number(row?.count);
if (!Number.isFinite(existing)) throw new Error("Could not determine existing curriculum count.");
if (existing > 0) {
  console.log(`Skipped initial seed: Neon already contains ${existing} subjects. Existing curricula were not changed.`);
  process.exit(0);
}

const curricula = loadCurricula();
if (!curricula.length) throw new Error("No bundled curriculum files were found to seed.");
let units = 0, lessons = 0, questions = 0;
for (const curriculum of curricula) {
  const saved = await storeCurriculum(curriculum);
  if (!saved) throw new Error(`Could not persist curriculum ${curriculum.id}.`);
  units += saved.units;
  lessons += saved.lessons;
  questions += saved.questions;
  console.log(`Seeded ${saved.subjectId}: ${saved.units} units, ${saved.lessons} lessons, ${saved.questions} questions`);
}
console.log(`Initial seed complete: ${curricula.length} subjects, ${units} units, ${lessons} lessons, ${questions} questions.`);
