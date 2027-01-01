# Sentinel-1 radar acquisition and analysis

The combined AOI workflow now acquires Sentinel-2 L2A optical reflectance and Sentinel-1 IW GRD dual-polarization VV/VH backscatter using the same Copernicus OAuth client secrets. Sentinel-1 processing requests Gamma0 ellipsoid, orthorectification, and a 5×5 Lee speckle filter. The radar output includes VV, VH, decibel summaries, and VH/VV ratio, with target-versus-context comparisons.

Important: requesting a 10 m output grid does not make Sentinel-1 native resolution 10 m. The target may be smaller than one effective radar resolution cell. All radar outputs are exploratory surface backscatter statistics only; they do not image underground voids or estimate depth. If a selected time window has no matching descending IW dual-polarization acquisition, the Sentinel-1 request may fail and the date range must be expanded.

## Resolution and acquisition provenance safeguards

The raster analyzer reads the acquisition JSON sidecar produced beside the GeoTIFF (or an explicit `--metadata` path). It validates the declared Sentinel-1 IW GRD sensor, VV/VH polarizations, Gamma0 ellipsoid linear-power convention, acquisition window, beam-dependent native-resolution ranges, and raster dimensions. If the sidecar is absent, the acquisition provenance is explicitly marked unverified; the analyzer does not silently assert sensor or calibration provenance.

Raster grid spacing is reported separately from effective native ground resolution. Projected CRS pixel dimensions are converted to metres only when the CRS exposes known linear units. Geographic CRS spacing remains in degrees and is never labelled as metres. The sidecar's approximate IW GRD High Resolution range/azimuth resolution (about 20.3–20.5 m by 22.5–22.6 m, beam-dependent) is not replaced by the requested 10 m output-grid spacing.

A count of nine output-grid samples is only an internal descriptive threshold. It does not prove nine independent native-resolution cells, adequate target resolution, or independent observations. Resampling, filtering, and dense output grids do not create new spatial information. These summaries remain surface backscatter context only and cannot establish a cavity, metal body, or depth.

## Database resolution field

Temporal source-asset persistence leaves the scalar `resolution_m` database column NULL for Sentinel-1 and Sentinel-2 Process API products. The requested output-grid spacing is not the same as effective native ground resolution, and the two sensors have different resolution semantics. Sensor-specific native-resolution ranges, per-band resolutions, requested spacing, calibration and acquisition metadata remain in the JSON `asset_metadata` field. A NULL scalar is intentional: it prevents a 10 m output grid from being misrepresented as a 10 m effective sensor resolution.
