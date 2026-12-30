-- ClaimFinder uses a dedicated PostgreSQL schema in the existing Neon database.
-- This migration is additive and does not read, alter, or delete legacy Smart Tutor tables.
CREATE SCHEMA IF NOT EXISTS claimfinder;

CREATE TABLE IF NOT EXISTS claimfinder.official_sources (
  source_id TEXT PRIMARY KEY,
  country_code CHAR(2) NOT NULL CHECK (country_code IN ('US','AU','CA','GB')),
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
