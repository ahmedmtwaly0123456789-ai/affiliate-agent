-- Resumable pipeline state: what has already been paid for (AI quota) per subject.
CREATE TABLE IF NOT EXISTS pipeline_progress (
  subject_id TEXT PRIMARY KEY,
  state JSONB NOT NULL DEFAULT '{}'::jsonb,
  status TEXT NOT NULL DEFAULT 'in_progress',   -- in_progress | paused_quota | blocked | published
  attempts INT NOT NULL DEFAULT 0,
  last_reason TEXT,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
