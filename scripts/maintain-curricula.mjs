#!/usr/bin/env node
/**
 * Weekly maintenance round: asks the maintenance agent for update PROPOSALS on published
 * curricula (oldest first). Never edits a live curriculum; a human approves via the admin API.
 * Skips subjects that already have a pending proposal or one made in the last 14 days.
 * Usage: node scripts/maintain-curricula.mjs [--limit 3]
 */
import { loadCurriculaFromDb } from "../lib/curriculum-store.js";
import { setDbCurricula } from "../lib/curriculum.js";
import { databaseQuery, getDatabaseUrl } from "../lib/database.js";
import { proposeCurriculumMaintenance } from "../lib/curriculum-maintenance.js";
import { aiAvailableNow, isAiEnabled } from "../lib/ai.js";

const a = process.argv.slice(2);
const i = a.indexOf("--limit");
const limit = i >= 0 ? Number(a[i + 1]) || 3 : 3;

async function rows(text, params = []) {
  const r = await databaseQuery(text, params);
  return Array.isArray(r) ? r : r?.rows || [];
}

async function main() {
  if (!getDatabaseUrl()) { console.log("⏸ لا توجد قاعدة بيانات"); return; }
  if (!isAiEnabled()) { console.log("⏸ لا يوجد مزود ذكاء اصطناعي"); return; }
  setDbCurricula(await loadCurriculaFromDb());
  const subjects = await rows(`SELECT id, updated_at FROM subjects WHERE status='verified' ORDER BY updated_at ASC`);
  const recent = await rows(`SELECT DISTINCT subject_id FROM curriculum_maintenance_proposals
    WHERE status='pending_review' OR created_at > NOW() - INTERVAL '14 days'`);
  const skip = new Set(recent.map((r) => r.subject_id));
  const queue = subjects.filter((s) => !skip.has(s.id));
  console.log(`Published: ${subjects.length} | eligible: ${queue.length}`);
  let made = 0, failed = 0;
  for (const s of queue.slice(0, limit)) {
    if (!aiAvailableNow()) { console.log("⏸ نفاد حصص الذكاء الاصطناعي — إيقاف هادئ"); break; }
    try {
      const out = await proposeCurriculumMaintenance({ subjectId: s.id });
      made += 1;
      console.log(`✅ ${s.id}:`, JSON.stringify(out).slice(0, 200));
    } catch (e) {
      failed += 1;
      console.log(`❌ ${s.id}: ${e.message}`);
    }
  }
  console.log(`SUMMARY proposals=${made} failed=${failed}`);
}
main().catch((e) => { console.error("maintain failed:", e); process.exit(1); });
