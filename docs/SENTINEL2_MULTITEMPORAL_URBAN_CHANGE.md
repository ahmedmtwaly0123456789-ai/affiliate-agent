# Sentinel-2 multi-temporal acquisition and urban change

## Why this stage exists
The original AOI optical request returns one mosaic for the whole requested date interval. It is not a time series. The new stage first discovers actual Sentinel-2 L2A acquisitions through the Copernicus Data Space Sentinel Hub Catalog API, then requests each selected acquisition separately from the Process API.

## Acquisition selection
- Catalog collection: `sentinel-2-l2a`.
- Search uses the complete buffered AOI bounding box and the requested UTC date interval.
- The selector chooses at most one scene from each equal temporal bin, preferring lower scene-level `eo:cloud_cover`, and requires a common MGRS tile and at least two distinct acquisition dates.
- The default maximum is four scenes and the default scene-level cloud threshold is 80%. These are operational limits, not scientific quality guarantees.
- Each Process API request is restricted to the Catalog acquisition timestamp ±1 second. The returned product metadata is retained; the script does not assume a catalog item identifier alone proves the Process response is exactly that item.

## Grid and comparison controls
Every requested date uses the same AOI bbox and integer output dimensions. Before comparison, the script checks exact CRS, affine transform, width and height. A mismatch aborts; it never resamples one date to force alignment. It compares adjacent dates and emits surface-class/index changes only.

The SCL mask retains classes 2, 4, 5 and 6. Scene-level cloud cover is not a substitute for AOI pixel-level cloud/shadow QA. Surface classes are provisional rule-based context, not validated labels. Seasonal vegetation, soil moisture, illumination, construction, demolition and residual registration errors can all explain apparent changes.

## Outputs
- `sentinel2-timeseries/manifest.json`: selected dates, Catalog item IDs, MGRS tile, scene cloud metadata, raster paths and per-date summaries.
- One GeoTIFF and JSON provenance report per acquisition.
- `sentinel2-timeseries/historical-urban-timeseries.json`: adjacent-date comparisons and explicit limitations.

No cavity or metal detection, probability, depth estimate or negative evidence is produced.

## Official API basis
- Copernicus Data Space Sentinel Hub Catalog API: https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Catalog.html
- Copernicus Sentinel Hub Time Series guide: https://documentation.v1.dataspace.copernicus.eu/APIs/SentinelHub/UserGuides/TimeSeries.html

The official guide recommends searching Catalog for available scenes first and then issuing separate Process API requests for the selected acquisition times; a broad Process API time range alone returns a single mosaic.


## Historical change provenance gates (schema 1.1)

The historical comparison stage now requires a separate metadata JSON manifest for each input acquisition. Each manifest must include:
- `source_id`: provenance of the acquisition/catalog source.
- `product_id`: distinct source product identifier.
- `acquisition_date`: ISO date (`YYYY-MM-DD`); the before date must precede the after date.
- `processing_baseline`: source product processing baseline.
- `reflectance_provenance`: documented assertion that the input values are surface reflectance and where the calibration was established.

The metadata is an auditable assertion supplied with the input, not independent verification that the raster pixels were correctly calibrated. The tool records both baselines and explicitly flags that cross-baseline radiometric equivalence has not been independently verified.

A circular day-of-year difference is calculated. By default, differences greater than 45 days disable use of the output as a change-screening signal. This 45-day window is an operational heuristic, not a universal seasonal equivalence rule; local phenology, crop cycles, rainfall, irrigation and acquisition conditions can require a narrower or different comparison design. The numerical change statistics remain visible for audit but are marked unusable for screening when the season window fails.

CLI now requires `--before-metadata` and `--after-metadata`, each pointing to a JSON file with the fields above. Example:

```json
{
  "source_id": "Copernicus Data Space Catalog",
  "product_id": "exact Sentinel-2 product identifier",
  "acquisition_date": "2024-05-10",
  "processing_baseline": "04.00",
  "reflectance_provenance": "documented L2A BOA calibration and product metadata"
}
```

The date window does not prove radiometric comparability, and matching dates do not remove moisture, illumination, atmospheric correction, registration, mixed-pixel or land-management confounders. No output is interpreted as a buried cavity, metal object or depth estimate.
