-- Immutable, versioned curriculum storage. Safe to run repeatedly.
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

-- Upgrade installations that created the first review table before iteration tracking.
ALTER TABLE curriculum_reviews ADD COLUMN IF NOT EXISTS iteration INT NOT NULL DEFAULT 1;
ALTER TABLE curriculum_reviews DROP CONSTRAINT IF EXISTS curriculum_reviews_run_id_reviewer_key;
CREATE UNIQUE INDEX IF NOT EXISTS curriculum_reviews_run_reviewer_iteration_idx
  ON curriculum_reviews(run_id, reviewer, iteration);
