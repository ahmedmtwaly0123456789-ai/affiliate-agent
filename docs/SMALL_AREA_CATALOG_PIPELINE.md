# Precise small-area catalog collection

The collector accepts the centre of a target site in WGS84 and a square side length in metres. The default is 10 m × 10 m (approximately 100 m²); smaller squares are supported down to 1 m × 1 m. The collector converts this local metric square to a WGS84 bounding box for the Copernicus STAC catalogue query.

Workflow inputs:
- centre latitude and longitude (required)
- side length in metres (default 10; range 1–100)
- date range and Sentinel collection selection

Important scientific boundary: the square is the requested area of interest, not the sensor's spatial resolution. Sentinel catalogue footprints and pixel spacing can be much larger than this AOI. A 10 m Sentinel-2 pixel is roughly the same area as the whole target, so it cannot resolve the internal shape of a 10 m × 10 m target. Sentinel-1 effective spatial resolution is also coarser than its nominal pixel spacing. This workflow indexes scene metadata only; it does not download raster pixels, detect cavities, or estimate underground depth. Satellite-only indicators must not be presented as confirmed cavities or 20–25 m depth estimates.

Run through GitHub Actions → Collect satellite catalog for precise small AOI. Enter the centre coordinates of the actual site; no default geographic site is assumed.
