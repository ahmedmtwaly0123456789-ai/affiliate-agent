# Scientific Audit — Phase 3: Spatial Sampling, Temporal Dependence and Robust Contrasts

## Audit status

This phase audits statistical and sampling rules in existing code. It does not modify production code or thresholds. A threshold is not scientifically validated merely because it is conservative or because a similar number appears in another study.

## 1. Target-scale sampling rule

### Repository trace

`scripts/satellite-evidence-gate.py` computes a square-equivalent target side as `sqrt(area)`, then sets `heuristic_native_resolution_limit_m = side / 3`. It correctly distinguishes pixel spacing from native effective resolution and states that passing this screen does not prove subsurface sensitivity.

### Finding

**Status: `engineering_heuristic_unvalidated`.**

The audit has not identified a primary remote-sensing source that establishes a universal requirement of three native resolution elements across the target as a physical detectability law. The rule can be used only as a conservative engineering screen if clearly labelled as a project heuristic. It must not be called a Nyquist criterion, a validated detection limit, or proof that a target is observable. Spatial resolution, sampling interval, point-spread function, contrast, signal-to-noise ratio, target orientation, mixed pixels and processing all affect detectability.

A target that fails the rule is not observable at the required scale under this screen. A target that passes is not thereby detectable, and certainly not detectable underground.

## 2. Robust target-versus-context contrast

### Repository trace

- `scripts/analyze-optical-raster.py`, `compare_target_to_context`: calculates target median, context median, context MAD, and:
  `(target_median - context_median) / (1.4826 * context_MAD)`.
- `scripts/analyze-sar-raster.py`, `compare`: uses the same standardized median contrast.
- `scripts/temporal-evidence-quality.py`: counts periods whose contrast is at least +2.0 or at most -2.0, requiring recurrence in at least three periods by default.

### Source interpretation

The scaling constant 1.4826 is the reciprocal of 0.6745 used in the modified Z-score definition. NIST's Engineering Statistics Handbook describes the modified Z-score based on median absolute deviation and reports the Iglewicz-Hoaglin recommendation that absolute modified Z-scores greater than 3.5 be flagged as potential outliers.

Sources:
- NIST/SEMATECH e-Handbook of Statistical Methods, “Detection of Outliers”: https://www.itl.nist.gov/div898/handbook/eda/section3/eda35h.htm
- NIST Internal Report 8526 (2024), discussion of modified Z-scores and MAD: https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=957454

### Finding

**Status: `supported_within_scope` for the robust scaling formula as a descriptive standardized contrast; `engineering_heuristic_unvalidated` for interpreting it as an anomaly or recurrence threshold.**

The code's statistic is not exactly the classical single-observation modified Z-score: it compares the median of a target subset with the median/MAD of a context subset. The NIST 3.5 recommendation concerns potential outlier flagging and cannot simply be transplanted as a validated cutoff for this target-versus-context statistic. Likewise, the project's 2.0 cutoff is not supported by the cited NIST guidance as a detection threshold or significance level.

The value is a robust contrast score, not a p-value, confidence level, probability, or evidence of an underground object. The context distribution may be non-normal, spatially heterogeneous, or contain the target itself if the context bounding box includes the target. The latter means the baseline is not fully independent of the target; the effect is likely small when the context is much larger, but must be quantified and disclosed.

Required before inferential interpretation:
1. Document whether context samples exclude the target footprint; if not, quantify target contamination of the reference distribution.
2. Test sensitivity to context size, land-cover stratification, masks, and outliers.
3. Evaluate empirical false-positive rates on independently labelled negative sites and sensitivity on independent positive sites.
4. Keep thresholds as exploratory until geographically held-out calibration establishes operating characteristics.
5. Do not convert a robust contrast into cavity probability or depth.

## 3. Temporal recurrence and independence

### Repository trace

- `scripts/run-temporal-aoi.py` creates one least-cloud Sentinel-2 composite and one Sentinel-1 period product per interval; default workflow intervals are quarterly and require at least four periods.
- `scripts/temporal-evidence-quality.py` defaults to at least four periods, at least three recurrent periods, and absolute robust contrast threshold 2.0.
- `validate_period_independence` rejects duplicate IDs, duplicate date ranges, overlapping date intervals and non-chronological input.

### Source interpretation

