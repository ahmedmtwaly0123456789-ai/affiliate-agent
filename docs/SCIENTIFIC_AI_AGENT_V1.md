# Evidence-Grounded AI Analysis Agent V1

## Purpose

This is a research-only inference adapter. It retrieves references from the curated scientific RAG registry, passes their findings/methodology/limitations to a generative model, and returns an explicitly cited interpretation.

## Provider

- Vercel AI Gateway Chat Completions endpoint: `https://ai-gateway.vercel.sh/v1/chat/completions`.
- Model: `nvidia/nemotron-3.5-lightning-free`.
- Authentication: Vercel's per-request `x-vercel-oidc-token` header, sent as a bearer token. No long-lived provider API key is embedded in the repository.
- The selected model is listed as free on the current AI Gateway catalog. Free-tier limits apply.

## Safety and privacy gates

The inference endpoint is disabled unless `SATELLITE_AI_ENABLED=true` is set in the server environment. Each request must also:
1. include `allow_external_model_processing: true` (explicit consent for that request);
2. pass the existing server-side `ADMIN_SECRET` in `x-admin-secret`;
3. arrive with a Vercel OIDC token.

Coordinate pairs and labelled latitude/longitude values are redacted before constructing the provider prompt. Do not submit confidential, personal, or sensitive site information: the free NVIDIA model may retain prompts and outputs for model improvement. No raw GPS coordinates are intentionally sent to the provider.

## API

`POST /api/satellite/analysis/run`

Example body:
```json
{
  "question": "What indirect satellite evidence is relevant to this AOI?",
  "study_context": "Arid desert setting; 100 square metre target hypothesis.",
  "observation_summary": "Describe processed satellite observations without exact coordinates.",
  "limit": 8,
  "allow_external_model_processing": true
}
```

The request also requires `x-admin-secret`. The endpoint returns the model answer, retrieved references, retrieval counts, and a privacy/scientific-status notice. The secret must remain server-side and must never be exposed to browser JavaScript.

## Scientific limits

- RAG is retrieval context, not model-weight training.
- The model can interpret supplied satellite summaries; it does not independently process satellite rasters in this endpoint.
- It cannot confirm a cavity, measure cavity depth, or provide a calibrated cavity probability.
- Ground, airborne, UAV and laboratory studies remain context/validation references, not operational satellite inputs.
- Treat generated interpretations as hypotheses until independently tested.

## Required deployment configuration

Set `SATELLITE_AI_ENABLED=true` only after reviewing the privacy notice and endpoint access controls. `ADMIN_SECRET` and Vercel OIDC are required. No existing provider secrets are changed or deleted by this change.
