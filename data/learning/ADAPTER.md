# Satellite learning-data adapter

The adapter packages already-prepared, georeferenced raster stacks into the NPZ contract consumed by the self-supervised pretrainer.

## Important constraints
- It crops a pixel window around a WGS84 center; it does not reproject or resample.
- Every date in one sample must have exactly the same width, height, CRS, affine transform, resolution and ordered band count.
- Keep one modality per sample. Do not force Sentinel-1, Sentinel-2, HLS and DEM onto a common grid by silent resampling.
- Band scaling is explicit per scene through `scale_factor`; the adapter never guesses provider scale conventions.
- Optional QA is single-band and must be exactly co-registered. Specify `qa_valid_values` and/or `qa_invalid_values` only after checking the provider's QA encoding.
- Invalid pixels are set to zero in the tensor and represented by `valid_mask`. Zero is not interpreted as a physical observation where the mask is false.
- `split_group` must identify an independent site/acquisition group, not a patch identifier. All patches from one site must remain in one split.
- Output is input preparation, not a detector or evidence of subsurface visibility.

## Example config

```json
{
  "sample_id": "site-001-s2-2026",
  "split_group": "site-001",
  "modality": "sentinel2",
  "center_wgs84": {"latitude": 27.18, "longitude": 31.18},
  "patch_width_pixels": 32,
  "patch_height_pixels": 32,
  "band_names": ["B02", "B03", "B04", "B08", "B11", "B12"],
  "scenes": [
    {
      "acquisition_date": "2026-01-10",
      "asset_path": "prepared/scene-2026-01-10.tif",
      "source": "ESA Copernicus Data Space product identifier or URL",
      "scale_factor": 0.0001,
      "qa_asset_path": "prepared/scene-2026-01-10-scl.tif",
      "qa_valid_values": [4, 5, 6]
    },
    {
      "acquisition_date": "2026-02-11",
      "asset_path": "prepared/scene-2026-02-11.tif",
      "source": "ESA Copernicus Data Space product identifier or URL",
      "scale_factor": 0.0001
    }
  ]
}
```

Use the actual product's band descriptions and scaling metadata. The example is illustrative; its coordinates and filenames are not a real acquisition.

## Output
- `<sample_id>.npz`: `x` float32 with shape [T,C,H,W], and `valid_mask` bool with shape [T,H,W].
- `<sample_id>.metadata.json`: per-date lineage, CRS, affine transform, native pixel spacing, band order, QA rules and valid-pixel counts.
- `dataset-manifest.jsonl`: a manifest row compatible with the learning-dataset validator.

The adapter appends manifest rows. Use a fresh output directory or remove the prior generated manifest before rebuilding the same sample to avoid duplicate sample IDs.
