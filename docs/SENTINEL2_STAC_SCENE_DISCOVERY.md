# Sentinel-2 STAC Scene Discovery

## Purpose

Discover candidate Sentinel-2 Level-2A acquisitions for an explicitly supplied WGS84 AOI and
date range. This is catalogue discovery only: it does not download imagery, infer subsurface
targets, or create training labels.

## Provider

The initial provider is the public Microsoft Planetary Computer STAC API:
`https://planetarycomputer.microsoft.com/api/stac/v1`

The metadata API is publicly accessible without an account. Accessing underlying Azure Blob
assets may require a short-lived SAS signature. The discovery report deliberately stores
unsigned asset hrefs only; never commit SAS tokens or signed URLs to Git.

## Configuration

Copy `config/satellite-data-intake.example.json`, replace the placeholder AOI bbox and date
range with an explicitly selected research AOI, then run:

```bash
python scripts/discover-sentinel2-scenes.py \
  --config config/my-aoi-intake.json \
  --output data/learning/intake/sentinel2-scene-candidates.json
```

The query is limited to Sentinel-2 L2A, a maximum scene cloud-cover percentage, a bounded
number of results, and required native 10 m bands B02/B03/B04/B08. Results are grouped by
MGRS tile; the tile with the most matching dates is selected to avoid mixing incompatible
grids in the first intake stage.

## Interpretation and limits

- Scene cloud-cover is a scene-level metadata value, not a pixel-level cloud mask.
- B11/B12 and SCL are deliberately not included in this initial common-native-grid list;
  they have different native resolutions. Do not silently upsample them and call that
  native-resolution evidence.
- A candidate list does not mean the imagery has been downloaded, cropped, QA-screened,
  or converted to NPZ.
- The next ingestion stage must sign asset URLs ephemerally, read only a bounded AOI window
  from cloud-optimized GeoTIFFs, preserve native CRS/transform/resolution, apply an explicit
  cloud/validity strategy, and record hashes and provenance.
- A single AOI cannot supply independent geographic holdout groups. The learning workflow
  remains blocked until independent sites exist.

## Zero-cost and privacy controls

Catalogue access is public and does not require a subscription key. Provider throttling may
apply. No paid service, API key, account credential, or SAS token is required for discovery.
Do not place exact residential AOI coordinates in public Git history; keep AOI configs private
or inject them through an explicitly approved secure mechanism.
