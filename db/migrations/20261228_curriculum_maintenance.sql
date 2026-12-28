-- Persistent source corpus used by the post-publication maintenance agent.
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
