# Evidence-linked urban surface confounder audit

## Purpose

Urban optical and SAR observations have multiple plausible surface explanations. This schema records whether each explanation was not assessed, remains possible, was observed, or was ruled out with independent evidence. It is an audit trail, not an automatic classifier and not a buried-target score.

## Required factors

Every supplied assessment must explicitly cover all of these factors:

- building geometry
- layover
- radar shadow
- double-bounce scattering
- vegetation or phenology
- surface moisture or water
- construction or demolition
- road or traffic activity
- atmospheric or radiometric effect
- co-registration error
- illumination or view geometry
- topographic effect

## Status semantics

- `not_assessed`: no determination has been made. This must remain unknown, not be interpreted as absent.
- `possible`: a plausible competing explanation supported by linked evidence and an assessment method.
- `observed`: a competing surface condition is documented by linked evidence and an assessment method.
- `ruled_out_with_evidence`: allowed only with linked evidence and a separately stated independent validation basis. A missing layer or a visual impression alone is not sufficient.

Every evidence ID must resolve to an evidence record in the same ledger. The report counts statuses but does not assign weights, rank hypotheses, combine sensor scores, or infer a cavity/metal/depth.

## Scientific basis

Urban SAR backscatter is affected by building orientation, street geometry, roof form and the viewing direction; double-bounce is not a universal or invariant urban signature. The multi-city polarimetric study by Delgado Blasco et al. includes Greater Cairo and discusses how urban structure changes the dominant scattering mechanism:
- Delgado Blasco, J. M. et al. (2020), *Effects on the Double Bounce Detection in Urban Areas Based on SAR Polarimetric Characteristics*, Remote Sensing 12(7), 1187. https://doi.org/10.3390/rs12071187

Urban SAR is side-looking, and building layover, shadow and double-bounce can create bright/dark patterns unrelated to buried targets:
- Washaya, P., Balz, T. & Mohamadi, B. (2018), *Coherence Change-Detection with Sentinel-1 for Natural and Anthropogenic Disaster Monitoring in Urban Areas*, Remote Sensing 10(7), 1026. https://doi.org/10.3390/rs10071026

Optical urban change detection is vulnerable to pseudo-change from image misregistration; atmospheric correction and co-registration are important parts of change analysis:
- Olteanu-Raimond, A.-M. et al. (2020), *Use of Automated Change Detection and VGI Sources for Identifying and Validating Urban Land Use Change*, Remote Sensing 12(7), 1186. https://doi.org/10.3390/rs12071186

These studies justify recording competing explanations and provenance. They do not provide validated cutoffs for this project's 10×10 m AOI or establish subsurface detection capability.

## Input shape

Attach `surface_confounders` to an evidence record:

```json
{
  "assessment_id": "audit-2026-001",
  "factors": {
    "building_geometry": {
      "status": "possible",
      "evidence_ids": ["urban-mask-2026"],
      "assessment_method": "Reviewed building-footprint overlay"
    },
    "surface_moisture_or_water": {
      "status": "not_assessed",
      "evidence_ids": []
    }
  }
}
```

The example is abbreviated for readability; all twelve factor keys are mandatory when an assessment is supplied.

## Current implementation boundary

The ledger validates the factor set, status semantics, provenance links and uniqueness of assessment IDs. It reports status counts. It does not automatically derive a status from raster values. That separation prevents a missing or low-quality layer from silently becoming evidence that a confounder is absent.
