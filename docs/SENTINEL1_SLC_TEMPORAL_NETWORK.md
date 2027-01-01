# Sentinel-1 SLC Temporal Network Planning

## Purpose

The existing Sentinel-1 SLC discovery stage finds metadata-level IW SLC pair candidates. This stage organizes those candidates into temporal graph components and selects a connected set of pairs, preferring shorter temporal baselines while preserving graph connectivity. It is a planning and quality-control layer only.

## Scientific workflow

1. Discover Sentinel-1 IW SLC scenes for the buffered AOI.
2. Exclude incompatible modes, orbit directions, relative orbits and polarizations.
3. Generate candidate pairs; the discovery stage's 6–48 day interval is only an initial temporal screen.
4. Build separate temporal networks for each relative orbit, orbit direction and co-polarization group.
5. Select a minimum spanning set to preserve connectivity, then add short-baseline edges for redundancy up to the configured cap.
6. Before any InSAR processing, independently verify perpendicular baselines, orbit state-vector quality, same burst footprint, TOPS co-registration and ESD residuals, coherence, DEM/topographic phase removal, unwrapping, atmospheric/orbital corrections and stable reference selection.
7. Only after those checks can a suitable multi-pair network be processed and inverted using an appropriate SBAS/PS workflow.

## Resolution and target-size constraint

ASF's Burst InSAR documentation lists these output options:

| Looks | Effective resolution | Pixel spacing |
|---|---:|---:|
| 20x4 | 160 m | 80 m |
| 10x2 | 80 m | 40 m |
| 5x1 | 40 m | 20 m |

The best listed Burst InSAR option is therefore 40 m effective resolution at 20 m pixel spacing. The smaller pixel spacing must not be misrepresented as 20 m effective resolution. A 1–10 m target cannot be isolated by this product. Burst processing improves spatial focus and processing efficiency, but it does not create sub-resolution information.

## Outputs

- `sentinel1-insar-network-plan.json`: candidate networks, acquisitions, selected pairs, graph degree/connectivity, rejected pair reasons and explicit missing evidence.
- No SLC download, job submission, credits, interferograms, displacement or cavity/depth claims are made by this stage.

## Interpretation limits

InSAR estimates line-of-sight surface displacement. It can help identify surface deformation patterns associated with several possible causes, but it cannot identify a cavity or metal body or determine subsurface depth. In dense urban areas, coherence and phase quality must be assessed locally; buildings, vegetation, surface changes and atmospheric effects can invalidate measurements.
