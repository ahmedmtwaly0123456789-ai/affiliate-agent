# Small-area satellite catalog pipeline

The first executable stage searches Copernicus STAC metadata for Sentinel-1 GRD and Sentinel-2 L2A over a deliberately small AOI and records item metadata in Neon. It does not download raster pixels, train a model, detect a cavity, or estimate depth.

## AOI limits

Provide WGS84 bounds as `west,south,east,north`. Each side is limited to 0.005 degrees (roughly 550 m at the equator; east-west distance is smaller at higher latitudes). Smaller boxes are accepted. This is a guardrail against accidentally querying large regions, not a claim about image resolution.

## Run

GitHub Actions → **Collect small-area satellite catalog** → Run workflow. Enter the bbox and date range. The workflow uses the existing `DATABASE_URL` secret and queries the Copernicus Data Space STAC API. It stores metadata only in `satellite_research.source_assets`; duplicate items are updated idempotently.

## Next stages

1. Choose a test site's exact coordinates and run this collector.
2. Add raster download/window clipping and pixel-level preprocessing for that AOI.
3. Extract optical/SAR/terrain features and evaluate candidate pretrained encoders.
4. Only investigate depth estimation if independent, depth-verified reference sites exist. Satellite-only outputs remain surface-indicator probabilities otherwise.

Copernicus STAC endpoint: https://stac.dataspace.copernicus.eu/v1/
