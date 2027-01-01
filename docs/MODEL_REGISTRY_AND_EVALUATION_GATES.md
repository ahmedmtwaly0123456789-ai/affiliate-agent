# Model Registry and Independent Evaluation Gates

## Purpose

Keep model artifacts traceable and prevent self-generated or weakly validated models from
becoming operational detectors.

## Registration

```bash
python scripts/model-registry.py --spec candidate.json --registry models/registry
```

A candidate specification records:
- candidate ID and task;
- model artifact path (relative to the specification file);
- whether training data are real satellite data or synthetic-only;
- independent train, validation and test site/group IDs;
- finite evaluation metrics;
- label provenance, geographic and temporal holdouts, sim-to-real assessment,
  calibration review, and report paths.

Registration hashes the model artifact and writes an immutable candidate record.
An existing candidate ID cannot be overwritten.

## Candidate states

- `representation_only_not_a_detector`: generic self-supervised representation learning.
- `synthetic_benchmark_only_not_real_world_evidence`: synthetic-only model or benchmark.
- `blocked_missing_evidence`: required independent evidence is absent or groups overlap.
- `research_candidate_requires_human_scientific_review`: declared evidence gates are present;
  this is not an automatic approval or a production promotion.

## Non-negotiable policy

- Automatic promotion is always false.
- Production enablement is always false.
- Test groups must be independent of train and validation groups.
- Task-specific candidates require independent real labels, provenance, geographic and temporal
  holdouts, sim-to-real assessment, calibration review, and at least three independent test groups.
- Synthetic data cannot qualify as real-world evidence.
- Registration verifies metadata and artifact integrity, not scientific truth.
- Rollback and champion/challenger operations must remain disabled until a separately reviewed
  evaluation and human approval workflow exists.
