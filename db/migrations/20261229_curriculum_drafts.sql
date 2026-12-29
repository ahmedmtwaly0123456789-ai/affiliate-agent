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
