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
