# Candidate anomaly review gates

## Purpose

This stage organizes already validated ledger evidence for a transparent human review. It does not detect a buried object, identify a cavity or metal, estimate depth, combine sensor values, or calculate a probability. A pass means only that the submitted surface-anomaly dossier cleared the documented review gates.

## Input

A JSON document contains the existing `ledger_report` produced by `scripts/multisensor-evidence-ledger.py` and a non-empty `candidates` array. Each candidate includes:

- A unique `candidate_id` and ledger-linked `evidence_ids`.
- Optional `supporting_evidence_ids` and `contradicting_evidence_ids`, both subsets of the linked evidence and mutually disjoint. These are human-curated evidence roles, not inferred labels.
- `sampling_assessment`: evidence IDs, documented method and valid target-pixel count. The strict minimum remains nine; a count is not accepted as proof of native resolution or sample independence.
- `temporal_assessment`: linked evidence IDs and documented method. At least two distinct acquisition timestamps are required; repeated indices from one acquisition do not create extra dates.

## Gates

1. Every candidate evidence ID must resolve in the ledger.
2. Every linked evidence item must have `target_observability_screen=geometric_support_only_not_detection`. Missing or insufficient effective resolution blocks review.
3. Sampling must document at least nine valid target pixels using linked evidence and a method.
4. Temporal evidence must resolve to at least two distinct acquisition timestamps.
5. Every linked evidence record must carry a complete surface-confounder audit, and every factor must be `ruled_out_with_evidence` with resolvable validation links. Any `possible`, `observed` or `not_assessed` factor blocks review.

A blocked candidate remains blocked; this stage does not relax the strict sampling rule or fill missing metadata with assumptions.

## Output interpretation

- `blocked_insufficient_or_confounded_evidence`: one or more gates failed; inspect the blocker list.
- `eligible_for_human_review_only`: gates passed, allowing a human to inspect the surface-anomaly dossier. This is not evidence of a subsurface feature and is not a target classification.

The report explicitly prohibits detection probability, cavity/metal labels, depth estimates and sensor-fusion scores. The gate is deliberately conservative and may block most small targets because the available satellite products often cannot resolve a 10×10 m AOI at their native effective resolution.

## Run

```bash
python scripts/multisensor-evidence-ledger.py --input ledger-manifest.json --output ledger-report.json
python scripts/candidate-anomaly-review.py --input candidate-review-input.json --output candidate-review-report.json
```
