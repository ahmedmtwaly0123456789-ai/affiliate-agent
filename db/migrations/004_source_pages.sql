-- Raw source pages collected from the web (possibly from a home runner with an
-- Egyptian IP). The cloud pipeline analyses these instead of fetching again.
CREATE TABLE IF NOT EXISTS source_pages (
  id BIGSERIAL PRIMARY KEY,
  subject_id TEXT NOT NULL,
  url TEXT NOT NULL,
  title TEXT,
  trust NUMERIC(3,2) NOT NULL DEFAULT 0.25,
  relevance NUMERIC(3,2),
  text TEXT NOT NULL,
  fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (subject_id, url)
);
CREATE INDEX IF NOT EXISTS source_pages_subject_idx ON source_pages(subject_id, fetched_at DESC);
