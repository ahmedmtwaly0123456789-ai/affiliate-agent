/**
 * Curriculum engine: loads curriculum JSON files from data/curricula/*.json,
 * exposes subjects → units → lessons → skills, and lets the Curriculum
 * Analyzer agent split raw textbook material into that structure using AI.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { aiJson } from "./ai.js";

// Curricula loaded from the database override files with the same id.
let DB_CURRICULA = [];
let DB_LOADED_AT = 0;
const DB_TTL_MS = 60_000;

export function setDbCurricula(list) {
  DB_CURRICULA = Array.isArray(list) ? list : [];
  DB_LOADED_AT = Date.now();
}

export function dbCurriculaStale() {
  return Date.now() - DB_LOADED_AT > DB_TTL_MS;
}

const DATA_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "data", "curricula");

let CACHE = null;
let CACHE_MTIME = 0;

export function isVerifiedCurriculum(c) {
  return Boolean(
    c?.provenance?.pipeline &&
    (c.status === "verified" || c.status === "published") &&
    !/منهج\s+عينة|sample\s+curriculum/i.test(String(c.description || ""))
  );
}

export function loadCurricula() {
  const files = [];
  if (fs.existsSync(DATA_DIR)) {
    for (const f of fs.readdirSync(DATA_DIR)) {
      if (f.endsWith(".json")) files.push(f);
    }
  }
  const subjects = [];
  for (const f of files) {
    try {
      subjects.push(JSON.parse(fs.readFileSync(path.join(DATA_DIR, f), "utf8")));
    } catch {
      // skip malformed curriculum file
    }
  }
  // The test suite may load sample fixtures to exercise lesson/quiz behavior.
  // Production and preview environments always fail closed on unverified curricula.
  if (process.env.NODE_ENV === "test") {
    const byId = new Map(subjects.map((c) => [c.id, c]));
    for (const c of DB_CURRICULA) byId.set(c.id, c);
    return [...byId.values()];
  }
  const byId = new Map(subjects.filter(isVerifiedCurriculum).map((c) => [c.id, c]));
  // An unverified DB row must never shadow a separately verified bundled
  // curriculum with the same id. Only verified DB rows may override files.
  for (const c of DB_CURRICULA) {
    if (isVerifiedCurriculum(c)) byId.set(c.id, c);
  }
  return [...byId.values()];
}

export function listSubjects() {
  return loadCurricula().map((s) => ({
    id: s.id,
    name: s.name,
    grade: s.grade,
    curriculum: s.curriculum,
    description: s.description || "",
    unitCount: (s.units || []).length,
    lessonCount: (s.units || []).reduce((acc, u) => acc + (u.lessons || []).length, 0)
  }));
}

export function getSubject(id) {
  // accept both naming conventions: <subject>-<grade>-national and <subject>-<grade>-general
  const aliases = [id];
  if (typeof id === "string") {
    if (id.endsWith("-national")) aliases.push(`${id.slice(0, -"-national".length)}-general`);
    if (id.endsWith("-general")) aliases.push(`${id.slice(0, -"-general".length)}-national`);
  }
  return loadCurricula().find((s) => aliases.includes(s.id)) || null;
}

export function getLesson(subjectId, lessonId) {
  const subject = getSubject(subjectId);
  if (!subject) return null;
  for (const unit of subject.units || []) {
    const lesson = (unit.lessons || []).find((l) => l.id === lessonId);
    if (lesson) return { ...lesson, unitId: unit.id, unitTitle: unit.title, subjectId: subject.id };
  }
  return null;
}

export function allLessons(subjectId) {
  const subject = getSubject(subjectId);
  if (!subject) return [];
  const out = [];
  for (const unit of subject.units || []) {
    for (const lesson of unit.lessons || []) {
      out.push({ ...lesson, unitId: unit.id, unitTitle: unit.title, subjectId: subject.id });
    }
  }
  return out;
}

/** Question bank attached to each lesson inside curriculum JSON. */
export function lessonQuestions(subjectId, lessonId, { difficulty = null, limit = 100 } = {}) {
  const lesson = getLesson(subjectId, lessonId);
  if (!lesson) return [];
  let qs = lesson.questions || [];
  if (difficulty) qs = qs.filter((q) => q.difficulty === difficulty);
  return qs.slice(0, limit);
}

/**
 * Curriculum Analyzer agent: split raw text (a textbook chapter, for example)
 * into units/lessons/skills using AI. Returns null when AI is not configured.
 */
export async function analyzeCurriculumText(rawText, meta = {}) {
  const prompt = [
    "أنت وكيل «محلل المناهج» في منصة تعليمية.",
    "قسّم المادة الدراسية التالية إلى وحدات ودروس ومهارات.",
    "لكل درس: عنوان موجز، ملخص من سطرين، قائمة مهارات، ومتطلبات سابقة إن وجدت.",
    "",
    `المرحلة: ${meta.grade || "غير محددة"} | المادة: ${meta.subject || "غير محددة"} | المنهج: ${meta.curriculum || "national"}`,
    "",
    "المادة:",
    String(rawText || "").slice(0, 12000),
    "",
    'صيغة JSON المطلوبة: {"title": "...", "units": [{"id": "u1", "title": "...", "lessons": [{"id": "l1", "title": "...", "summary": "...", "skills": ["..."], "prerequisites": ["..."], "content": "شرح مختصر"}]}]}'
  ].join("\n");

  const result = await aiJson("محلل مناهج خبير بمناهج المرحلة الابتدائية والمتوسطة العربية.", prompt, {
    maxTokens: 8192
  });
  if (!result || !Array.isArray(result.units)) return null;
  return result;
}

/** Persist a new curriculum produced by the analyzer (writes into data/curricula). */
export function saveCurriculum(subject) {
  if (!fs.existsSync(DATA_DIR)) fs.mkdirSync(DATA_DIR, { recursive: true });
  const file = path.join(DATA_DIR, `${subject.id}.json`);
  fs.writeFileSync(file, JSON.stringify(subject, null, 2), "utf8");
  return file;
}

/** Build the pipeline status catalog, falling back to bundled files when Neon is empty. */
export function curriculumStatusSnapshot(dbCurricula, fileCurricula = loadCurricula()) {
  const hasDbCurricula = Array.isArray(dbCurricula) && dbCurricula.length > 0;
  const curricula = (hasDbCurricula ? dbCurricula : fileCurricula).filter(isVerifiedCurriculum);
  return {
    source: hasDbCurricula ? "neon" : dbCurricula === null ? "files" : "files-fallback",
    curricula: (curricula || []).map((c) => ({
      subjectId: c.id,
      name: c.name,
      grade: c.grade,
      curriculum: c.curriculum,
      units: (c.units || []).length,
      lessons: (c.units || []).reduce((n, u) => n + (u.lessons || []).length, 0),
      questions: (c.units || []).reduce((n, u) => n + (u.lessons || []).reduce((m, l) => m + (l.questions || []).length, 0), 0),
      provenance: c.provenance?.pipeline ? "pipeline" : "seed"
    }))
  };
}
