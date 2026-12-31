# Prithvi-EO-2.0 contextual feature extraction

## Purpose and limits
The project uses `ibm-nasa-geospatial/Prithvi-EO-2.0-tiny-TL` only as a pretrained Earth-observation representation extractor. Its output is a contextual embedding, not a cavity classifier, underground detector, depth estimator, or calibrated probability. The model was pretrained on NASA HLS V2 at 30 m and its 224×224 input covers approximately 6.72 km × 6.72 km. A 1–10 m target, including a 100 m² target, is far below that input's spatial support and cannot be resolved by this model.

## Input contract
Exactly four unique, chronological HLS V2 S30 acquisitions are required. For each date, the manifest must supply six separate reflectance COGs in this order:
- B02: Blue
- B03: Green
- B04: Red
- B05: Red-edge 1
- B06: Red-edge 2
- B07: Red-edge 3

The model configuration's published normalization is:
- Mean: [1087, 1342, 1433, 2734, 1958, 1363]
- Standard deviation: [2248, 2179, 2178, 1850, 1242, 1049]

Only HLS V2 S30 is accepted because the official IBM/NASA Prithvi-EO-2.0-tiny-TL inference examples use S30 with B02–B07. These are blue, green, red and three red-edge channels. L30 is rejected rather than silently substituting its different B05–B07 spectral meanings.

Each acquisition must also provide its matching single-band Fmask QA COG. All reflectance and QA rasters must share the exact native 30 m grid, CRS, dimensions and transform. The preparation adapter does not resample. It crops the same 224×224 window around the supplied WGS84 centre for each date and writes a six-band stack plus a matching Fmask raster.

## HLS S30 scene discovery and asset access
The metadata discovery script queries NASA CMR-STAC collection `HLSS30.v2.0`. It requires a WGS84 bounding box covering the full 6.72 km context patch and a date range long enough to select one eligible acquisition from each of four equal temporal bins on the same HLS tile. This four-bin selection is a workflow heuristic for temporal coverage, not a scientific optimum. The granule bounding box must cover the full context bbox. Eligible scenes are ranked by scene-level cloud-cover metadata, but there is no hard cloud-cover cutoff; the pixel-level Fmask is evaluated later.

```bash
python scripts/discover-hls-s30.py \
  --bbox <west,south,east,north> \
  --start-date 2024-01-01 --end-date 2026-12-31 \
  --center-lat <latitude> --center-lon <longitude> \
  --output hls-s30-discovery.json \
  --manifest-output hls-s30-manifest.json
```

If four eligible scenes on one tile are found, the emitted manifest can be passed directly to the stack preparer:

```bash
python scripts/prepare-hls-prithvi-stack.py \
  --manifest hls-s30-manifest.json \
  --output-dir prithvi-inputs
```

The discovery stage only returns asset URLs; it does not download data. A missing asset, incomplete granule metadata, empty time bin or provider error is reported as an explicit non-ready state, not as proof that no HLS imagery exists. NASA CMR metadata search and HLS asset access are separate. LP DAAC protected COG assets require a free NASA Earthdata login. For authenticated remote COG window reads, the preparer accepts an `EARTHDATA_TOKEN` environment variable and passes it to GDAL without printing it. Do not put the token in the manifest, command line, logs or source code. If a token is not configured, use locally downloaded COG files or expect remote preparation to fail explicitly.

Official data access references:
- NASA CMR-STAC API: https://cmr.earthdata.nasa.gov/stac/
- NASA HLS V2 data products: https://hls.gsfc.nasa.gov/data-products/
- NASA Earthdata Login: https://urs.earthdata.nasa.gov/

## HLS V2 quality masking
The Fmask decoder masks the following bits:
- Bit 1: cloud
- Bit 2: adjacent to cloud or cloud shadow
- Bit 3: cloud shadow
- Bit 4: snow or ice
- Bit 5: water

Bit 0 is reserved in HLS V2. Bits 6–7 encode qualitative aerosol level (climatology, low, medium, high); these levels are reported, not treated as cloud flags. The HLS V2 cloud/shadow adjacency dilation is part of the upstream QA product. The extractor reports valid-pixel coverage, Fmask-masked fraction and aerosol histogram for every date. It refuses a date if valid coverage is below the configured 95% software input-quality floor. This floor is an engineering guard, not a universal scientific threshold.

Masked input pixels use the 0.0001 nodata placeholder used by the upstream Prithvi inference implementation. They are not converted into synthetic labels or used as evidence.

