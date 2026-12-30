#!/usr/bin/env node
/**
 * Run this on YOUR computer (Egyptian IP): GitHub servers are blocked by the site.
 *   node scripts/elfahras-skeleton.mjs https://elfahras.com/eg/5pr/math/lessons/ math-g5-general "الرياضيات" "الصف الخامس الابتدائي" > math-g5.csv
 * Then fill content/questions in Excel and import:  node scripts/import-curriculum.mjs math-g5.csv --draft
 */
import { parseLessonIndex, skeletonRows } from "../lib/elfahras-skeleton.js";
import { CSV_COLUMNS } from "../lib/curriculum-import.js";

const [url, subjectId, subject, grade] = process.argv.slice(2);
if (!url || !subjectId || !subject || !grade) { console.error('usage: elfahras-skeleton.mjs <index-url> <subject_id> "<subject>" "<grade>"'); process.exit(2); }
const res = await fetch(url, { headers: { "User-Agent": "Mozilla/5.0", "Accept-Language": "ar,en;q=0.8" }, signal: AbortSignal.timeout(30000) });
if (!res.ok) { console.error(`HTTP ${res.status} — الموقع رفض الطلب`); process.exit(1); }
const lessons = parseLessonIndex(await res.text());
console.error(`عدد الدروس المستخرجة: ${lessons.length}`);
if (!lessons.length) { console.error("لم أجد دروساً — شكل الصفحة مختلف عن المتوقع؛ أرسل لي مقطعاً من الصفحة"); process.exit(1); }
const q = (v) => `"${String(v).replace(/"/g, '""')}"`;
console.log("\uFEFF" + CSV_COLUMNS.join(","));
for (const r of skeletonRows(lessons, { subjectId, subject, grade })) console.log(CSV_COLUMNS.map((c) => q(r[c] ?? "")).join(","));
