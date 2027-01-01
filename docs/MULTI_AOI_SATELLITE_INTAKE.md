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
- Optional `target_width_m` and `target_height_m` (site-level, or global defaults): target footprint dimensions in metres; each defaults to 10 m and is recorded separately from the surrounding context window.
- `patch_width_pixels` and `patch_height_pixels` define the context window, not the target. At native 10 m Sentinel-2 sampling, a nominal 10 m × 10 m footprint spans about one native pixel. Its position relative to the pixel grid is retained as fractional pixel geometry; this does not create sub-pixel information or prove target visibility.
- `minimum_scenes`: at least 3.
- `max_cloud_cover_percent` and `max_items_per_site`.
- Optional `reflectance_scale_factor`.

The run is capped at 12 AOIs, 8 patches per AOI, 48 total patch centers and 12 scenes per
site. It selects the newest bounded temporal stack from the best-covered MGRS tile. A site is
not ingested when catalogue pagination remains incomplete or an item cap leaves a next page
unread; the partial scene list is reported as `catalog_incomplete` rather than treated as a
complete temporal search.

## Run

Validate the private configuration first, without contacting the catalogue, downloading
rasters, or accessing the database:

```bash
python scripts/run-sentinel2-multi-aoi-intake.py --validate-only
```

The validation summary contains only safe counts and configured limits; it never prints
coordinates or the secret. It validates the JSON structure, AOI geometry, patch centres,
date bounds, scene limits and reflectance-quality thresholds.

Then run the actual bounded discovery and ingestion:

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
- Target footprint geometry and context-window geometry are recorded separately. The surrounding context is not evidence that the small target itself is observable.
- Successful intake or self-supervised reconstruction is not evidence of underground
  detectability.


## Private AOI handling in GitHub Actions

For the public repository, precise study-centre coordinates must not be supplied as
`workflow_dispatch` inputs or included in public workflow artifacts. The catalog,
single-period, and multi-temporal workflows now read the centre only from these repository
secrets:

- `SATELLITE_AOI_CENTER_LAT`
- `SATELLITE_AOI_CENTER_LON`

Set both under **Settings → Secrets and variables → Actions → New repository secret**.
The catalog, single-period, multi-temporal, HLS discovery and Prithvi workflows fail closed
when either centre secret is missing. The HyP3 result workflow can additionally read optional
`SATELLITE_AOI_TARGET_BBOX` and `SATELLITE_AOI_CONTEXT_BBOX` secrets.

Do not put coordinates or bounding boxes in workflow inputs, commit them to configuration
files, or upload georeferenced rasters/metadata as public artifacts. The catalog, single-period
and multi-temporal workflows persist their configured observations through the database
steps. HLS, Prithvi and HyP3 workflow outputs are intentionally not uploaded as artifacts;
they remain on the ephemeral runner until a private persistence destination is implemented.

The standalone `fetch-sentinel2-aoi` workflow and generic `analyze-optical-raster` workflow
were removed because they accepted precise AOI/raster details through public dispatch inputs
and uploaded derived geospatial outputs. Their underlying analysis/acquisition scripts remain
available to protected pipelines.


### Additional private secrets for optional workflows

- `SATELLITE_AOI_TARGET_BBOX`: optional WGS84 target bounds as `west,south,east,north`.
- `SATELLITE_AOI_CONTEXT_BBOX`: optional WGS84 context bounds as `west,south,east,north`.

The HLS and Prithvi workflows use the centre secrets above. The HyP3 workflow uses the two
optional bbox secrets only when fetching a completed result. Do not place a job-specific
bbox in the public `workflow_dispatch` form.
