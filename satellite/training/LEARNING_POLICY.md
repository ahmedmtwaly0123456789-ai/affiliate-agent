# Learning and validation policy

1. Unlabelled imagery may be used for self-supervised representation learning, not as proof of cavities.
2. Pseudo-labels from the current model are never promoted to verified truth automatically.
3. Reference labels require a traceable independent source and a verification status.
4. Train/validation/test splits are geographic, not random image-tile splits.
5. Report precision, recall, F1, PR-AUC, calibration, false-positive rate and uncertainty.
6. Keep a locked geographic holdout set and publish model/data/code revisions with every result.
7. Any claim about subsurface cavities must distinguish visible surface features from indirect associations.
8. Model improvement is accepted only when the new version beats a baseline on the same untouched test set.
9. Review data licenses and terms before redistribution or commercial sale.
10. No claim of depth estimation is allowed unless independently supported by ground-truth depth records.
11. Only evidence tier A samples (at least nine valid native pixel centres inside the target) may enter training releases. Tier B and C samples are analysis-only and must be labelled with their tier; see docs/EVIDENCE_TIERS.md.
