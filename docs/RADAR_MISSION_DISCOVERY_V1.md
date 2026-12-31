# NISAR and BIOMASS metadata discovery v1

## Purpose
Discover satellite scene footprints for a user-approved AOI and date range. This is a catalogue metadata query only. The tool does not download radar rasters, process SAR data, or infer subsurface targets.

## Providers
- NISAR L-band: ASF Search API, querying VALIDATED GCOV and GSLC products. ASF documents NISAR as a supported dataset and these processing levels as searchable product types. Download/streaming requires a free NASA Earthdata Login; metadata search is separate from raster download.
- ESA BIOMASS P-band: ESA MAAP STAC API, collection `BiomassLevel1b`. The catalogue may require an access token depending on collection authorization. Set `BIOMASS_MAAP_TOKEN` only as a protected CI secret if the account workflow requires it; never commit the token.

## Usage
```bash
python scripts/discover-radar-missions.py \
  --bbox 30.0,25.0,30.1,25.1 \
  --start-date 2026-01-01 \
  --end-date 2026-12-31 \
  --output radar-mission-catalog.json
```
The example bbox is illustrative only. Do not run a real search until the user selects an AOI or explicitly approves phone GPS.

## Product selection
- NISAR GCOV: geocoded covariance product for calibrated backscatter/covariance analysis.
- NISAR GSLC: geocoded single-look complex product for phase-sensitive analyses where product geometry and quality support it.
- BIOMASS Level 1B: detected ground multi-look product. Product type and availability vary; retain the exact item metadata and inspect the product guide.

## Output and safeguards
The output records scene IDs, dates, geometry footprints, asset/metadata links, provider errors, and explicitly leaves native resolution unknown until read from the product metadata. It never downloads raster data. Catalogue coverage does not establish effective target resolution, subsurface penetration, cavity detection, or depth.

## Access notes
NISAR data search and product discovery are documented by ASF. Actual data download or streaming requires Earthdata Login. ESA MAAP publishes STAC item search at `https://catalog.maap.eo.esa.int/catalogue/search`; BIOMASS product access is governed by ESA terms and may be token protected.
