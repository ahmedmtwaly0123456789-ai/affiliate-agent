# HyP3 raster semantics and acquisition-pair metadata

The HyP3 result summarizer now classifies known GeoTIFF suffixes using the ASF
product guides. It records product role, units, and documented sign convention
separately from raw raster statistics.

Supported full-scene suffixes include:

- `_corr.tif`: normalized coherence (dimensionless, nominal range 0–1).
- `_unw_phase.tif`: unwrapped interferometric phase (radians), not displacement.
- `_wrapped_phase.tif`: wrapped phase (radians), not displacement.
- `_los_disp.tif`: optional line-of-sight displacement (meters).
- `_vert_disp.tif`: optional vertical displacement (meters), based on a
  vertical-only motion assumption.
- `_lv_theta.tif` and `_lv_phi.tif`: look-vector angles (radians).
- `_dem.tif`: terrain elevation (meters); `_water_mask.tif`: categorical mask.

The Burst InSAR product guide documents unwrapped phase, coherence, look
vectors, DEM, and water mask but does not list LOS/vertical displacement rasters
among its standard output files. Therefore, the classifier does not assume
those optional full-scene rasters exist for Burst products.

Reference and secondary acquisition timestamps are extracted only from the
HyP3 parameter text's `Reference Granule` and `Secondary Granule` fields.
The two acquisition times remain separate; neither is substituted as a
single acquisition timestamp.

No displacement is derived from unwrapped phase by this change. ASF documents
the phase-to-LOS conversion and its sign convention, but also warns that
single-interferogram displacement is relative to a reference point and that
time-series analysis is more robust. Atmospheric delays and unwrapping errors
remain material limitations. This project will not use a single pair as
proof of a subsurface cavity or depth.

References:
- ASF HyP3 Sentinel-1 InSAR Product Guide:
  https://hyp3-docs.asf.alaska.edu/guides/insar_product_guide/
- ASF HyP3 Sentinel-1 Burst InSAR Product Guide:
  https://hyp3-docs.asf.alaska.edu/guides/burst_insar_product_guide/
