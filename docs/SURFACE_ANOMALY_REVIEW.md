# Surface anomaly review gates

## Purpose
This layer reviews explicitly supplied, recurring **surface** contrasts after the multisensor evidence ledger and temporal evidence-quality screen. It is a fail-closed research triage step, not a detector of cavities, metals or other buried objects.

## Input contract
A JSON file contains:
- `evidence_report`: output of `scripts/multisensor-evidence-ledger.py`.
- `temporal_report`: output of `scripts/temporal-evidence-quality.py`.
- `candidates`: analyst-supplied records with a unique `candidate_id`, matching `sensor_family` and `indicator`, and explicit `evidence_ids` linking the source evidence.

Example:
```json
{
  "evidence_report": {"status": "multisensor_metadata_alignment_only", "evidence": []},
  "temporal_report": {"status": "descriptive_multi_temporal_surface_screen", "indicator_assessments": []},
  "candidates": [
    {"candidate_id": "site-a-optical-ndvi", "sensor_family": "optical", "indicator": "NDVI", "evidence_ids": ["sentinel2-period-1"]}
  ]
}
```

## Fail-closed gates
A candidate is reviewable only if:
1. Its exact indicator exists in the temporal report, is assessable, and has `recurrent_surface_contrast=true`.
2. Every linked evidence ID resolves in the evidence report.
3. Every linked evidence record passes the ledger's existing geometric target support screen (`geometric_support_only_not_detection`). Unknown or below-effective-resolution observations block reviewability.
4. Every one of the 12 surface confounders has an explicit `ruled_out_with_evidence` assessment on every linked record, with valid, distinct primary and validation evidence references resolving in the ledger.

Any missing audit, unknown reference, possible/observed/not-assessed confounder, non-recurring indicator, or inadequate target support blocks promotion. Blocking is not evidence of absence; it means the available evidence is insufficient for this review.

## Output semantics
- `surface_anomaly_reviewable_not_subsurface_detection`: passed the stated surface-review gates only. It is a research lead, not a cavity/metal detection.
- `blocked_insufficient_or_confounded_surface_evidence`: must not be promoted or interpreted as a subsurface target.

Dependency groups are exposed for inspection but are not counted as independent confirmations. No score, sensor fusion, detection probability, cavity depth, size, or underground geometry is computed.

## Run
```bash
python scripts/surface-anomaly-review.py --input surface-review-input.json --output surface-review-report.json
```

The gates are conservative operational rules, not scientifically calibrated universal thresholds. The recurring-contrast thresholds remain the documented heuristic settings of the upstream temporal screen. A reviewable result still requires independent, geographically held-out reference labels before any subsurface claim can be evaluated.
