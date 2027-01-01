CREATE SCHEMA IF NOT EXISTS satellite_research;

CREATE TABLE IF NOT EXISTS satellite_research.study_areas (
  area_id BIGSERIAL PRIMARY KEY,
  name TEXT NOT NULL,
  country_code CHAR(2) NOT NULL DEFAULT 'EG',
  geometry_geojson JSONB,
  description TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS satellite_research.source_assets (
  asset_id BIGSERIAL PRIMARY KEY,
  provider TEXT NOT NULL,
  collection_id TEXT NOT NULL,
  item_id TEXT NOT NULL,
  acquisition_time TIMESTAMPTZ,
  sensor TEXT NOT NULL,
  bands JSONB NOT NULL DEFAULT '[]'::jsonb,
  resolution_m NUMERIC,
  cloud_cover NUMERIC,
  footprint_geojson JSONB,
  asset_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  license TEXT NOT NULL DEFAULT 'review_required',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE(provider, collection_id, item_id)
);

CREATE TABLE IF NOT EXISTS satellite_research.observations (
  observation_id BIGSERIAL PRIMARY KEY,
  area_id BIGINT REFERENCES satellite_research.study_areas(area_id),
  asset_id BIGINT REFERENCES satellite_research.source_assets(asset_id),
  indicator_type TEXT NOT NULL,
  value JSONB NOT NULL,
  confidence NUMERIC CHECK (confidence >= 0 AND confidence <= 1),
  method_version TEXT NOT NULL,
  observed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  observation_key TEXT
);

CREATE TABLE IF NOT EXISTS satellite_research.candidate_sites (
  candidate_id BIGSERIAL PRIMARY KEY,
  area_id BIGINT REFERENCES satellite_research.study_areas(area_id),
  centroid JSONB NOT NULL,
  indicator_score NUMERIC CHECK (indicator_score >= 0 AND indicator_score <= 1),
  uncertainty NUMERIC CHECK (uncertainty >= 0 AND uncertainty <= 1),
  evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
  status TEXT NOT NULL DEFAULT 'unverified' CHECK (status IN ('unverified','reference_confirmed','rejected','needs_review')),
  model_version TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS satellite_research.model_versions (
  model_version_id BIGSERIAL PRIMARY KEY,
  model_name TEXT NOT NULL,
  checkpoint_uri TEXT,
  code_revision TEXT NOT NULL,
  training_config JSONB NOT NULL DEFAULT '{}'::jsonb,
  license_review TEXT NOT NULL DEFAULT 'pending',
  status TEXT NOT NULL DEFAULT 'candidate' CHECK (status IN ('candidate','training','evaluated','approved','retired')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS satellite_research.reference_samples (
  sample_id BIGSERIAL PRIMARY KEY,
  area_id BIGINT REFERENCES satellite_research.study_areas(area_id),
  geometry_geojson JSONB NOT NULL,
  label TEXT NOT NULL,
  evidence_source TEXT NOT NULL,
  evidence_uri TEXT,
  verification_status TEXT NOT NULL DEFAULT 'pending' CHECK (verification_status IN ('pending','verified','rejected')),
  split TEXT NOT NULL DEFAULT 'unassigned' CHECK (split IN ('unassigned','train','validation','test')),
  notes TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS satellite_research.training_runs (
  training_run_id BIGSERIAL PRIMARY KEY,
  model_version_id BIGINT REFERENCES satellite_research.model_versions(model_version_id),
  dataset_manifest JSONB NOT NULL,
  compute_provider TEXT NOT NULL DEFAULT 'not_assigned',
  status TEXT NOT NULL DEFAULT 'planned' CHECK (status IN ('planned','running','completed','failed','rejected')),
  metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
  started_at TIMESTAMPTZ,
  completed_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS satellite_research.evaluations (
  evaluation_id BIGSERIAL PRIMARY KEY,
  model_version_id BIGINT REFERENCES satellite_research.model_versions(model_version_id),
  test_manifest JSONB NOT NULL,
  metrics JSONB NOT NULL,
  leakage_check JSONB NOT NULL DEFAULT '{}'::jsonb,
  evaluated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS source_assets_sensor_time_idx ON satellite_research.source_assets(sensor, acquisition_time DESC);
CREATE INDEX IF NOT EXISTS observations_area_time_idx ON satellite_research.observations(area_id, observed_at DESC);
CREATE INDEX IF NOT EXISTS candidate_sites_score_idx ON satellite_research.candidate_sites(indicator_score DESC);
CREATE INDEX IF NOT EXISTS reference_samples_split_status_idx ON satellite_research.reference_samples(split, verification_status);

-- Idempotency for repeatable AOI processing runs.
ALTER TABLE satellite_research.observations ADD COLUMN IF NOT EXISTS observation_key TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS study_areas_name_unique_idx ON satellite_research.study_areas(name);
CREATE UNIQUE INDEX IF NOT EXISTS observations_observation_key_unique_idx ON satellite_research.observations(observation_key);

-- Depth estimates remain disabled until independent depth-verified references exist.
ALTER TABLE satellite_research.reference_samples
  ADD COLUMN IF NOT EXISTS depth_m NUMERIC CHECK (depth_m IS NULL OR depth_m >= 0);
ALTER TABLE satellite_research.reference_samples
  ADD COLUMN IF NOT EXISTS depth_uncertainty_m NUMERIC CHECK (depth_uncertainty_m IS NULL OR depth_uncertainty_m >= 0);
ALTER TABLE satellite_research.reference_samples
  ADD COLUMN IF NOT EXISTS depth_measurement_method TEXT;
ALTER TABLE satellite_research.reference_samples
  ADD COLUMN IF NOT EXISTS depth_source TEXT;
ALTER TABLE satellite_research.reference_samples
  ADD COLUMN IF NOT EXISTS depth_verified BOOLEAN NOT NULL DEFAULT FALSE
  CHECK (NOT depth_verified OR (depth_m IS NOT NULL AND depth_measurement_method IS NOT NULL AND depth_source IS NOT NULL));

ALTER TABLE satellite_research.candidate_sites
  ADD COLUMN IF NOT EXISTS depth_estimate_m NUMERIC CHECK (depth_estimate_m IS NULL OR depth_estimate_m >= 0);
ALTER TABLE satellite_research.candidate_sites
  ADD COLUMN IF NOT EXISTS depth_uncertainty_m NUMERIC CHECK (depth_uncertainty_m IS NULL OR depth_uncertainty_m >= 0);
ALTER TABLE satellite_research.candidate_sites
  ADD COLUMN IF NOT EXISTS depth_validation_status TEXT NOT NULL DEFAULT 'not_estimable'
  CHECK (depth_validation_status IN ('not_estimable','calibrated','validated'));

ALTER TABLE satellite_research.evaluations
  ADD COLUMN IF NOT EXISTS depth_mae_m NUMERIC CHECK (depth_mae_m IS NULL OR depth_mae_m >= 0);
ALTER TABLE satellite_research.evaluations
  ADD COLUMN IF NOT EXISTS depth_rmse_m NUMERIC CHECK (depth_rmse_m IS NULL OR depth_rmse_m >= 0);
ALTER TABLE satellite_research.evaluations
  ADD COLUMN IF NOT EXISTS depth_bias_m NUMERIC;
ALTER TABLE satellite_research.evaluations
  ADD COLUMN IF NOT EXISTS depth_test_count INTEGER NOT NULL DEFAULT 0 CHECK (depth_test_count >= 0);

CREATE INDEX IF NOT EXISTS reference_samples_verified_depth_idx
  ON satellite_research.reference_samples(depth_verified, depth_m)
  WHERE depth_verified = TRUE;


-- Private storage for bounded, unlabelled real Sentinel-2 learning samples.
-- The database is accessed only through DATABASE_URL and public workflow artifacts are disabled.
CREATE TABLE IF NOT EXISTS satellite_research.learning_samples (
  sample_id TEXT PRIMARY KEY,
  split_group TEXT NOT NULL,
  modality TEXT NOT NULL CHECK (modality IN ('sentinel2')),
  acquisition_date DATE,
  source TEXT NOT NULL,
  label JSONB NOT NULL DEFAULT '{"type":"none"}'::jsonb,
  sample_metadata JSONB NOT NULL,
  asset_npz BYTEA NOT NULL,
  asset_sha256 CHAR(64) NOT NULL CHECK (asset_sha256 ~ '^[0-9a-f]{64}$'),
  asset_size_bytes BIGINT NOT NULL CHECK (asset_size_bytes > 0 AND asset_size_bytes <= 2097152),
  manifest_record JSONB NOT NULL,
  synthetic BOOLEAN NOT NULL DEFAULT FALSE CHECK (synthetic = FALSE),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CHECK (label->>'type' = 'none')
);

CREATE INDEX IF NOT EXISTS learning_samples_split_group_idx
  ON satellite_research.learning_samples(split_group);
CREATE INDEX IF NOT EXISTS learning_samples_acquisition_date_idx
  ON satellite_research.learning_samples(acquisition_date DESC);
