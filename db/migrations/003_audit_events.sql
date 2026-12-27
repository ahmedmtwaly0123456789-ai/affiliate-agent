-- Append-only, hash-chained audit trail for the gated curriculum pipeline.
-- Safe to run repeatedly. Every gate decision, agent message, evidence
-- node and confidence score lands here; the chain hash (prev_hash + hash)
-- makes retroactive edits detectable. Nothing is ever updated or deleted.

CREATE TABLE IF NOT EXISTS audit_events (
  id UUID PRIMARY KEY,
  run_id TEXT NOT NULL,
  ts TIMESTAMPTZ NOT NULL,
  agent_id TEXT NOT NULL,
  stage TEXT NOT NULL,
  gate TEXT,
  decision TEXT CHECK (decision IS NULL OR decision IN ('pass', 'reject', 'regenerate', 'escalate_human')),
  input_hash TEXT,
  output JSONB,
  confidence DOUBLE PRECISION CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
  evidence_refs JSONB NOT NULL DEFAULT '[]'::jsonb,
  parent_event_id UUID,
  reason TEXT,
  prev_hash TEXT NOT NULL,
  hash TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS audit_events_run_idx ON audit_events(run_id, ts);
CREATE INDEX IF NOT EXISTS audit_events_gate_idx ON audit_events(gate, decision);
CREATE INDEX IF NOT EXISTS audit_events_agent_idx ON audit_events(agent_id, ts);
