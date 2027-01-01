# Multi-AOI Satellite Intake Orchestration

## Purpose

Run catalogue discovery and bounded Sentinel-2 COG window ingestion across several independent
research sites in one GitHub Actions run. This creates unlabelled surface imagery samples only.

## Private configuration

Store the JSON configuration as the GitHub repository Actions secret
`SATELLITE_AOI_CONFIG_JSON`. Do not commit real AOI coordinates, residential site locations,
or private site identifiers to Git.

The secret JSON contains:
- `sites`: 1–12 AOIs, each with `split_group`, WGS84 `bbox`, `center_wgs84`,
  `start_date`, and optional patch dimensions.
- `end_date` may be `today` to use the current UTC date at runtime.
- `max_scenes_per_site`: 3–12, default example 6.
- `minimum_scenes`: at least 3.
- `max_cloud_cover_percent` and `max_items_per_site`.
- Optional `reflectance_scale_factor`.

Every `split_group` must be unique and identify an independent geographic site. The script
caps the run at 12 AOIs and 12 scenes per site. It selects the newest bounded temporal stack
from the best-covered MGRS tile.

## Run

```bash
SATELLITE_AOI_CONFIG_JSON='{"sites":[...]}' \
  python scripts/run-sentinel2-multi-aoi-intake.py --output-dir data/learning
```

The script writes candidate reports, NPZ assets, metadata sidecars, a manifest and a
coordinate-free run summary. Coordinates remain in the private sample metadata and should
only be uploaded as a private, short-lived workflow artifact.

## Training readiness

The downstream self-learning workflow still requires at least 12 samples and at least
3 independent site groups, with non-empty train/validation/test splits. A single target AOI
cannot serve as its own geographic holdout. More sites may be required depending on how
many samples each site produces.

## Privacy, cost and scientific limits

- The GitHub workflow should pass the secret as an environment variable; never echo it.
- The script does not write coordinates into the run summary.
- No paid service or subscription key is used. Public provider throttling may apply.
- COG reads are bounded by patch and scene caps.
- A sample is unlabelled surface reflectance, not a cavity/metal/depth label.
- Successful intake or self-supervised reconstruction is not evidence of underground
  detectability.
