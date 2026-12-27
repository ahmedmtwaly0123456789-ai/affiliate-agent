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
