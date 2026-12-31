# Optical raster analysis stage

This stage computes reproducible surface-reflectance indices from a multiband GeoTIFF clipped to a WGS84 AOI:
- NDVI: vegetation response
- NDWI: green/NIR water-related response
- NDBI: SWIR/NIR built-up or dry-surface response
- BSI: bare-soil response

It requires an input GeoTIFF and explicit band mapping. The default mapping assumes a Sentinel-2-style stack ordered so B02=2, B03=3, B04=4, B08=8, B11=11; change it to match the actual file. No automatic band order is assumed to be universally correct.

Quality guard: fewer than 9 valid common pixels yields `insufficient_spatial_sampling` and no index summaries. This matters critically for a 100 m² AOI: a nominal 10 m Sentinel-2 pixel is already approximately the size of the entire target, so the system should not manufacture a detailed internal map from one pixel.

The workflow accepts only direct HTTPS GeoTIFF URLs. Copernicus STAC discovery and data download are separate stages: CDSE STAC exposes catalogue metadata, while accessing/download of product assets may require a registered account and access token. Do not paste credentials into workflow inputs; add them only as GitHub Actions secrets if a later authenticated downloader is implemented.

This is not a cavity detector. The indices are surface indicators only; no underground depth is inferred. Cloud/shadow masking and sensor-specific calibration are not included in this baseline and must be added before scientific interpretation.
