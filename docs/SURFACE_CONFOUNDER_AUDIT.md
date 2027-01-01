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
- `ruled_out_with_evidence`: allowed only with primary `evidence_ids`, a non-empty `validation_evidence_ids` list, and a separately stated `independent_validation` basis. Validation IDs must resolve to different evidence records from the primary IDs. A missing layer or a visual impression alone is not sufficient.

Both primary and validation evidence IDs must resolve to evidence records in the same ledger. Distinct records/IDs establish traceability, not statistical independence; the validation source and method still require scientific scrutiny. The report counts statuses but does not assign weights, rank hypotheses, combine sensor scores, or infer a cavity/metal/depth.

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
      "status": "ruled_out_with_evidence",
      "evidence_ids": ["sar-primary-2026"],
      "validation_evidence_ids": ["independent-water-reference-2026"],
      "independent_validation": "Compared against a separately sourced, date-matched water/moisture reference using documented coverage and uncertainty."
    }
  }
}
```

The example is abbreviated for readability; all twelve factor keys are mandatory when an assessment is supplied.

## Current implementation boundary

The ledger validates the factor set, status semantics, primary and validation provenance links, disjoint primary/validation IDs, and uniqueness of assessment IDs. It reports status counts. It does not automatically derive a status from raster values. That separation prevents a missing or low-quality layer from silently becoming evidence that a confounder is absent.


## Validation evidence requirements

For every factor marked `ruled_out_with_evidence`:

1. `evidence_ids` identify the observation(s) used to assess the possible confounder.
2. `validation_evidence_ids` identify one or more different records in the same evidence ledger that independently check the exclusion.
3. The two ID lists must not overlap, and every ID must resolve to a ledger record.
4. `independent_validation` describes the actual reference, date/temporal match, method, coverage and known limitations. Do not use the word "independent" as a substitute for documenting the source.
5. Different IDs do not, by themselves, establish statistical independence. Shared sensors, acquisitions, processing chains or source dependencies must still be considered.

This is a traceability gate, not proof that the confounder is absent and not evidence of a subsurface target.
