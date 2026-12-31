# Multi-sensor evidence and foundation-model readiness

## Sarah Parcak-inspired method, modern implementation

The platform uses indirect evidence and corroboration rather than claiming satellites directly see underground voids.

### Data layers
- Sentinel-2 L2A: multispectral surface reflectance and vegetation, moisture and bare-soil indices.
- Sentinel-1 IW GRD: VV/VH radar backscatter and temporal change.
- Landsat 8/9 L2: CDSE STAC catalogue discovery. This stage stores scene metadata only; it does not claim pixel-level Landsat fusion.
- Copernicus DEM GLO-90: regional terrain context at approximately 90 m native resolution. It cannot resolve a 10 x 10 m target.

### Terrain metrics
The DEM processor reports elevation distribution, slope and terrain roughness gradient where enough valid pixels exist. It flags insufficient sampling for small patches. Resampling does not create higher native resolution.

### Foundation models
- Prithvi-EO-2.0 tiny-TL is the lower-compute candidate. It was pretrained on HLS at 30 m with six optical bands. It may provide contextual representations, not small-target resolution or cavity probabilities.
- CROMA is a joint radar-optical candidate. Its reference implementation expects two SAR and twelve optical channels, with a default 120 x 120 patch. It is contextual only; preprocessing and checkpoint terms still require review.
- No inference, fine-tuning or training is claimed. Model use is gated on harmonized inputs, GPU availability, checkpoint verification and independently verified reference data.

### Evidence policy
1. Preserve source identity and acquisition period for each sensor.
2. Keep optical, SAR, terrain and catalogue evidence separate before fusion.
3. Do not double-count correlated indices as independent evidence.
4. Require spatially independent positive and negative references.
5. Split train/validation/test by geography, not random neighboring pixels.
6. Publish calibrated probabilities only after external evaluation.
7. No underground depth estimate until independent depth measurements support geographically held-out calibration.

## Known limitations
- Copernicus DEM GLO-90 is regional context only.
- Landsat catalogue discovery does not download or process Landsat pixels.
- Sentinel-2 cloud/shadow QA remains a required engineering stage.
- No current layer directly detects underground cavities.
