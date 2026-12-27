#!/usr/bin/env node
/**
 * Diagnostic probe: hunter → collector → analyst only, with timings and what
 * each source looked like. Writes nothing. Usage:
 *   node scripts/pipeline-probe.mjs --subject "الرياضيات" --grade "الصف الخامس الابتدائي" [--track general]
 */
import { sourceHunter, collector, analyst } from "../lib/pipeline.js";
const a = process.argv.slice(2);
const arg = (k, d = "") => { const i = a.indexOf(`--${k}`); return i >= 0 ? a[i + 1] : d; };
const subject = arg("subject"), grade = arg("grade"), track = arg("track", "general");
const host = (u) => { try { return new URL(u).hostname; } catch { return u; } };
let t = Date.now();
const lap = (n) => { const s = ((Date.now() - t) / 1000).toFixed(1); t = Date.now(); console.log(`⏱ ${n}: ${s}s`); };

const h = await sourceHunter({ subject, grade, track }); lap("hunter");
console.log(`candidates: ${h.candidates.length}`);
for (const c of h.candidates) console.log(`  [${c.trust}] ${host(c.url)} — ${(c.title || "").slice(0, 70)}`);
const c = await collector({ candidates: h.candidates, maxPages: 6, subject, grade }); lap("collector");
console.log(`accepted pages: ${c.pages.length}, rejected: ${c.rejected.length}`);
for (const p of c.pages) console.log(`  ✓ rel=${p.relevance} ${host(p.url)} (${p.text.length} chars): ${p.text.slice(0, 120).replace(/\s+/g, " ")}`);
for (const r of c.rejected) console.log(`  ✗ ${host(r.url)}: ${r.why}`);
if (!c.pages.length) process.exit(2);
const an = await analyst({ subject, grade, pages: c.pages }); lap("analyst");
console.log(`analyst: units=${an.units?.length ?? "null"} coverage=${an.coverage} ${an.coverageNote || an.note || ""}`);
for (const u of an.units || []) console.log(`  - ${u.title} [${(u.lessons || []).length} lessons, objectives=${(u.objectives || []).length}]`);
