PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS buyer_intake (
  id TEXT PRIMARY KEY,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  market TEXT NOT NULL DEFAULT 'US',
  product_category TEXT NOT NULL DEFAULT 'laptops',
  product_identified INTEGER NOT NULL CHECK (product_identified IN (0,1)),
  explicit_purchase_intent INTEGER NOT NULL CHECK (explicit_purchase_intent IN (0,1)),
  budget_present INTEGER NOT NULL CHECK (budget_present IN (0,1)),
  contact_channel_allowed INTEGER NOT NULL CHECK (contact_channel_allowed IN (0,1)),
  buying_clarity_score INTEGER NOT NULL,
  product_clarity_score INTEGER NOT NULL,
  budget_score INTEGER NOT NULL,
  timing_score INTEGER NOT NULL,
  contact_permission_score INTEGER NOT NULL,
  intent_score INTEGER NOT NULL,
  qualification_status TEXT NOT NULL CHECK (qualification_status IN ('qualified','rejected')),
  workflow_status TEXT NOT NULL DEFAULT 'pending_review'
    CHECK (workflow_status IN ('pending_review','approved','rejected','expired')),
  evidence_json TEXT NOT NULL DEFAULT '[]',
  created_by TEXT NOT NULL DEFAULT 'direct_intake'
);

CREATE INDEX IF NOT EXISTS buyer_intake_review_idx
  ON buyer_intake(workflow_status, created_at DESC);

CREATE TABLE IF NOT EXISTS permission_registry (
  integration_id TEXT PRIMARY KEY,
  provider TEXT NOT NULL,
  purpose TEXT NOT NULL,
  permission_status TEXT NOT NULL CHECK (permission_status IN ('unknown','review_required','approved','revoked')),
  evidence_url TEXT,
  reviewed_at TEXT,
  notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS audit_events (
  id TEXT PRIMARY KEY,
  occurred_at TEXT NOT NULL,
  actor TEXT NOT NULL,
  action TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  details_json TEXT NOT NULL DEFAULT '{}'
);
