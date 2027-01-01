# HyP3 InSAR provenance integration

The multimodal adapter accepts optional completed HyP3 result summaries through
`--insar-results PATH` (repeatable). The expected JSON is the output of
`scripts/fetch-hyp3-insar-results.py` with:

- `method_version = hyp3-insar-results-v1`
- `status = downloaded_and_summarized`
- `download_performed = true`
- a non-empty `job_id`
- `product_summary.rasters` as an array

Pending, failed, expired, or merely planned jobs are rejected by the adapter.
No job is submitted and no download is initiated by this integration.

The product inventory is stored separately in
`multimodal-evidence-ledger.json` under `insar_processing_products`.
It is explicitly assigned zero evidence votes. Raster filenames are not used
to infer LOS displacement, coherence is not treated as deformation, job IDs
are not used to invent acquisition timestamps, and pixel spacing is never
substituted for effective resolution. The inventory does not contribute to
`evidence_family_count`, cross-sensor comparisons, cavity probability, or
depth estimates.

The current workflow passes `hyp3-insar-results.json` only if a preceding
step or trusted workflow input has placed that completed result file in the
workspace. The normal workflow still only plans HyP3 jobs and does not submit
or download them. Consequently, the default run records no InSAR product
inventory. Any future automated fetch must remain behind explicit user
acknowledgement and the existing download confirmation/token requirements.

A product inventory is processing provenance, not a scientific deformation
measurement. A future LOS-displacement observation requires a separately
reviewed, physically correct phase-to-displacement conversion, acquisition
metadata, sign/reference convention, quality masks, uncertainty, co-registration
and independent validation before it can enter the evidence observation list.
