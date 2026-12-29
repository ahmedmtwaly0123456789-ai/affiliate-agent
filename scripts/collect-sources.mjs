#!/usr/bin/env node
/**
 * Collection stage only (no AI analysis): search + fetch curriculum pages and store
 * the raw text in Neon (`source_pages`). Meant to run on a runner with an Egyptian IP;
 * the cloud pipeline then analyses the stored pages.
 *
 * Usage:
 *   node scripts/collect-sources.mjs [--limit 10] [--subject-id math-g5-general] [--delay 4]
 * Subjects come from data/curriculum-map.json; ones already collected recently are skipped.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { sourceHunter, collector } from "../lib/pipeline.js";
import { storeSourcePages, loadStoredSources, neonAdapter } from "../lib/curriculum-store.js";

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const argv = process.argv.slice(2);
const arg = (k, d = null) => { const i = argv.indexOf(`--${k}`); return i >= 0 ? argv[i + 1] : d; };
const limit = Number(arg("limit", 10));
const only = arg("subject-id") || null;
const delayMs = Number(arg("delay", 4)) * 1000;
const force = argv.includes("--force");

if (!process.env.DATABASE_URL) { console.error("DATABASE_URL is required"); process.exit(1); }
const adapter = neonAdapter();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const GRADE_ORDER = ["g1", "g2", "g3", "g4", "g5", "g6", "g7", "g8", "g9"];
const PRIORITY = ["math", "arabic", "quran", "nahw", "fiqh", "science", "social", "tawhid", "english", "ict", "sarf", "tajwid"];
const map = JSON.parse(fs.readFileSync(path.join(ROOT, "data", "curriculum-map.json"), "utf8"));

const queue = [];
for (const track of map.tracks) {
  for (const g of GRADE_ORDER) {
    for (const subj of track.grades[g] || []) {
      queue.push({ track: track.id, subjectKey: subj, subject: map.subjects[subj], grade: map.grades[g], subjectId: `${subj}-${g}-${track.curriculum || (track.id === "general" ? "national" : track.id)}` });
    }
  }
}
queue.sort((a, b) => PRIORITY.indexOf(a.subjectKey) - PRIORITY.indexOf(b.subjectKey) || GRADE_ORDER.indexOf(a.subjectId.split("-")[1]) - GRADE_ORDER.indexOf(b.subjectId.split("-")[1]));

let done = 0, empty = 0, skipped = 0;
for (const item of queue) {
  if (only && item.subjectId !== only) continue;
  if (done + empty >= limit) break;
  if (!force && (await loadStoredSources(item.subjectId, { adapter })).length) { skipped += 1; continue; }
  console.log(`▶ ${item.subjectId} — ${item.subject} / ${item.grade}`);
  try {
    const h = await sourceHunter({ subject: item.subject, grade: item.grade, track: item.track });
    const c = await collector({ candidates: h.candidates, maxPages: 10, maxFetches: 24, subject: item.subject, grade: item.grade, track: item.track });
    if (!c.pages.length) {
      empty += 1;
      console.log(`  ✗ لا صفحات ذات صلة (مرشحة: ${h.candidates.length}؛ مستبعد: ${c.rejected.map((r) => r.why).slice(0, 3).join(" | ")})`);
    } else {
      await storeSourcePages(item.subjectId, c.pages, { adapter });
      done += 1;
      console.log(`  ✓ حُفظت ${c.pages.length} صفحات (${c.totalChars} حرفاً) من: ${c.domains.join("، ")}`);
    }
  } catch (e) {
    empty += 1;
    console.log(`  ✗ خطأ: ${e?.cause?.message || e.message}`);
  }
  await sleep(delayMs); // be polite to the sites
}
console.log(`\nتم: ${done} مادة محفوظة · ${empty} بلا مصادر · ${skipped} تُخطّيت (مجمّعة مسبقاً)`);
