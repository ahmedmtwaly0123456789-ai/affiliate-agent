# Learning dataset intake

This directory is reserved for curated, licensed/accessible learning samples and their JSONL manifest. Do not commit large raw satellite scenes or private survey data here.

Expected manifest: dataset-manifest.jsonl, one JSON object per line.

Required fields:
- sample_id: stable unique identifier.
- split_group: independent site or acquisition group; all samples from one site must stay in one split.
- modality: sentinel1_slc, sentinel1_grd, sentinel2, hls, dem or derived.
- acquisition_date: ISO YYYY-MM-DD.
- asset_path: local NPZ file path relative to this manifest.
- source: official URL or declared provider label.
- label: {"type":"none"} for unlabelled data, or a provenance-bearing label object.\n- metadata_path: required for Sentinel-2; must contain matching sample_id, passed reflectance quality report, per-acquisition band statistics and per-band calibration provenance.

NPZ tensors for the initial CPU self-supervised encoder:
- x: finite float32 array shaped [time, channels, height, width].
- valid_mask: boolean array shaped [time, height, width].\n\nSentinel-2 records are rejected unless the adjacent metadata JSON proves that the reflectance\nquality gate passed, calibration sources are traceable, all four native 10 m bands have finite\nsummary statistics, and valid-pixel coverage meets the recorded threshold.

Label types:
- none: unlabelled imagery; usable for self-supervised representation learning.
- synthetic: simulation labels only; must include provenance and must never claim real-world ground truth.
- independent_observation: requires provenance and independent_validation=true.
- expert_annotation: requires annotation provenance and later inter-annotator/quality review.

No data are currently assumed to exist in this directory. The scheduled workflow must report not-ready and skip training until the manifest and assets are present and pass validation.
