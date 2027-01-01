# Common stable-reference correction for HyP3 LOS maps

`scripts/rereference-hyp3-los-stack.py` applies ASF's documented correction
for optional HyP3 LOS displacement rasters:

`adjusted_LOS = original_LOS - LOS_value_at_common_reference_point`

The common reference point is supplied in WGS84 by the operator. The manifest
must include:

- `longitude_wgs84` and `latitude_wgs84`;
- `status = independently_verified_stable`;
- a non-empty `evidence_reference` identifying the independent evidence;
- a non-empty `verification_method` describing how stability was assessed.

**Important:** the script checks that these declarations are present, but it
cannot independently prove that the point is geologically stable or verify
the cited evidence. The declaration must be reviewed by the researcher.

For every pair, the script requires a completed/downloaded HyP3 result, one
classified LOS displacement GeoTIFF, one classified coherence GeoTIFF, and
matching native grids between those rasters. The common point must fall inside
both rasters, contain valid values, and have coherence >= 0.1 (the documented
default HyP3 phase-unwrapping mask threshold). All pairs must share the same
native grid, effective resolution and pass direction. No resampling or
reprojection is performed.

Each output GeoTIFF is the original LOS displacement minus the sampled LOS
value at the common point. It remains **relative displacement**, not absolute
ground motion. The report records the source job, pair dates, reference value,
coherence, output path and SHA-256 hash.

The script does not:
- select a stable reference point automatically;
- infer stability from coherence alone;
- convert unwrapped phase to displacement;
- run SBAS/PS inversion or estimate velocity/trends;
- calculate cavity probability or subsurface depth.

The resulting corrected rasters require a separate stack validation and
time-series inversion review. A high-coherence point is not automatically
stable; independent geological/structural or long-term deformation evidence
is required.

Source: [ASF Sentinel-1 InSAR Product Guide — reference point and LOS correction](https://hyp3-docs.asf.alaska.edu/guides/insar_product_guide/).
