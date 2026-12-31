# NASA HLS discovery and Prithvi input preparation

## HLS discovery
`scripts/discover-hls-aoi.py` queries the public NASA CMR-STAC LPCLOUD catalogue for HLSL30 v2.0 and HLSS30 v2.0 scenes. It requires a context footprint of at least 6,720 m per side because Prithvi-EO-2.0 tiny-TL uses a 224 x 224 patch at native 30 m (6.72 km across).

The catalogue step records compatible scene metadata and six band asset URLs. It does not download image pixels. NASA documents public catalogue discovery but notes that HLS cloud assets may require Earthdata Login. See https://hls.gsfc.nasa.gov/data-access-and-tools/ and https://nasa-openscapes.github.io/earthdata-cloud-cookbook/tutorials/Find_and_Access_HLS_PointBuffer.html.

## Current limits
- A four-scene stack must use one common MGRS tile and four distinct chronological acquisitions.
- The current Prithvi extractor expects one six-band GeoTIFF per date; HLS catalogues expose individual band assets. A separate authenticated download/stack/QA preparation step is still required before inference.
- Do not run Prithvi on the small Sentinel-1/2 AOI rasters or substitute them for HLS.
- Prithvi embeddings are contextual features only, not cavity detections, cavity probabilities, or depth estimates.
- No actual AOI has been selected or downloaded by this workflow; discovery is manual dispatch only.
