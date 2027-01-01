# Autonomous Self-Learning and Deep-Learning Architecture

## Mission
Make the research platform cloud-native, automated and zero-cost-first. It must collect eligible open Earth-observation data, curate traceable datasets, learn representations from unlabelled data, train task-specific models only when independent labels exist, evaluate every candidate, and preserve a complete audit trail.

The system must never turn a self-generated pattern into a scientific fact. Generic satellite embeddings, synthetic labels and reconstruction scores are not cavity, metal or depth predictions.

## Five learning tracks
1. **Scientific knowledge (RAG):** papers, official product specifications, algorithms, failure modes and evidence limits. Every claim retains source provenance.
2. **Self-supervised learning:** learn generic representations from unlabelled Sentinel-1, Sentinel-2 and HLS time series.
3. **Synthetic simulation:** create controlled scenes with known latent geometry and parameters. Store simulation assumptions, parameter ranges and forward-model versions. Synthetic ground truth is valid only inside that simulation.
4. **Supervised research:** train a task-specific detector only when independent, traceable labels exist, including how each label was obtained.
5. **Continual learning:** add new observations, compare candidate models with the incumbent on geographically separated validation/test sets, detect drift and retain rollback capability.

## Dataset contract
A JSONL manifest contains one record per sample with: sample_id, split_group (site or independent acquisition group), modality, acquisition_date, asset_path and source. Label types are none, synthetic, independent_observation or expert_annotation. Every non-empty label needs provenance. Independent observations must explicitly declare independent_validation=true.

The same site/group may never appear in more than one of train, validation and test. Random pixel-level splitting is prohibited because it leaks spatial context.\n\nFor Sentinel-2 samples, validation requires a separate metric target footprint and surrounding context-window description. The target must lie inside the stored context window. Fractional native-pixel coordinates are geometric bookkeeping only: they do not add sub-pixel information or imply that the target is resolved by the sensor. A context patch must never be interpreted as a detection of the smaller target. Test data are held out from model selection and pseudo-label feedback.

## Initial self-supervised training
The CPU-first masked-reconstruction encoder reads NPZ tensors shaped [time, channels, height, width]. It uses train data for gradient updates, chooses a checkpoint using validation reconstruction loss and reports held-out test reconstruction loss. It is capped at 5 epochs, 15 minutes and 256 samples. It learns a generic representation only; it is not a cavity detector or depth estimator.

## Automated lifecycle
The workflow validates data provenance and split isolation, creates deterministic group-based splits, and runs CPU pretraining only when an eligible dataset exists. Model artifacts are short-lived and auditable. No model is promoted to production automatically.

Future promotion requires a model card, data lineage, independent-site test metrics, uncertainty/calibration review, leakage checks, drift review and explicit scientific approval.

## Zero-cost policy
The preferred execution path is GitHub Actions standard CPU runners and open/public datasets. No GPU or paid service is assumed. Runs have strict time/sample/epoch caps, concurrency control and short artifact retention. If a free quota, authentication token or dataset is unavailable, the workflow records a deferred/not-ready status; it must not fall back to paid compute. Free means constrained by provider quotas and terms, not unlimited or guaranteed forever.

Neon stores compact metadata, provenance, experiment records and result summaries; large rasters and model weights should not be stored as database rows. Use permitted public source URLs and temporary workflow artifacts until a durable free storage option is verified.

## Scientific limits
- Satellite surface observations do not directly reveal underground cavities or metal deposits at 20–25 m.
- A synthetic scene with a labelled cavity is not evidence that a real satellite signal uniquely identifies that cavity.
- A model trained on proxy labels can only predict the proxy task.
- Absence of a surface anomaly is not evidence that no cavity exists.
- No depth estimate is allowed without independent depth-labelled validation and demonstrated external generalisation.
