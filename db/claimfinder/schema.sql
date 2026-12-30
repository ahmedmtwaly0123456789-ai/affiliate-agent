-- ClaimFinder uses a dedicated PostgreSQL schema in the existing Neon database.
-- This schema is additive and does not read, alter, or delete legacy application tables.
CREATE SCHEMA IF NOT EXISTS claimfinder;

CREATE TABLE IF NOT EXISTS claimfinder.official_sources (
  source_id TEXT PRIMARY KEY,
  country_code CHAR(2) NOT NULL CHECK (country_code IN ('US','AU','CA','GB','NZ','SG','FR','ZA')),
  name TEXT NOT NULL,
  url TEXT NOT NULL,
  role TEXT NOT NULL,
  access_mode TEXT NOT NULL,
  automation_status TEXT NOT NULL DEFAULT 'not_approved',
  coverage JSONB NOT NULL DEFAULT '[]'::jsonb,
  limitations TEXT NOT NULL DEFAULT '',
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS official_sources_country_idx
  ON claimfinder.official_sources(country_code);


-- Additive source-verification metadata. HTTP reachability is never content verification.
ALTER TABLE claimfinder.official_sources
  ADD COLUMN IF NOT EXISTS authority TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS link_status TEXT NOT NULL DEFAULT 'not_checked'
    CHECK (link_status IN ('not_checked','reachable','redirect','forbidden','timeout','invalid','network_error','http_error')),
  ADD COLUMN IF NOT EXISTS link_checked_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS content_verification_status TEXT NOT NULL DEFAULT 'not_reviewed'
    CHECK (content_verification_status IN ('not_reviewed','needs_review','verified','rejected')),
  ADD COLUMN IF NOT EXISTS content_verified_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS evidence_url TEXT,
  ADD COLUMN IF NOT EXISTS verification_note TEXT NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS claimfinder.source_audit_events (
  event_id BIGSERIAL PRIMARY KEY,
  source_id TEXT NOT NULL REFERENCES claimfinder.official_sources(source_id),
  audit_kind TEXT NOT NULL CHECK (audit_kind IN ('link','content')),
  link_status TEXT CHECK (link_status IN ('reachable','redirect','forbidden','timeout','invalid','network_error','http_error')),
  content_verification_status TEXT CHECK (content_verification_status IN ('needs_review','verified','rejected')),
  http_status INTEGER,
  evidence_url TEXT,
  note TEXT NOT NULL DEFAULT '',
  checked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CHECK (
    (audit_kind = 'link' AND link_status IS NOT NULL AND content_verification_status IS NULL)
    OR
    (audit_kind = 'content' AND content_verification_status IS NOT NULL AND link_status IS NULL)
  )
);
CREATE INDEX IF NOT EXISTS source_audit_events_source_time_idx
  ON claimfinder.source_audit_events(source_id, checked_at DESC);
CREATE INDEX IF NOT EXISTS source_audit_events_kind_time_idx
  ON claimfinder.source_audit_events(audit_kind, checked_at DESC);
