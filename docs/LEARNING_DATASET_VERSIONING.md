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
