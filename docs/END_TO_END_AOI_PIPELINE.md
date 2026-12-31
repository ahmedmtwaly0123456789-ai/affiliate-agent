# End-to-end small AOI optical pipeline

The combined GitHub Actions workflow performs:
1. OAuth2 authentication to Copernicus Data Space Sentinel Hub using repository secrets `CDSE_CLIENT_ID` and `CDSE_CLIENT_SECRET`.
2. Sentinel-2 L2A Process API acquisition of five reflectance bands (B02, B03, B04, B08, B11).
3. Acquisition of a context square around the target (default 100 m buffer on each side) while preserving the exact target square. The operational AOI gate accepts square sides from 1 to 10 m (1–100 m²); context buffer is 0–1000 m per side.
4. Computation of NDVI, NDWI, NDBI and BSI over the context, plus a target-vs-context surface comparison.
5. Computation of Sentinel-1 VV/VH backscatter statistics and target-vs-context differences.
6. Idempotent storage of the target area, source metadata and optical/radar observations in the Neon database.
7. Export of the raster, acquisition metadata and JSON indicators as a GitHub Actions artifact.

A target at 10 m output spacing may contain only one pixel. The pipeline reports this as `insufficient_spatial_sampling`; a single pixel cannot resolve internal target geometry. Context comparison is exploratory surface anomaly screening only. It is not a cavity probability, direct underground observation or depth estimate.

The workflow rejects targets larger than 100 m² so its operational AOI stays within the requested small-footprint scope. The workflow has not been run on a real AOI. It requires valid Copernicus OAuth client secrets and the actual target coordinates. No location is assumed. Cloud/shadow masking, sensor-specific validation, SAR fusion, and independent reference calibration remain subsequent stages.

The workflow also accepts a two-letter ISO country code (default EG) so the study-area record does not have to be hard-coded to Egypt.


Spatial-resolution provenance: Sentinel-2 B02/B03/B04/B08 are native 10 m bands, while B11 and SCL are native 20 m inputs resampled to the requested output grid. Ten metres is the nominal output-spacing target; because the Process API receives integer raster dimensions, approximate pixel spacing is calculated from the context extent and requested width/height and can differ (for example, a 213 m context requested as 22 pixels is about 9.68 m spacing). A 1 m context requested as one pixel is about 1 m spacing, not 10 m. Sentinel-1 IW GRD High Resolution uses 10 m pixel spacing but approximately 20.3–20.5 m range by 22.5–22.6 m azimuth effective resolution, depending on beam. The database scalar `resolution_m` is therefore NULL for these mixed/anisotropic assets; detailed native resolution is preserved in source metadata rather than mislabelled as 10 m.
