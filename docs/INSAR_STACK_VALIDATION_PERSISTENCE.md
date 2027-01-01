# Persisting InSAR stack validation

The multimodal evidence adapter accepts an optional
`--insar-stack-validation PATH` input produced by
`scripts/validate-hyp3-los-stack.py`. The multi-temporal GitHub workflow
passes `insar-los-stack-validation.json` only when that file is already
present in the workspace.

The report is stored separately in the ledger under
`insar_los_stack_validation`. It records pair counts, network connectivity,
effective resolution, target-scale observability, orbit direction, reference
point, and rejected-pair metadata. It is not converted into an observation,
does not increase `evidence_family_count`, and carries zero evidence votes.

Only the validation method version
`hyp3-insar-los-stack-validation-v1` is accepted. Reports that claim a
time-series inversion has already been performed are rejected by this adapter;
a future inversion output requires a separately reviewed schema and quality
gates.

This wiring does not create the optional file, submit HyP3 jobs, download
products, run an inversion, or write new AOI results to Neon unless the
existing workflow is separately run with its required configuration and
database credentials.
