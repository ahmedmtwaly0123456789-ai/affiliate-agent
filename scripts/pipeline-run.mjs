#!/usr/bin/env node
/**
 * Curriculum Pipeline CLI.
 *
 * Usage:
 *   node scripts/pipeline-run.mjs --subject "الرياضيات" --grade "الصف الثاني الإعدادي" \
 *        --track general --subject-id math-g8-national
 *   node scripts/pipeline-run.mjs --status
 *   node scripts/pipeline-run.mjs --map
 *
 * In GitHub Actions, GEMINI_API_KEY comes from secrets; every run is
 * recorded to data/pipeline/history.json (in-memory safe on Vercel).
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { runCurriculumPipeline, pipelineStatus, PIPELINE_AGENTS, CURRICULUM_REVIEW_AGENTS } from "../lib/pipeline.js";

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const HISTORY_DIR = path.join(ROOT, "data", "pipeline");
const HISTORY_FILE = path.join(HISTORY_DIR, "history.json");

function parseArgs() {
  const args = { _: [] };
  for (let i = 2; i < process.argv.length; i += 1) {
    const a = process.argv[i];
    if (a.startsWith("--")) {
      const key = a.slice(2);
      const next = process.argv[i + 1];
      if (!next || next.startsWith("--")) args[key] = true;
      else {
        args[key] = next;
        i += 1;
      }
    } else args._.push(a);
  }
  return args;
}

function loadHistory() {
  try {
    return JSON.parse(fs.readFileSync(HISTORY_FILE, "utf8"));
  } catch {
    return [];
  }
}

function saveRun(run) {
  fs.mkdirSync(HISTORY_DIR, { recursive: true });
  const history = loadHistory();
  history.push(run);
  // keep last 100 runs
  const trimmed = history.slice(-100);
  fs.writeFileSync(HISTORY_FILE, JSON.stringify(trimmed, null, 2), "utf8");
}

async function main() {
  const args = parseArgs();

  if (args.status) {
    const status = pipelineStatus();
    console.log(`AI enabled: ${status.aiEnabled ? "yes" : "no (seed mode only)"}`);
    console.log(`Policy: ≥${status.policy.minSourcesPerUnit} sources/unit, ≥${status.policy.minIndependentDomains} independent domains, confidence ≥${status.policy.minOverallConfidence}`);
    console.log(`Pipeline agents (${status.agents.length}):`);
    console.log(`Independent reviewers (${CURRICULUM_REVIEW_AGENTS.length}):`);
    for (const a of CURRICULUM_REVIEW_AGENTS) console.log(`  - ${a.name} (${a.id}): ${a.role}`);
    for (const a of status.agents) console.log(`  - ${a.name} (${a.id}): ${a.role}`);
    console.log(`\nCurricula (${status.curricula.length}):`);
    for (const c of status.curricula) {
      console.log(`  - ${c.subjectId} [${c.provenance}] ${c.units}u/${c.lessons}l/${c.questions}q — ${c.name}`);
    }
    const history = loadHistory();
    console.log(`\nPipeline runs recorded: ${history.length}`);
    for (const r of history.slice(-5)) {
      console.log(`  - ${r.subject} ${r.grade}: ${r.dryRun ? "🧪 dry-run" : r.ok ? "✅ published" : "❌ " + (r.reason || "blocked")} (${r.steps?.length || 0} steps)`);
    }
    return;
  }

  if (args.map) {
    const map = JSON.parse(fs.readFileSync(path.join(ROOT, "data", "curriculum-map.json"), "utf8"));
    console.log(`Grades: ${Object.keys(map.grades).join(", ")}`);
    for (const track of map.tracks) {
      console.log(`\n${track.name} (${track.id}):`);
      for (const [grade, subjects] of Object.entries(track.grades)) {
        console.log(`  ${map.grades[grade]}: ${subjects.map((s) => map.subjects[s]).join("، ")}`);
      }
    }
    return;
  }

  const subject = args.subject;
  const grade = args.grade;
  const dryRun = Boolean(args["dry-run"]);
  if (!subject || !grade || (!args["subject-id"] && !dryRun)) {
    console.error("Usage: node scripts/pipeline-run.mjs --subject <subject> --grade <grade> [--track general|azhar] --subject-id <id> [--max-pages 6]");
    process.exit(1);
  }

  console.log(`▶ Curriculum Pipeline: ${subject} — ${grade} (${args.track || "general"})`);
  console.log(`  AI: ${process.env.GEMINI_API_KEY || process.env.ZAI_API_KEY ? "enabled" : "NOT enabled — pipeline will stop at analysis"}`);

  const result = await runCurriculumPipeline({
    subject,
    grade,
    track: args.track || "general",
    subjectId: args["subject-id"] || null,
    maxPages: Number(args["max-pages"] || 6),
    dryRun
  });

  for (const step of result.steps || []) {
    console.log(`  [${step.agent}] ${step.status} — ${step.detail}`);
  }

  if (result.verification) {
    const v = result.verification.summary;
    console.log(`  Verification: ${v.verified} verified / ${v.needsReview} review / ${v.rejected} rejected — confidence ${v.overallConfidence}`);
  }
  if (result.dryRun) {
    console.log("\n🧪 DRY RUN: " + (result.ok ? "gate approved" : "blocked") + " — no curriculum was published or written to live curriculum tables.");
  } else if (result.published) {
    console.log(`\n✅ PUBLISHED: ${result.published.subjectId} (${result.published.lessons} lessons, ${result.published.questions} questions)`);
  } else if (result.ok && !result.published) {
    console.log("\n⚠ Passed the gate but no subjectId given — not saved. Pass --subject-id to publish.");
  } else {
    console.log(`\n❌ NOT published: ${result.reason || result.gate?.blockers?.join("؛ ") || "blocked by gate"}`);
  }

  saveRun({
    at: new Date().toISOString(),
    subject,
    grade,
    track: args.track || "general",
    ok: Boolean(result.ok && (result.published || result.dryRun)),
    dryRun: Boolean(result.dryRun),
    reason: result.ok ? null : result.databaseError || result.reason || result.gate?.blockers?.join("؛ ") || "blocked",
    steps: (result.steps || []).map((s) => ({ agent: s.agent, status: s.status })),
    stats: result.gate?.stats || null,
    sources: result.sources || []
  });

  process.exit(result.ok ? 0 : 2);
}

main().catch((e) => {
  console.error("Pipeline failed:", e);
  process.exit(1);
});