Non-overlapping date windows prevent literal date-range duplication but do not establish statistical independence. Environmental variables, land cover, soil moisture, seasonal vegetation, construction activity and radar scattering can remain temporally autocorrelated across non-overlapping windows. A peer-reviewed remote-sensing methods study on spatiotemporal trend inference explains that methods that fail to account for temporal autocorrelation can give misleading inference; spatial autocorrelation is also a major issue for pixel-based inference.

Sources:
- “Statistical inference for trends in spatiotemporal data,” Remote Sensing of Environment (2021): https://www.sciencedirect.com/science/article/pii/S0034425721003989
- Alegría, A. (2023), “Effective sample size for georeferenced and temporally evolving data,” Spatial Statistics, DOI: https://doi.org/10.1016/j.spasta.2022.100721
- “Validation practices for satellite soil moisture retrievals: What are (the) errors?” Remote Sensing of Environment (2020), discussion of autocorrelation-adjusted effective sample size: https://www.sciencedirect.com/science/article/pii/S0034425720301760

### Finding

**Status: `supported_within_scope` for rejecting overlapping/duplicate intervals; `engineering_heuristic_unvalidated` for four periods, three recurrent periods, and the assumption that non-overlap implies independence.**

The current code does not calculate temporal autocorrelation, effective sample size, seasonal adjustment, or an uncertainty interval for recurrence. The recurrence count is a deterministic consistency screen over period-level standardized contrasts. It is not a statistical test of persistence and does not establish that observations are independent.

A quarterly composite is also not a dense time series: it compresses each period into one selected/composited product and can conceal within-period changes. Four quarterly observations may span only one annual seasonal cycle, which is inadequate to separate recurrence from seasonal effects in many settings.

Required before inferential use:
1. Add temporal autocorrelation diagnostics where enough periods exist; with very short series, explicitly state that autocorrelation cannot be estimated reliably.
2. Separate seasonal recurrence from persistent anomaly using multiple annual cycles where data permit.
3. Estimate or conservatively bound effective sample size; do not count all periods as independent by default.
4. Establish minimum period count and recurrence thresholds using independent labelled sites and pre-registered validation criteria.
5. Preserve current non-overlap checks, but rename their meaning to interval integrity rather than statistical independence.

## 4. SAR coherence threshold

### Repository trace

`scripts/urban_sar_quality_masks.py` uses a default coherence threshold of 0.35 when a co-registered coherence raster is supplied.

### Source interpretation

InSAR literature reports a range of pragmatic coherence thresholds and explicitly notes that there is no universal threshold. Threshold selection depends on application, sensor, acquisition count, processing method, land cover, temporal/perpendicular baselines, noise, and the need to maintain connected phase regions for unwrapping. Some multi-temporal PS workflows use thresholds substantially higher than 0.35; these are not directly interchangeable with a single-pair coherence mask.

Sources:
- “Retrieval of digital elevation models from Sentinel-1 radar data — Open applications, techniques, and limitations” (2021 review): https://www.researchgate.net/publication/351713323_Retrieval_of_digital_elevation_models_from_Sentinel-1_radar_data_-_Open_applications_techniques_and_limitations
- “Multi-temporal InSAR for transport infrastructure monitoring: recent trends and challenges” (2021 review): https://www.sciencedirect.com/org/science/article/pii/S1478463721000036
- Jefferies et al. (2024), “Application of Sentinel-1 InSAR to monitor tailings dams and predict geotechnical instability: practical considerations based on case study insights”: https://link.springer.com/article/10.1007/s10064-024-03680-3

### Finding

**Status: `engineering_heuristic_unvalidated` as a universal threshold; `supported_but_not_transferable` as one possible configurable mask value in a specific processing context.**

A 0.35 cutoff may be a defensible exploratory filter for some interferograms, but the literature does not establish it as universally valid for this project's urban context or for all coherence product types. The current mask should remain explicitly exploratory and must not be described as a verified InSAR measurement-quality boundary. A coherence mask does not establish stable ground, a valid deformation time series, or an underground feature.

## 5. Audit decisions

- Keep the spatial `side/3` rule labelled as an engineering heuristic only.
- Keep the robust contrast formula as descriptive screening, not a significance test.
- Keep the +2.0 contrast and 3-of-4 recurrence defaults unvalidated pending independent calibration.
- Keep interval non-overlap validation, but do not equate it with statistical independence.
- Keep coherence 0.35 configurable and exploratory; no universal acceptance claim.
- Do not infer cavity, metal, probability, or depth from any of these scores.

No production code or thresholds were modified in this phase.
