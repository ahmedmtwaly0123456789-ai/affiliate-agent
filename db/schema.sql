-- Smart Tutor Cloud — educational platform schema (Neon PostgreSQL)
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ============================================================
-- 1) Guardians/Teachers and Students
-- ============================================================
CREATE TABLE IF NOT EXISTS guardians (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'guardian',        -- guardian | teacher | school
  email TEXT,
  phone TEXT,
  secret_hash TEXT,                             -- sha256 of access secret
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS students (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  guardian_id UUID REFERENCES guardians(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  grade TEXT NOT NULL,                          -- e.g. grade6
  curriculum TEXT NOT NULL DEFAULT 'national',  -- national | american | igcsе | ...
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS students_guardian_idx ON students(guardian_id);

-- ============================================================
-- 2) Curriculum (subjects → units → lessons → skills)
-- ============================================================
CREATE TABLE IF NOT EXISTS subjects (
  id TEXT PRIMARY KEY,                          -- e.g. math-g6-national
  name TEXT NOT NULL,
  grade TEXT NOT NULL,
  curriculum TEXT NOT NULL,
  description TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS units (
  id TEXT PRIMARY KEY,                          -- e.g. u1
  subject_id TEXT NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  order_index INT NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS units_subject_idx ON units(subject_id, order_index);

CREATE TABLE IF NOT EXISTS lessons (
  id TEXT PRIMARY KEY,                          -- e.g. l1
  unit_id TEXT NOT NULL REFERENCES units(id) ON DELETE CASCADE,
  subject_id TEXT NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  summary TEXT,
  content TEXT,                                 -- markdown body
  skills TEXT[] NOT NULL DEFAULT '{}',
  prerequisites TEXT[] NOT NULL DEFAULT '{}',
  order_index INT NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS lessons_unit_idx ON lessons(unit_id, order_index);
CREATE INDEX IF NOT EXISTS lessons_subject_idx ON lessons(subject_id);

-- ============================================================
-- 3) Question bank
-- ============================================================
CREATE TABLE IF NOT EXISTS questions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  lesson_id TEXT NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
  subject_id TEXT NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
  kind TEXT NOT NULL,                           -- mcq | truefalse | short
  difficulty INT NOT NULL CHECK (difficulty BETWEEN 1 AND 3),
  prompt TEXT NOT NULL,
  options JSONB NOT NULL DEFAULT '[]'::jsonb,   -- for mcq
  answer TEXT NOT NULL,
  explanation TEXT,
  skill TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS questions_lesson_idx ON questions(lesson_id, difficulty);

-- ============================================================
-- 4) Mastery state (adaptive level per student per lesson)
-- ============================================================
CREATE TABLE IF NOT EXISTS mastery (
  student_id UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE,
  lesson_id TEXT NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
  level INT NOT NULL DEFAULT 1 CHECK (level BETWEEN 1 AND 3),
  score_pct NUMERIC(5,2) NOT NULL DEFAULT 0,
  attempts INT NOT NULL DEFAULT 0,
  mastered_at TIMESTAMPTZ,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (student_id, lesson_id)
);

-- ============================================================
-- 5) Tests and attempts
-- ============================================================
CREATE TABLE IF NOT EXISTS tests (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  created_by UUID REFERENCES guardians(id) ON DELETE SET NULL,
  subject_id TEXT NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  lesson_ids TEXT[] NOT NULL DEFAULT '{}',
  difficulty INT NOT NULL DEFAULT 1 CHECK (difficulty BETWEEN 1 AND 3),
  question_count INT NOT NULL DEFAULT 5,
  questions JSONB NOT NULL DEFAULT '[]'::jsonb, -- embedded snapshot
  answer_key JSONB NOT NULL DEFAULT '[]'::jsonb,
  is_assignment BOOLEAN NOT NULL DEFAULT FALSE,
  assigned_to UUID[] NOT NULL DEFAULT '{}',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS attempts (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  test_id UUID NOT NULL REFERENCES tests(id) ON DELETE CASCADE,
  student_id UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE,
  lesson_id TEXT REFERENCES lessons(id) ON DELETE SET NULL,
  answers JSONB NOT NULL DEFAULT '[]'::jsonb,
  score_pct NUMERIC(5,2) NOT NULL DEFAULT 0,
  per_question JSONB NOT NULL DEFAULT '[]'::jsonb,  -- [{qid, correct, given, error_type}]
  weak_skills TEXT[] NOT NULL DEFAULT '{}',
  duration_seconds INT,
  finished_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS attempts_student_idx ON attempts(student_id, finished_at DESC);
CREATE INDEX IF NOT EXISTS attempts_test_idx ON attempts(test_id);

-- ============================================================
-- 6) Chat log with the interactive tutor
-- ============================================================
CREATE TABLE IF NOT EXISTS chat_messages (
  id BIGSERIAL PRIMARY KEY,
  student_id UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE,
  lesson_id TEXT,
  role TEXT NOT NULL,                           -- user | tutor
  content TEXT NOT NULL,
  error_type TEXT,                              -- tagged by error analyzer
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS chat_student_idx ON chat_messages(student_id, created_at);

-- ============================================================
-- 7) Study plans
-- ============================================================
CREATE TABLE IF NOT EXISTS study_plans (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id UUID NOT NULL REFERENCES students(id) ON DELETE CASCADE,
  plan JSONB NOT NULL DEFAULT '[]'::jsonb,      -- [{lesson_id, action, reason, priority}]
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS plans_student_idx ON study_plans(student_id, created_at DESC);

-- ============================================================
-- 8) Factory outputs (worksheets, exams, explanations...)
-- ============================================================
CREATE TABLE IF NOT EXISTS factory_outputs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  kind TEXT NOT NULL,                           -- worksheet | exam | answer_key | explanation | drills | diagnostic
  subject_id TEXT REFERENCES subjects(id) ON DELETE SET NULL,
  lesson_ids TEXT[] NOT NULL DEFAULT '{}',
  spec JSONB NOT NULL DEFAULT '{}'::jsonb,
  document JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_by UUID REFERENCES guardians(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS factory_kind_idx ON factory_outputs(kind, created_at DESC);

-- ============================================================
-- 9) Agent runs (orchestration/audit trail)
-- ============================================================
CREATE TABLE IF NOT EXISTS agent_runs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  agent TEXT NOT NULL,                          -- curriculum_analyzer | tutor | ...
  student_id UUID REFERENCES students(id) ON DELETE SET NULL,
  input JSONB NOT NULL DEFAULT '{}'::jsonb,
  output JSONB NOT NULL DEFAULT '{}'::jsonb,
  status TEXT NOT NULL DEFAULT 'ok',
  duration_ms INT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS agent_runs_agent_idx ON agent_runs(agent, created_at DESC);

-- ============================================================
-- 10) Curriculum pipeline audit (source-hunting → verification → publish)
-- ============================================================
CREATE TABLE IF NOT EXISTS pipeline_runs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  subject TEXT NOT NULL,
  grade TEXT NOT NULL,
  track TEXT NOT NULL DEFAULT 'general',        -- general | azhar
  subject_id TEXT,                              -- published curriculum id when saved
  status TEXT NOT NULL DEFAULT 'running',       -- running | published | blocked | failed
  reason TEXT,
  steps JSONB NOT NULL DEFAULT '[]'::jsonb,     -- [{agent, status, detail, at}]
  sources JSONB NOT NULL DEFAULT '[]'::jsonb,   -- [{url, title, trust}]
  verification JSONB NOT NULL DEFAULT '{}'::jsonb,
  stats JSONB NOT NULL DEFAULT '{}'::jsonb,     -- {units, lessons, questions}
  duration_ms INT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  finished_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS pipeline_runs_subject_idx ON pipeline_runs(subject, grade, created_at DESC);

-- Immutable curriculum snapshots: retain every approved version, not only the latest live copy.
CREATE TABLE IF NOT EXISTS curriculum_versions (
  id BIGSERIAL PRIMARY KEY,
  subject_id TEXT NOT NULL,
  version INT NOT NULL,
  status TEXT NOT NULL DEFAULT 'published',
  curriculum JSONB NOT NULL,
  provenance JSONB NOT NULL DEFAULT '{}'::jsonb,
  run_id UUID REFERENCES pipeline_runs(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE(subject_id, version)
);
CREATE INDEX IF NOT EXISTS curriculum_versions_subject_idx
  ON curriculum_versions(subject_id, version DESC);

CREATE TABLE IF NOT EXISTS published_curricula (
  subject_id TEXT PRIMARY KEY,                  -- e.g. science-g5-national
  name TEXT NOT NULL,
  grade TEXT NOT NULL,
  curriculum TEXT NOT NULL,                     -- national | azhar
  units INT NOT NULL DEFAULT 0,
  lessons INT NOT NULL DEFAULT 0,
  questions INT NOT NULL DEFAULT 0,
  provenance JSONB NOT NULL DEFAULT '{}'::jsonb, -- sources + verification summary
  run_id UUID REFERENCES pipeline_runs(id) ON DELETE SET NULL,
  published_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- 11) Refined-curriculum storage upgrades (idempotent)
-- ============================================================
-- subject/unit/lesson ids are namespaced "<subjectId>:<localId>" by lib/curriculum-store.js
ALTER TABLE subjects ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'seed';
ALTER TABLE subjects ADD COLUMN IF NOT EXISTS confidence NUMERIC(4,2);
ALTER TABLE subjects ADD COLUMN IF NOT EXISTS provenance JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE subjects ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW();
ALTER TABLE units ADD COLUMN IF NOT EXISTS verification JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE lessons ADD COLUMN IF NOT EXISTS source_ids INT[] NOT NULL DEFAULT '{}';
-- student progress refers to lessons by the app's own id, so it must not hard-reference lessons(id)
ALTER TABLE mastery DROP CONSTRAINT IF EXISTS mastery_lesson_id_fkey;
ALTER TABLE attempts DROP CONSTRAINT IF EXISTS attempts_lesson_id_fkey;

-- Independent review council results for each candidate curriculum run.
CREATE TABLE IF NOT EXISTS curriculum_reviews (
  id BIGSERIAL PRIMARY KEY,
  run_id UUID NOT NULL REFERENCES pipeline_runs(id) ON DELETE CASCADE,
  subject_id TEXT,
  reviewer TEXT NOT NULL,
  iteration INT NOT NULL DEFAULT 1,
  status TEXT NOT NULL,
  approved BOOLEAN NOT NULL DEFAULT FALSE,
  summary TEXT NOT NULL DEFAULT '',
  issues JSONB NOT NULL DEFAULT '[]'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE(run_id, reviewer, iteration)
);
CREATE INDEX IF NOT EXISTS curriculum_reviews_run_idx ON curriculum_reviews(run_id, created_at);

-- Source corpus retained for evidence revalidation and curriculum maintenance.
CREATE TABLE IF NOT EXISTS source_pages (
  subject_id TEXT NOT NULL,
  url TEXT NOT NULL,
  title TEXT,
  trust NUMERIC(5,4) NOT NULL DEFAULT 0.25,
  relevance NUMERIC(5,4),
  text TEXT NOT NULL,
  fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (subject_id, url)
);
CREATE INDEX IF NOT EXISTS source_pages_subject_fetched_idx
  ON source_pages(subject_id, fetched_at DESC);

-- Human-reviewed curriculum maintenance proposals; never auto-apply model edits.
CREATE TABLE IF NOT EXISTS curriculum_maintenance_proposals (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  subject_id TEXT NOT NULL,
  base_hash TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending_review'
    CHECK (status IN ('pending_review', 'applying', 'approved', 'rejected', 'stale', 'failed')),
  proposal JSONB NOT NULL DEFAULT '{}'::jsonb,
  reviewer_notes TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  reviewed_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS curriculum_maintenance_subject_idx
  ON curriculum_maintenance_proposals(subject_id, created_at DESC);
-- Unpublished drafts: curricula that were built but did not pass every publication gate.
-- Kept apart from live tables; only the admin viewer reads them. Safe to run repeatedly.
CREATE TABLE IF NOT EXISTS curriculum_drafts (
  subject_id TEXT PRIMARY KEY,
  curriculum JSONB NOT NULL,
  blockers TEXT,
  stats JSONB NOT NULL DEFAULT '{}'::jsonb,
  run_id UUID,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
