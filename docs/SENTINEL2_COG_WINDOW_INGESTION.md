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
model artifact. Asset URLs are accepted only when they are unsigned HTTPS URLs on the
documented `sentinel2l2a01.blob.core.windows.net/sentinel2-l2/` Sentinel-2 L2A container.
Other hosts, non-default ports, URL credentials, fragments, and pre-existing query strings
are rejected before Rasterio opens the asset. The token is added only after this validation.
This is a strict collection-specific allowlist, not a general-purpose Planetary Computer
asset resolver. Exception messages are redacted because a remote library may include a
signed URL in its error text.

Reads are limited to the requested COG windows. Spectral windows are capped at 256×256
pixels. SCL QA source windows are checked for valid in-raster bounds and capped to a
conservative 4× output dimension per axis (and 16× output pixel count) before any remote
read. Remote GDAL HTTP reads use a 30-second timeout, at most two retries, a one-second
retry delay and at most four concurrent connections. Provider throttling can still occur;
run with small patches and a bounded scene count. The default cap is 24 acquisitions.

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

## Reflectance and coverage quality gate

Before a sample is written, each acquisition is checked after calibration and SCL masking.
The default broad sanity interval is -0.2 to 1.6 reflectance units; it is a screening
threshold, not a universal physical guarantee. At most 5% of pre-gate valid pixels per band
may fall outside this interval, and at least 25% of the patch must remain valid in every
acquisition. These values are configurable in the private AOI JSON using
`reflectance_min_value`, `reflectance_max_value`, `max_out_of_range_fraction` and
`minimum_valid_pixel_fraction`. Outliers are removed from the valid mask; a scene that
exceeds the outlier or minimum-coverage limits rejects the sample. Per-scene and per-band
valid counts and p02/p50/p98 statistics are stored in metadata.

This is a conservative numeric QA gate only. It does not verify atmospheric correction,
land-cover suitability, urban multipath, geologic interpretation or subsurface targets.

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
