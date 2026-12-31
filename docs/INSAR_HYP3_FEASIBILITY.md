# Sentinel-1 SLC InSAR: HyP3 cloud-processing feasibility

## Decision

Use ASF HyP3 Basic as the preferred *optional cloud processor* for Sentinel-1 IW SLC pairs rather than installing GAMMA/ISCE2/MintPy on the user's local computer. The repository currently performs CDSE STAC pair discovery only. This stage adds a validated, non-submitting HyP3 job planner; it does not authenticate or submit jobs.

HyP3 is a processing service, not an additional satellite sensor. It can produce interferograms, coherence and optional line-of-sight (LOS) displacement maps from compatible Sentinel-1 SLC acquisitions. The output remains surface-deformation context.

## Why this is not a solution for the 1–10 m target

The official ASF product guide reports:
- Full-scene GAMMA InSAR: 40 m or 80 m pixel spacing.
- Burst-based ISCE2 InSAR: 20 m, 40 m or 80 m pixel spacing; at the finest 5x1 setting, the stated output resolution is 40 m.
- Full-scene 10x2 looks: 40 m pixel spacing and 80 m output resolution.
- Sentinel-1 IW repeat-pass InSAR measures line-of-sight surface displacement. It does not image underground cavities or measure their depth.

Therefore the current planner uses full-scene 10x2 as a conservative context product and reports a 1–10 m target as \`not_observable_at_target_scale\`. A smaller pixel spacing is not the same as effective spatial resolution. Resampling cannot restore lost spatial detail. This branch does not claim that HyP3 can detect the target.

Burst processing can reduce the area and output pixel spacing, but the published finest burst product still has 40 m resolution. It does not change the target-scale conclusion.

## Processing requirements and quality controls

A valid pair requires:
1. Sentinel-1 IW SLC products, not GRD amplitude products.
2. Identical orbit direction, relative orbit, beam mode, polarization and compatible viewing geometry.
3. A suitable perpendicular baseline and temporal baseline, verified from provider metadata rather than inferred from a date window alone.
4. Precise or restituted orbit information, overlapping bursts, TOPS co-registration and ESD.
5. Interferogram generation, coherence assessment, DEM topographic phase removal, filtering and phase unwrapping.
6. A documented phase reference point, water/layover/shadow masks and atmospheric/orbital error assessment.
7. For a time series, a redundant interferogram network and a MintPy/SBAS-style inversion with temporal coherence and uncertainty diagnostics.
8. Independent validation before reporting deformation accuracy.

The existing 6–48 day temporal-baseline interval in the CDSE catalogue discovery script is only an initial candidate filter. It does not establish a suitable perpendicular baseline or guarantee a valid interferogram.

## Cloud service constraints

ASF HyP3 Basic documentation currently states:
- 8,000 free processing credits per month.
- NASA Earthdata Login is required to submit jobs and access results.
- HyP3 jobs and their metadata are publicly visible to other HyP3 users.
- Most on-demand products expire after 14 days.
- Full-scene InSAR uses GAMMA; burst-based InSAR uses ISCE2.

These service limits can change. Check the live official documentation before any submission. Do not put coordinates, names, private notes or other sensitive AOI information into public job names.

## Implementation added in this stage

\`scripts/plan-hyp3-insar-jobs.py\`:
- Reads the existing Sentinel-1 SLC pair discovery report.
- Validates ESA IW SLC granule identifiers, pair chronology, relative orbit, orbit direction and co-polarization.
- Builds a HyP3 \`INSAR_GAMMA\` job request using 10x2 looks and requests LOS displacement, look vectors, incidence angle, wrapped phase and water masking.
- Limits the plan to at most 25 jobs (default 5).
- Explicitly reports target-scale observability and the product's pixel spacing/effective resolution.
- Always outputs \`submission_performed=false\`, \`authentication_performed=false\`, and \`credits_spent=0\`.

The planner itself never submits jobs. A separate step is now available in the manual GitHub Actions workflow, but it is disabled by default and can submit at most one pair. It requires all of the following: `submit_hyp3_jobs=true`, `acknowledge_public_jobs=true`, `acknowledge_context_only=true`, and a repository secret named `EARTHDATA_TOKEN`. The script also independently checks for explicit confirmation, refuses to submit a multi-job plan, and searches the user's existing HyP3 jobs for the deterministic pair name before submission to avoid duplicate credit use. It records returned job IDs only; it does not wait for completion or download products.

NASA Earthdata bearer tokens are valid for 60 days. They must be stored only as a GitHub Actions secret, never in workflow inputs, manifests, logs or source code. HyP3 job metadata is publicly visible and can reveal the Sentinel-1 scenes and study-area coverage. Do not submit a sensitive AOI. The current workflow does not check the remaining account credit balance before submission; HyP3 rejects jobs if the account lacks credits, and the account should be checked before enabling submission.

## Product retrieval and quality summary (new)
A separate manual `Fetch ASF HyP3 InSAR results` workflow accepts a HyP3 job ID. It is download-disabled by default and requires `confirm_download=true` plus the `EARTHDATA_TOKEN` GitHub Actions secret. The script:
- checks job status and expiration before downloading;
- refuses unsafe filenames and ZIP path traversal;
- extracts product archives safely;
- reads raster metadata only on projected metre-based grids;
- summarizes valid-pixel coverage, value ranges and means;
- for coherence rasters, reports the fraction below 0.1, which is the documented HyP3 default coherence mask threshold used for phase unwrapping. This is descriptive only, not a project-calibrated quality score;
- reads the effective output resolution from the HyP3 parameter metadata and marks the 1–10 m target as `not_observable_at_target_scale` when appropriate.

The workflow does not estimate cavity probability or depth, and does not interpret surface deformation as proof of a cavity. It summarizes the complete downloaded raster products; target-footprint-specific sampling and multi-pair time-series inversion are not yet implemented. Products must be retrieved before their provider retention window expires.

## Integration boundary

Current operational radar workflow:
- Sentinel-1 IW GRD VV/VH backscatter and temporal recurrence.
- Sentinel-1 IW SLC catalogue discovery and candidate-pair metadata.
- HyP3 job planning is operational; optional one-pair submission is implemented behind explicit workflow acknowledgements but has not been triggered. No interferograms or LOS displacement products have been acquired.

Not yet operational:
- HyP3 job submission and result retrieval.
- Coherence/LOS raster quality assessment.
- Multi-pair network construction and MintPy time-series inversion.
- Independent validation of surface deformation.

## Research and technical sources

- Hogenson et al. (2020), *Hybrid Pluggable Processing Pipeline (HyP3): A cloud-native infrastructure for generic processing of SAR data*. DOI: 10.5281/zenodo.4646138.
- Zhang, Fattahi & Amelung (2019), *Small baseline InSAR time series analysis: Unwrapping error correction and noise reduction*. DOI: 10.1016/j.cageo.2019.104331.
- Hrysiewicz, Wang & Holohan (2023), *EZ-InSAR: An easy-to-use open-source toolbox for mapping ground surface deformation using satellite interferometric synthetic aperture radar*. DOI: 10.1007/s12145-023-00973-1.
- ASF HyP3 product specifications: https://hyp3-docs.asf.alaska.edu/products/
- ASF Sentinel-1 InSAR product guide: https://hyp3-docs.asf.alaska.edu/guides/insar_product_guide/
- ASF HyP3 usage, credits, authentication and public visibility: https://hyp3-docs.asf.alaska.edu/using/
- ASF HyP3 SDK API: https://hyp3-docs.asf.alaska.edu/using/sdk/

The cited InSAR studies and software document surface deformation workflows. None validates satellite-only detection of a 1–10 m cavity at 20–25 m depth.
