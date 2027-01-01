# Multi-AOI Satellite Intake Orchestration

## Purpose

Run catalogue discovery and bounded Sentinel-2 COG window ingestion across several independent
research sites in one GitHub Actions run. Each site can produce multiple spatial patches while
all patches from that site retain the same geographic split group.

## Private configuration

Store the JSON configuration as the GitHub repository Actions secret
`SATELLITE_AOI_CONFIG_JSON`. Do not commit real AOI coordinates, residential site locations,
or private site identifiers to Git.

The secret JSON contains:
- `sites`: 1–12 independent AOIs, each with a unique `split_group`, WGS84 `bbox`,
  `start_date`, and either `center_wgs84` or `patch_centers`.
- `patch_centers`: 1–8 WGS84 centers per site. All patches from the same site share one
  `split_group` and therefore remain in the same train/validation/test partition.
- `end_date` may be `today` to use the current UTC date at runtime.
- `max_scenes_per_site`: 3–12, default example 6.
- `minimum_scenes`: at least 3.
- `max_cloud_cover_percent` and `max_items_per_site`.
- Optional `reflectance_scale_factor`.

The run is capped at 12 AOIs, 8 patches per AOI, 48 total patch centers and 12 scenes per
site. It selects the newest bounded temporal stack from the best-covered MGRS tile.

## Run

```bash
SATELLITE_AOI_CONFIG_JSON='{"sites":[...]}' \
  python scripts/run-sentinel2-multi-aoi-intake.py --output-dir data/learning
```

The script writes candidate reports, NPZ assets, metadata sidecars, a manifest and a
coordinate-free run summary. Coordinates remain in the private sample metadata and should
only be uploaded as a private, short-lived workflow artifact.

## Training readiness

The downstream self-learning workflow requires at least 12 samples and at least 3 independent
geographic groups, with non-empty train/validation/test splits. Multiple patches from one site
increase sample count but do not increase the independent group count. A single target AOI
cannot serve as its own geographic holdout.

## Privacy, cost and scientific limits

- The GitHub workflow should pass the secret as an environment variable; never echo it.
- The script does not write coordinates into the run summary.
- No paid service or subscription key is used. Public provider throttling may apply.
- COG reads are bounded by patch and scene caps.
- A sample is unlabelled surface reflectance, not a cavity/metal/depth label.
- Successful intake or self-supervised reconstruction is not evidence of underground
  detectability.
