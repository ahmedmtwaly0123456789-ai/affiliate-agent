# Pretrained model shortlist and constraints

The registry deliberately selects existing pretrained weights rather than claiming to have trained a cavity detector.

| Candidate | Published checkpoint | Inputs and constraints | Current status |
|---|---|---|---|
| Prithvi-EO-2.0 100M-TL | IBM/NASA Hugging Face | HLS-style six optical bands; pretraining granularity 30 m. Sentinel-2 harmonization is required. Apache-2.0 model card. | Candidate; best lightweight starting point for generic optical features, but spatial scale is unsuitable for resolving a 100 m² target internally. |
| CROMA Base | Official Hugging Face weights | Two SAR channels plus twelve Sentinel-2 optical channels; default 120×120 pixel context. | Candidate; license review and channel preparation pending. |
| SatMAE | Official research repository/checkpoints | Checkpoint-specific multispectral and temporal preprocessing; large configurations are compute intensive. | Candidate; license and checkpoint compatibility review pending. |

These models are generic Earth-observation representation models, not cavity or cave detectors. None has been shown to predict void depth from satellite imagery. Their representations may be evaluated for surface anomalies only, and only against independent reference labels. The current five-band Sentinel-2 acquisition is not yet a direct input to any of these encoders without a model-specific harmonization/preprocessing stage.

Model registry policy:
- no self-generated pseudo-labels as ground truth;
- geographic train/validation/test separation;
- independent, verified reference samples;
- review checkpoint and code licenses before redistribution or commercial use;
- no numerical depth estimate without depth-verified reference sites and held-out validation.
