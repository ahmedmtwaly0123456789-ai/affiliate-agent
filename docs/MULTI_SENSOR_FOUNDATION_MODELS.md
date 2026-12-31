# Multi-sensor evidence and foundation-model readiness

## Method
The platform uses indirect surface evidence across optical, radar, terrain and time. Satellite data do not directly image underground cavities.

## Data layers
- Sentinel-2 L2A: surface indices with SCL cloud/shadow masking where available.
- Sentinel-1 IW GRD: VV/VH backscatter and temporal change.
- Landsat 8/9: catalogue discovery only; no pixel-level fusion.
- Copernicus DEM GLO-90: regional terrain context at approximately 90 m native resolution; not suitable for resolving a 10 x 10 m target.

## Prithvi-EO-2.0 tiny-TL
- Official model: https://huggingface.co/ibm-nasa-geospatial/Prithvi-EO-2.0-tiny-TL (Apache-2.0 model card).
- Pretrained on NASA HLS V2 at 30 m with six bands: Blue, Green, Red, Narrow NIR, SWIR 1, SWIR 2.
- Implemented in \`scripts/extract-prithvi-features.py\`. Requires four chronological aligned HLS V2 GeoTIFFs, six bands B02/B03/B04/B05/B06/B07, native 30 m pixels, checkpoint-compatible scaled reflectance and a full 224 x 224 context window.
- 224 x 224 at 30 m covers approximately 6.72 km x 6.72 km. This is contextual only; a 100 m2 target is far below its spatial support.
- Output is token embeddings and a pooled contextual vector. There is no cavity classifier, cavity probability or depth output.
- Sentinel-2 L2A is not silently substituted for HLS; spectral bands, scale and processing differ.

## CROMA
- Joint Sentinel-1/Sentinel-2 candidate; reference input expects two SAR channels and twelve optical channels with a default 120 x 120 patch.
- Checkpoint terms and exact preprocessing must be verified before inference. No CROMA inference is enabled.

## Evidence policy
1. Preserve sensor identity, acquisition time, native resolution, CRS, scale and no-data handling.
2. Keep optical, SAR, terrain and model features separate before fusion.
3. Do not double-count correlated indices as independent evidence.
4. Require geographically independent positive and negative reference sites.
5. Split train/validation/test by geography, not random neighboring pixels.
6. Publish calibrated probabilities only after external geographic holdout evaluation.
7. No underground depth estimate until independent depth measurements support geographically held-out calibration.

## Current execution status
- Prithvi feature extraction code is implemented but has not been run on real HLS scenes.
- This pipeline has not downloaded HLS scenes; four matching HLS files are required.
- TerraTorch and PyTorch are optional and are not installed in standard CI.
- No foundation-model output is stored as a validated Neon observation.

## Known limitations
- DEM GLO-90 is regional context only.
- Landsat discovery does not download or process pixels.
- Current small Sentinel AOI does not satisfy Prithvi's 224 x 224 native HLS context.
- No current layer directly detects cavities or measures depth.
