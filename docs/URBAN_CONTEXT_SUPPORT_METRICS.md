# Urban Context Support Metrics — Phase 2A (reviewed implementation)

## Purpose
Compare the target AOI with its surrounding context using supplied building, road, impervious-surface, vegetation, water and construction-change masks.

## Correctness and safety requirements
- Every raster must have a CRS and explicit affine georeferencing. CRS metadata alone is insufficient; missing geotransforms are rejected.
- All rasters must match exactly in CRS, affine transform, width and height. No reprojection or resampling occurs.
- Target and context geometry masks must be fully observed and non-empty. Their regions must not overlap.
- Thematic NoData is preserved independently from class membership. Coverage fractions use observed pixels only; observation coverage is reported separately. A contrast is null if either region has no valid observations.
- The CLI refuses output paths that resolve to, or alias, any input raster, including symlinks and filesystem aliases.
- Reports describe surface context only. They do not infer underground utilities, cavities, metals, depth, or causation.

## Inputs and provenance
Binary GeoTIFF masks with exact matching grids. For each thematic layer, upstream provenance must record product, acquisition date, native resolution, classification method, license and accuracy. The utility does not generate or certify those masks.

## Outputs
Native grid metadata; source paths; target/context pixel counts; per-layer class fractions and valid-observation coverage; explicit status for uncomputable contrasts; limitations.

## Tests
Tests cover fractions, NoData handling, null contrast under zero valid observations, overlapping/empty regions, grid mismatch, missing affine georeferencing, and protection against overwriting an input through a symlink.

## Integration boundary
This is support infrastructure for AOI/context metadata. Its output must remain separate from sensor anomaly evidence and cannot be used as a cavity/metal label or depth estimate. No real AOI or external urban masks have been processed in this implementation.
