# Multi-temporal surface-indicator workflow

This adapts the indirect-evidence approach associated with Sarah Parcak to a reproducible multi-sensor research workflow:

1. Define a precise target area and surrounding comparison context.
2. Acquire separate Sentinel-2 optical and Sentinel-1 radar composites for successive time periods.
3. Calculate NDVI, NDWI, NDBI and BSI, plus radar backscatter statistics.
4. Compare target and context, then calculate period-to-period changes.
5. Preserve source metadata, acquisition windows, sampling quality and outputs in Neon.
6. Compare persistent and transient changes with known positive and negative reference sites.
7. Validate on geographically separate test sites and independent field/geophysical evidence.

## Temporal design

The default interval is three months. Each period contains one least-cloud Sentinel-2 composite and one Sentinel-1 period product. This is a period-composite baseline, not a per-scene time series. Monthly and bi-monthly intervals are available for shorter date ranges. Each run is limited to 12 periods.

## Scientific limits

- The report measures surface reflectance and radar-backscatter changes only.
- Rainfall, soil moisture, seasonal vegetation, cultivation, construction, sensor geometry and processing can cause changes unrelated to underground cavities.
- Output pixel spacing is not native sensor resolution. A very small target may be sub-pixel.
- Explicit Sentinel-2 cloud/shadow masking is not implemented in this baseline and remains a required quality-control stage.
- No cavity probability or depth estimate is generated.

## Requirements

Configure GitHub Actions secrets CDSE_CLIENT_ID, CDSE_CLIENT_SECRET and DATABASE_URL. Run the workflow manually with study-area coordinates. Coordinates can be copied from the GPS-enabled website after reviewing and confirming the phone reading.
