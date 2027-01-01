# Historical imagery intake: CORONA CAST and Brown U-2

Audit date: 2027-01-01. This is a distinct historical-data stream. It must never be conflated with contemporary Sentinel, Landsat, HLS, Planet or Satellogic observations.

## CORONA Atlas & Referencing System (CAST)
- CAST provides public non-commercial research access and advertises full-resolution image downloads.
- The intake reads the public WMS GetCapabilities layer catalogue, filters geographic candidates, then calls GetFeatureInfo at the private target centre.
- A layer is confirmed only when the service returns non-zero GRAY_INDEX pixels. Bounding-box overlap alone is not accepted.
- After pixel confirmation, the workflow attempts a WCS GeoTIFF response and retains it only when TIFF byte signatures are valid.
- CAST documents NITF imagery with replacement RPC sensor models and warns that the original imagery is not orthorectified. A WCS TIFF is not assumed to be the original master or fully orthorectified.
- References: https://corona.cast.uark.edu/ and https://cast.uark.edu/capabilities/corona.php

## Brown University / University of Toronto U-2 Egypt archive
- Public archive of declassified 1959 aerial photography. The project states that images are free to use, download and publish with citation.
- Discovery uses the published geolocated image-footprint GeoJSON. A flight path or nearby archaeological-site point is not an image footprint and cannot confirm coverage.
- Each intersecting footprint is resolved through the public Brown Digital Repository item API. Download is attempted only when a public image item exposes a high-resolution content datastream; TIFF signatures are verified before retention.
- References: https://u2egypt.brown.edu/ ; https://raw.githubusercontent.com/Brown-University-Library/u2/main/static/geolocated.geojson ; https://repository.library.brown.edu/api/items/

## Private execution
Run GitHub Actions workflow "Private historical CORONA and U-2 imagery intake" manually. It reads the existing SATELLITE_AOI_CONFIG_JSON repository secret. Neither source requires a new API key. Coordinates and target footprints are excluded from logs and the JSON report. The report and any verified TIFF downloads are uploaded as a seven-day Actions artifact. This workflow does not write to Neon.

## Acceptance and separation
1. Catalogue bbox overlap is a candidate only.
2. CORONA requires non-zero GetFeatureInfo pixels at the target centre.
3. U-2 requires a published geolocated image-footprint intersection; flight paths and nearby site points do not qualify.
4. TIFF signature is checked; HTML/error pages returned with HTTP 200 are rejected.
5. Scene/frame IDs, source, byte count and SHA-256 are preserved.
6. A downloaded image is not automatically orthorectified, calibrated, accurately geolocated, or eligible for the nine-valid-native-pixel gate.
7. Historical imagery remains separate from modern observations and cannot establish current subsurface conditions or depth.
8. No paid order, tasking or external contact is initiated.
