# Sentinel-2 COG Window Ingestion

## Purpose

Turn a selected Sentinel-2 L2A scene candidate list into a small multi-temporal NPZ sample
using bounded Cloud-Optimized GeoTIFF window reads. The workflow reads only a configurable
pixel window around an explicitly supplied WGS84 center; it does not download entire scenes.

## Run

Prepare a private config file based on `config/sentinel2-cog-ingestion.example.json`.
The candidate report is produced by `discover-sentinel2-scenes.py`.

```bash
python scripts/ingest-sentinel2-cog-windows.py --config config/my-private-aoi-ingestion.json
```

The config must identify an independent `split_group` (site-level identifier), the center,
patch dimensions, candidate report, output directory and a minimum temporal scene count.
Do not commit precise residential AOI coordinates or private site identifiers to Git.

## Asset access and security

The script requests one short-lived public SAS token for the Sentinel-2 L2A collection at
runtime. It stays in process memory only. It is not written to a file, manifest, log, or
model artifact. Remote URLs are HTTPS-only. Exception messages are redacted because a
remote library may include a signed URL in its error text.

Reads are limited to the requested COG windows. Provider throttling can occur; run with
small patches and a bounded scene count. The default cap is 24 acquisitions.

## Spatial and QA rules

- Spectral inputs are only B02/B03/B04/B08, all at their native 10 m grid.
- Every spectral band and every acquisition must have exactly matching dimensions,
  CRS, affine transform, native resolution and pixel window. Otherwise ingestion stops.
- The SCL categorical quality layer has native 20 m resolution. It is mapped to the 10 m
  spectral window with nearest-neighbour sampling only to create a boolean QA mask.
  It is never included as a 10 m spectral band and does not improve spectral resolution.
- SCL classes 2, 4, 5 and 6 are retained. No-data, saturated/defective, cloud-shadow,
  cloud, cirrus, snow and unclassified classes are excluded.
- Scene-level cloud percentage is retained as metadata but is not a substitute for SCL
  pixel QA.
- Per-asset STAC `raster:bands` scale and offset are applied as
  `physical_value = stored_value * scale + offset`.
- If STAC omits either value, ingestion requires the corresponding explicit private-config
  fallback (`reflectance_scale_factor` or `reflectance_offset`); no silent default is used.
  Example values 0.0001 and 0.0 are illustrative only and must be verified against the exact
  asset metadata before use.
- Calibration values and provenance are recorded per band and acquisition. The source is
  recorded as `stac_raster_bands` or `explicit_config_fallback`; implausible values fail closed.

## Outputs

- `*.npz`: `x=[T,C,H,W]` float32 and `valid_mask=[T,H,W]` boolean.
- `*.metadata.json`: source item IDs, dates, tile, native grid, band order, per-band scale/offset and provenance,
  SCL policy, valid pixel counts and token expiry timestamp (not token).
- `dataset-manifest.jsonl`: one unlabelled real satellite sample with provenance.

The sample label remains `none`. It is suitable only as unlabelled input for self-supervised
representation learning after the dataset validator, immutable versioner and independent
geographic split gates pass.

## Scientific limits

This is surface reflectance data. It does not provide a direct measurement of underground
cavities, metal, or depth. A 32x32 patch at 10 m represents a 320x320 m context window,
not a 10x10 m measurement. Any model trained here is a generic representation learner,
not a subsurface detector.
