# Sentinel-1 Burst InSAR Candidate Discovery and Dry-Run Planning

## Why add burst-level processing?

ASF provides Sentinel-1 SLC burst products and a burst-aligned identifier (`fullBurstID`) intended for baseline stacking. Matching acquisitions by the same `fullBurstID` provides a more spatially consistent candidate than matching only full-scene footprints. This remains catalogue matching, not proof that a pair has a suitable perpendicular baseline or coherent phase.

## Discovery

The discovery script queries the ASF DAAC Search API for `dataset=SLC-BURST` and `processingLevel=BURST`, restricted to the buffered AOI and date window. It retains only VV/HH co-polarized bursts with a fullBurstID and orbit direction, then forms repeat-pass candidates by exact fullBurstID, polarization and direction. Candidate temporal separations are screened at 6–48 days.

## Processing plan

The dry-run planner prepares at most one `INSAR_ISCE_BURST` request by default, using the documented HyP3 request structure. It does not authenticate or submit the job. Submission remains a separate, explicitly approved action because HyP3 Basic jobs may be publicly visible and consume processing credits.

## Resolution constraint

ASF documents three burst-product options: 20x4 (160 m effective resolution / 80 m pixel spacing), 10x2 (80 m / 40 m), and 5x1 (40 m / 20 m). The best effective resolution is therefore 40 m, not 20 m. A 1–10 m target is below this effective resolution and cannot be isolated by the product. Burst processing narrows the processed footprint; it does not create sub-resolution detail.

## Remaining gates before processing

- Confirm pair baseline through ASF baseline metadata or HyP3 processing checks; never infer it from dates.
- Confirm burst overlap, identical co-polarization and compatible orbit geometry.
- Validate precise/restituted orbit provenance and TOPS co-registration/ESD.
- Process interferogram and coherence; remove topographic phase with a suitable DEM; assess unwrapping, atmospheric/orbit errors and stable reference selection.
- Build a redundant network before time-series inversion.

## Interpretation

InSAR measures line-of-sight surface displacement. It can support monitoring of surface motion associated with multiple possible causes, but it cannot image a buried cavity, identify buried metal or estimate subsurface depth. A processing result is not proof of a subsurface target.
