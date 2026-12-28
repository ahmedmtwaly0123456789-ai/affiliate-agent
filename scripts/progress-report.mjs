#!/usr/bin/env node
/** Daily progress report from Neon → GitHub job summary (+ Telegram if configured). */
import fs from "node:fs";
import { neonAdapter } from "../lib/curriculum-store.js";

const adapter = neonAdapter();
if (!adapter) { console.log("no DATABASE_URL — report skipped"); process.exit(0); }
const map = JSON.parse(fs.readFileSync(new URL("../data/curriculum-map.json", import.meta.url), "utf8"));
const total = map.tracks.reduce((n, t) => n + Object.values(t.grades).reduce((m, v) => m + v.length, 0), 0);

const pub = await adapter.all(`SELECT subject_id, name, lessons, questions, published_at FROM published_curricula ORDER BY published_at DESC`);
const prog = await adapter.all(`SELECT subject_id, status, attempts, last_reason, updated_at, state FROM pipeline_progress WHERE status <> 'published' ORDER BY updated_at DESC`);
const runs = await adapter.all(`SELECT status, count(*)::int AS n FROM pipeline_runs WHERE finished_at > NOW() - INTERVAL '24 hours' GROUP BY 1`);

const paused = prog.filter((p) => p.status === "paused_quota");
const blocked = prog.filter((p) => p.status === "blocked");
const lines = [
  `📚 تقدم المناهج — ${new Date().toISOString().slice(0, 10)}`,
  `منشور في قاعدتك: ${pub.length} من ${total} مادة (${Math.round((pub.length / total) * 100)}%)`,
  `الدروس: ${pub.reduce((n, r) => n + r.lessons, 0)} · الأسئلة: ${pub.reduce((n, r) => n + r.questions, 0)}`,
  `متوقفة لنفاد الحصص وتُستأنف تلقائياً: ${paused.length}`,
  `محجوبة وتحتاج مصادر أفضل: ${blocked.length}`,
  `تشغيلات آخر 24 ساعة: ${runs.map((r) => `${r.status}=${r.n}`).join("، ") || "لا شيء"}`
];
if (paused.length) lines.push("", "قيد الاستئناف:", ...paused.slice(0, 8).map((p) => `• ${p.subject_id} — ${Object.keys(p.state?.units || {}).length}/${p.state?.outline?.units?.length || "?"} وحدات`));
if (blocked.length) lines.push("", "محجوبة:", ...blocked.slice(0, 8).map((p) => `• ${p.subject_id} (${p.attempts} محاولات): ${(p.last_reason || "").slice(0, 90)}`));
const text = lines.join("\n");
console.log(text);
if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, text.replace(/\n/g, "\n\n") + "\n");
const token = process.env.TELEGRAM_BOT_TOKEN, chat = process.env.TELEGRAM_CHAT_ID;
if (token && chat) {
  try {
    const r = await fetch(`https://api.telegram.org/bot${token}/sendMessage`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ chat_id: chat, text }) });
    console.log("telegram:", r.status);
  } catch (e) { console.log("telegram failed:", e.message); }
}
