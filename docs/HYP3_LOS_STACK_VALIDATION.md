# HyP3 LOS stack validation gate

`scripts/validate-hyp3-los-stack.py` is a pre-inversion quality gate for
multiple completed full-scene HyP3 InSAR products. It is intentionally not an
SBAS/PS time-series solver.

## Manifest

Provide a JSON file with a `pairs` array. Each entry contains:

- `result_json`: path to one `hyp3-insar-results.json` output.
- `product_root`: directory containing the extracted product GeoTIFFs.
- `los_displacement_file` (optional): exact LOS raster basename. If omitted,
  exactly one raster already classified as `line_of_sight_displacement` must
  be present in the product summary.

The validator requires completed/downloaded products, exactly one reference
and secondary acquisition timestamp, an explicitly classified LOS displacement
GeoTIFF, projected metre units, and finite product effective resolution.

## Strict comparability gates

Every accepted pair must share:

- identical native CRS, affine transform, raster width and height;
- effective resolution within 0.01 m;
- the same ascending/descending pass direction;
- a reference point within 1 metre of the common reference point.

It also requires at least two unique pairs, at least three acquisition dates,
and a connected reference-secondary acquisition network. Duplicate pairs,
phase rasters, coherence rasters, missing metadata, mixed orbit directions,
different reference points, and grid mismatches are rejected. No reprojection
or resampling is allowed.

HyP3's default full-scene reference point is selected from the highest-coherence
location for each pair. It can therefore differ between pairs. The validator
rejects those stacks rather than silently treating pair-relative displacement
maps as a common absolute reference. A future workflow may correct every pair
to a separately reviewed, stable common reference point, but that correction
is not implemented here.

## Interpretation

A connected stack that passes all gates is only marked as eligible for a
separate time-series inversion review. For the project's 10 m target, standard
HyP3 full-scene products with 40–80 m effective resolution are expected to be
classified as **context time series only**, not target-scale evidence. The
validator does not calculate a trend, velocity, cumulative displacement,
uncertainty, cavity probability, or depth.

The official ASF guide explains that the optional LOS displacement raster is
in metres, with positive values toward the sensor and negative values away
from it; it also states that displacement is relative to a reference point
and that a single interferogram is not recommended for conclusions about
surface displacement. It recommends time-series analysis for a more robust
assessment. See the [ASF Sentinel-1 InSAR Product Guide](https://hyp3-docs.asf.alaska.edu/guides/insar_product_guide/),
especially the reference-point, LOS measurement, and single-interferogram
limitations sections.

No HyP3 jobs are submitted or downloaded by this validator.
