#!/usr/bin/env node
/**
 * Import a hand-written curriculum from CSV (no AI).
 *   node scripts/import-curriculum.mjs file.csv --check          validate only
 *   node scripts/import-curriculum.mjs file.csv --out data/out   write JSON files
 *   node scripts/import-curriculum.mjs file.csv --draft          save to Neon as an admin draft (/drafts)
 * Template: docs/curriculum-template.csv  ·  Guide: docs/MANUAL_CURRICULUM_GUIDE.md
 */
import fs from "node:fs";
import path from "node:path";
import { parseCsv, buildCurriculaFromRows } from "../lib/curriculum-import.js";
import { storeDraft } from "../lib/curriculum-store.js";

const args = process.argv.slice(2);
const file = args.find((a) => !a.startsWith("--"));
if (!file) { console.error("usage: import-curriculum.mjs <file.csv> [--check|--draft|--out <dir>]"); process.exit(2); }
const outIdx = args.indexOf("--out");
const { curricula, errors, warnings } = buildCurriculaFromRows(parseCsv(fs.readFileSync(file, "utf8")));

console.log(`المواد: ${curricula.length}`);
for (const c of curricula) {
  const lessons = c.units.flatMap((u) => u.lessons);
  console.log(`- ${c.id}: ${c.units.length} وحدات · ${lessons.length} درساً · ${lessons.reduce((n, l) => n + l.questions.length, 0)} سؤالاً`);
}
if (warnings.length) console.log(`\nتنبيهات (لا تمنع الحفظ كمسودة، وتمنع النشر):\n` + warnings.slice(0, 30).map((w) => "  • " + w).join("\n"));
if (errors.length) { console.error(`\nأخطاء (${errors.length}) — لم يُحفظ شيء:\n` + errors.slice(0, 40).map((e) => "  ✖ " + e).join("\n")); process.exit(1); }

if (outIdx >= 0) {
  const dir = args[outIdx + 1];
  fs.mkdirSync(dir, { recursive: true });
  for (const c of curricula) fs.writeFileSync(path.join(dir, `${c.id}.json`), JSON.stringify(c, null, 2));
  console.log(`\nكُتبت الملفات في ${dir}`);
} else if (args.includes("--draft")) {
  for (const c of curricula) {
    const r = await storeDraft(c, { blockers: "مستورد يدوياً — بانتظار المراجعة والاعتماد", stats: { source: "csv" } });
    console.log(r ? `حُفظت المسودة ${c.id} — افتح /drafts للمراجعة والاعتماد` : "تعذر الحفظ: DATABASE_URL غير مضبوط");
  }
} else console.log("\nفحص فقط (استخدم --draft أو --out للحفظ).");
