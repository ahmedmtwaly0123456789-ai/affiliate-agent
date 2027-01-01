# Urban Context Support Metrics — reviewed Phase 2A

- Requires CRS plus explicit affine georeferencing; CRS-only rasters are rejected.
- Requires exact CRS, transform, dimensions and grid alignment. No reprojection/resampling.
- Target/context geometry masks must be fully observed, nonempty and nonoverlapping.
- Thematic NoData remains separate from class membership. Fractions use observed pixels only; coverage fraction is reported. Contrasts become null if either region has no valid observations.
- Output cannot overwrite an input mask, including via symlink/path aliases.
- Outputs are descriptive surface-context statistics only, never cavity/metal/depth inference.
- Each mask requires provenance: product, acquisition date, native resolution, classification method, license and accuracy.
- Tests cover fractions, NoData, null contrasts, overlap/empty masks, grid mismatch, absent affine georeferencing and output-overwrite protection.
- No real AOI or external urban mask has been processed.
