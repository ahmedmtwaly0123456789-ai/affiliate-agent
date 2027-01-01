# Immutable learning dataset releases

Use `scripts/version-learning-dataset.py` after manifest validation and group-based splitting to freeze a reproducible dataset release.

## Guarantees
- Re-validates the JSONL manifest before freezing.
- Rejects duplicate sample IDs and split-group leakage.
- Resolves every asset and optional metadata path relative to the manifest and rejects absolute paths or path traversal (including symlink escapes).
- Inspects NPZ tensor shape, numeric finiteness, boolean validity-mask shape and non-empty valid coverage.
- Computes SHA-256 hashes and byte sizes for each tensor and metadata file.
- Writes a frozen manifest and dataset summary under a new immutable version directory; an existing version is never overwritten.
- Records modality, split, label, source, counts, hashes and creation time.

## Example
```bash
python scripts/version-learning-dataset.py \
  --manifest data/learning/dataset-manifest.jsonl \
  --output-root data/learning/releases \
  --version 2027.01.01-001
```

A version is a reproducibility and integrity record, not scientific validation. Hashes prove file identity, not label correctness or subsurface detectability. Synthetic labels remain synthetic and cannot serve as real-world ground truth.


## Private Neon persistence for real Sentinel-2 samples

The private workflow `.github/workflows/private-sentinel2-learning-intake.yml` reads the AOI
configuration from the `SATELLITE_AOI_CONFIG_JSON` repository secret. It performs bounded
STAC discovery and COG-window reads, then stores the unlabelled NPZ samples and their complete
provenance metadata in `satellite_research.learning_samples` through `DATABASE_URL`.
No georeferenced raster, manifest or AOI artifact is uploaded from the public repository.

The table enforces:
- Sentinel-2 modality only for this intake path.
- Real samples only (`synthetic = false`) and no labels (`label.type = none`).
- A 2 MiB per-sample byte limit.
- SHA-256 identity for every stored NPZ.
- Immutable sample IDs: a repeated ID with the same hash is idempotent; a different hash is
  rejected rather than overwriting the previous asset.
- Credential-free metadata; the SAS token itself is never stored.

The workflow requires `SATELLITE_AOI_CONFIG_JSON` and `DATABASE_URL` secrets. The JSON
secret follows the schema validated by `scripts/run-sentinel2-multi-aoi-intake.py`; it must
contain 1–12 sites, a unique `split_group` per independent site, a WGS84 `bbox`, and one
or more `center_wgs84` / `patch_centers`. Keep the complete JSON secret out of Git, logs,
and public artifacts.

Database persistence makes the data durable, not scientifically validated. These samples
remain unlabelled surface reflectance; they cannot be used as cavity/metal/depth ground truth.
