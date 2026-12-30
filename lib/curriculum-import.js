/**
 * Manual curriculum import (no AI): CSV rows -> curricula in the same shape as data/curricula/*.json.
 * One row = one question; unit/lesson columns may repeat on every row of the same lesson.
 * A row with no q_prompt defines a lesson skeleton (questions can be added later).
 */
import { questionProblem } from "./pipeline.js";
import { draftApprovalProblems } from "./draft-approval.js";

export const CSV_COLUMNS = [
  "subject_id", "subject", "grade", "track", "unit", "lesson", "summary", "content", "skills",
  "q_prompt", "q_options", "q_answer", "q_difficulty", "q_explanation"
];

/** RFC 4180 parser: quotes, doubled quotes, commas/newlines inside quotes, BOM, CRLF. */
export function parseCsv(text) {
  const src = String(text || "").replace(/^\uFEFF/, "");
  const rows = [];
  let row = [], field = "", quoted = false;
  for (let i = 0; i < src.length; i += 1) {
    const ch = src[i];
    if (quoted) {
      if (ch === '"') { if (src[i + 1] === '"') { field += '"'; i += 1; } else quoted = false; }
      else field += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === ",") { row.push(field); field = ""; }
    else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && src[i + 1] === "\n") i += 1;
      row.push(field); field = "";
      if (row.some((c) => c.trim() !== "")) rows.push(row);
      row = [];
    } else field += ch;
  }
  row.push(field);
  if (row.some((c) => c.trim() !== "")) rows.push(row);
  if (!rows.length) return [];
  const header = rows[0].map((h) => h.trim());
  return rows.slice(1).map((r) => Object.fromEntries(header.map((h, i) => [h, (r[i] ?? "").trim()])));
}

const clean = (s) => String(s ?? "").trim();
const split = (s, sep) => clean(s).split(sep).map((x) => x.trim()).filter(Boolean);

/** rows -> { curricula, errors, warnings }. Errors stop the import; warnings (e.g. few questions) do not. */
export function buildCurriculaFromRows(rows, { now = new Date() } = {}) {
  const errors = [];
  const bySubject = new Map();
  rows.forEach((r, idx) => {
    const line = idx + 2;
    const id = clean(r.subject_id);
    if (!id) return errors.push(`سطر ${line}: subject_id فارغ`);
    if (!clean(r.unit) || !clean(r.lesson)) return errors.push(`سطر ${line}: الوحدة والدرس مطلوبان`);
    let c = bySubject.get(id);
    if (!c) {
      c = { id, name: clean(r.subject), grade: clean(r.grade), curriculum: clean(r.track) || "national", description: "", units: [], _lessons: 0 };
      if (!c.name || !c.grade) errors.push(`سطر ${line}: اسم المادة والصف مطلوبان للمادة ${id}`);
      bySubject.set(id, c);
    }
    let unit = c.units.find((u) => u.title === clean(r.unit));
    if (!unit) { unit = { id: `u${c.units.length + 1}`, title: clean(r.unit), lessons: [] }; c.units.push(unit); }
    let lesson = unit.lessons.find((l) => l.title === clean(r.lesson));
    if (!lesson) {
      c._lessons += 1;
      lesson = { id: `l${c._lessons}`, title: clean(r.lesson), summary: clean(r.summary), content: clean(r.content), skills: split(r.skills, "|"), prerequisites: [], questions: [] };
      unit.lessons.push(lesson);
    } else {
      if (!lesson.summary && clean(r.summary)) lesson.summary = clean(r.summary);
      if (!lesson.content && clean(r.content)) lesson.content = clean(r.content);
    }
    if (clean(r.q_prompt)) {
      const q = {
        id: `${lesson.id}-q${lesson.questions.length + 1}`, kind: "mcq",
        difficulty: Number(r.q_difficulty) || 1, prompt: clean(r.q_prompt),
        options: split(r.q_options, "|"), answer: clean(r.q_answer), explanation: clean(r.q_explanation)
      };
      const problem = questionProblem(q);
      if (problem) errors.push(`سطر ${line}: ${problem} — «${q.prompt.slice(0, 40)}»`);
      else lesson.questions.push(q);
    }
  });
  const curricula = [...bySubject.values()].map(({ _lessons, ...c }) => ({
    ...c,
    provenance: { pipeline: "manual-import", humanAuthored: true, importedAt: now.toISOString() }
  }));
  const warnings = curricula.flatMap((c) => draftApprovalProblems(c).map((p) => `${c.id}: ${p}`));
  return { curricula, errors, warnings };
}
