# Sentinel-2 AOI imagery acquisition

This workflow obtains a five-band Sentinel-2 L2A GeoTIFF through the Copernicus Data Space Sentinel Hub Process API. It uses OAuth2 client credentials stored as GitHub Actions secrets:
- `CDSE_CLIENT_ID`
- `CDSE_CLIENT_SECRET`

Create an OAuth client in the Copernicus Data Space/Sentinel Hub dashboard and store the credentials only as repository secrets. Never put credentials in workflow inputs or source code. The official CDSE API uses OAuth2 for Process API requests.

The target remains a square of `SIDE_METERS` (default 10 m). A surrounding context buffer (default 100 m on every side) is requested to compare the target's surface response with its surroundings. The raster is requested at 10 m output spacing; for a 10 × 10 m target this still represents roughly one native-resolution pixel, not a detailed image of the target. The context buffer adds surrounding observations but cannot increase native sensor resolution.

The acquisition workflow has not been run without a real target site and valid OAuth secrets. It does not infer cavity presence or depth. Its output is an optical surface-reflectance stack for subsequent quality checks and indicator analysis.