## Preparation and extraction
Prepare a JSON manifest with four scenes. Each scene contains `date`, `bands` (a map from the six band names to local COG paths) and `fmask` (the matching QA path).

Run the preparation adapter:

```bash
python scripts/prepare-hls-prithvi-stack.py \
  --manifest hls-s30-manifest.json \
  --center-lat 0.0 --center-lon 0.0 \
  --output-dir prithvi-inputs
```

Then pass the generated four stack files and four Fmask files to the extractor:

```bash
python scripts/extract-prithvi-features.py \
  --input-manifest prithvi-inputs/prithvi-input-manifest.json \
  --output-prefix prithvi-context
```

The extractor saves token and pooled embeddings in NPZ plus a JSON provenance report. The report records source dates, channel order, context footprint, QA coverage, aerosol classes, model identifier and known limitations.

## Model loader and temporal metadata
The extractor now explicitly requests the pretrained checkpoint with `pretrained=True`, fixes the four-frame input contract and enables the model's time/location encodings. Temporal coordinates use `[year, day_of_year - 1]`, as specified by TerraTorch (zero-based day index; leap-year day 366 maps to 365). The location tensor is ordered `[longitude, latitude]`.

A manual synthetic smoke test is provided to verify that the pretrained model can be instantiated and run through a forward pass. This smoke test does not validate geological utility or cavity detection.

## Research basis
- Ju et al. (2025), *The Harmonized Landsat and Sentinel-2 version 2.0 surface reflectance dataset*, Remote Sensing of Environment, DOI: 10.1016/j.rse.2025.114723. HLS V2 harmonizes Landsat L30 and Sentinel-2 S30 at 30 m and distributes spectral bands plus Fmask QA as separate products.
- Qiu et al. (2019), *Fmask 4.0: improved cloud and cloud shadow detection in Landsats 4–8 and Sentinel-2 imagery*, Remote Sensing of Environment, DOI: 10.1016/j.rse.2019.05.024. HLS V2 uses Fmask 4.7; its own product documentation defines the V2 QA bit layout.
- NASA HLS algorithms and data-products documentation: https://hls.gsfc.nasa.gov/algorithms/ and https://hls.gsfc.nasa.gov/data-products/.
- Szwarcman et al. (2026), *Prithvi-EO-2.0: A Versatile Multitemporal Foundation Model for Earth Observation Applications*, IEEE Transactions on Geoscience and Remote Sensing, DOI: 10.1109/TGRS.2025.3642610.\n- Prithvi-EO-2.0-tiny-TL model card, config and official S30 inference example: https://huggingface.co/ibm-nasa-geospatial/Prithvi-EO-2.0-tiny-TL.

## Manual GitHub Actions workflow
The repository includes a manual `Prithvi HLS Context` workflow. It accepts a WGS84 centre and date range, computes the 6.72 km search envelope, discovers HLS S30 scenes and stores the discovery report/manifest as an artifact. By default, `run_model=false`, so it performs metadata discovery only.

To prepare remote HLS COGs and run Prithvi, the repository must first have a free NASA Earthdata bearer token stored as the Actions secret `EARTHDATA_TOKEN`. Then select `run_model=true`. The workflow installs CPU PyTorch and TerraTorch, reads only the 224×224 COG windows with Fmask QA, runs the pretrained model and uploads the feature/report artifacts. The token is passed as an environment secret and is never printed or written into output files.

The workflow is manual only. It does not run on every push, does not use the phone's GPS automatically, does not deploy the website, and does not train or fine-tune the model. No real-site run has been triggered because no AOI centre has been selected.

## Current status
The HLS stack adapter, Fmask decoder and QA-gated feature extractor are implemented and covered by software tests. The pretrained loader and temporal metadata convention have been repaired. The synthetic pretrained-model smoke workflow is available but has not yet been executed. No HLS scene stack has yet been supplied, and no AOI-specific feature results exist. No training or fine-tuning is performed.


## Pretrained-model smoke test
A separate manual workflow, `.github/workflows/prithvi-model-smoke.yml`, downloads the public pretrained tiny-TL checkpoint and runs a CPU forward pass on a synthetic four-date tensor. It validates model construction, metadata inputs, output shape and finite embeddings without requiring an AOI, Earthdata token, or real imagery. It is manual because it downloads approximately 129 MB of model weights. The smoke test has not yet been executed; the model remains unverified on actual HLS observations.
