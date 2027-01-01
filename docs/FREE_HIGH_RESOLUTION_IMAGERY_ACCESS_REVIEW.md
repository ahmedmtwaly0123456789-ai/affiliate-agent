# Free high-resolution imagery access review — 10 m × 10 m AOI

Audit date: 2027-01-01. Purpose: find no-cost imagery with genuinely native sampling fine enough to test at least nine valid native pixel centres inside the unchanged target. Discovery is not proof of AOI coverage, successful download, scientific suitability, or subsurface detection.

## Executive result

A promising free route has been identified, but no exact-AOI scene has yet been verified:

1. **Primary candidate: Satellogic free sample archive via SkyFi.** SkyFi/Satellogic publicly describe archive imagery at 99 cm native GSD and a separate free non-commercial sample allocation of up to 50 scenes. This is not SkyFi's ordinary Open Data catalogue: SkyFi's support FAQ says that ordinary Open Data currently consists of Sentinel-1 and Sentinel-2 only. The separate Satellogic sample's AOI coverage, dates, eligibility, product metadata, licence and downloadability remain unverified.
2. **Secondary candidate: Planet Education & Research Basic.** Free non-commercial research access by application for university-affiliated students/faculty/researchers with a university email; published allowance is 3,000 km²/month and PlanetScope is delayed 30 days. PlanetScope native GSD is about 3.7–4.2 m depending on generation/altitude; a delivered 3 m pixel grid is not 3 m native resolving power. Nine native centres in a 10 m square are only a favourable-grid possibility, not guaranteed.
3. **Historical candidate: Brown University U-2 Egypt archive.** Free research/educational use of high-resolution declassified 1959 aerial imagery. Coverage at the exact AOI is unconfirmed; it is historical context only, not a modern acquisition series.
4. **Conditional only: NASA CSDA.** Commercial data access is authorization- and EULA-controlled. Standard eligible groups include U.S.-government-funded researchers/partners. Browsing or having an Earthdata account does not grant download permission.

No exact-AOI downloadable free scene is confirmed. No new imagery was downloaded and no new sample was stored in Neon.

## 1. Satellogic 99 cm archive sample via SkyFi — best candidate

### Published evidence
- SkyFi's announcement describes Satellogic archive imagery at 99 cm resolution and a separate free sample dataset for non-commercial use, up to 50 scenes at no cost. The same announcement says the paid archive has a 5 km² minimum order.
- Satellogic's Mark-IV/Mark-V specifications state 99 cm native GSD for Mark-IV and 70 cm native GSD for Mark-V; SR products are 70 cm and 50 cm. The project must count native pixel centres, not treat SR/interpolated output cells as native.
- SkyFi's ordinary Open Data FAQ currently says its free Open Data catalogue contains Sentinel-1 and Sentinel-2. The Satellogic sample is a distinct offer and must be confirmed separately.

### Suitability
0.7–0.99 m native GSD can in principle provide many native pixel centres inside a 10 m square, so it is much more promising than Sentinel-2. However, native GSD is not positional accuracy. A provider/distributor technical specification reports approximately 10 m CE90 positional accuracy for some Satellogic products; this is comparable to the entire target width. Product-specific geolocation and co-registration therefore become a critical acceptance gate.

### Required gates before download/acceptance
1. Confirm a scene footprint actually intersects the private AOI. A 30-million-km² archive claim is not proof of coverage at this location.
2. Record acquisition time, sensor generation, native GSD, product level, bands, bit depth, calibration and orthorectification.
3. Preserve native grid transform and native pixel size. Do not count SR/interpolated output cells as native centres.
4. Verify product-specific geolocation accuracy and co-registration against independent stable control features. Do not assume sub-metre positioning from 1 m GSD. If registration uncertainty is comparable to the target width, the target-specific pixel count is not trustworthy.
5. Require at least nine valid native pixel centres inside the exact target polygon for every acquisition after cloud, shadow, nodata and radiometric QA. No resampling, enlargement or threshold relaxation.
6. Confirm the sample licence permits non-commercial thesis research, analysis, derived figures and storage in the private database. Preserve attribution and redistribution restrictions.
7. Only then download; record checksums, scene IDs, source URLs, licence evidence, calibration provenance and processing versions.

Links:
- https://skyfi.com/en/blog/skyfi-announces-integration-of-satellogic-archives
- https://skyfi.com/en/products/open-data
- https://satellogic.com/2024/03/20/newsat-mark-v-satellite-enhancements-overview/
- https://developers.satellogic.com/data/image-processing/image-processing.html
- https://skyfi.com/en/faqs

## 2. Planet Education & Research Basic — secondary candidate

Planet states that university-affiliated students, faculty and researchers may apply using a university email. Basic is free, with up to 3,000 km²/month of PlanetScope/RapidEye imagery; PlanetScope has a 30-day delay. The licence is non-commercial research. Approved users may publish derivative products for illustrative purposes with attribution, but may not sell Planet data or value-added products made from it.

PlanetScope native GSD varies approximately 3.7–4.2 m; some products are delivered on a 3 m grid. The output grid must not be misrepresented as native resolving power. A 10 m square might contain nine native centres only under favourable pixel alignment and quality masks. RapidEye (roughly 5–6 m class) is not expected to meet the gate reliably.

Eligibility depends on current affiliation with an accredited degree-granting university and institutional university email. Approval is not guaranteed and not all institutions may qualify. No application may be submitted using guessed affiliation details.

Links:
- https://www.planet.com/industries/education-and-research/
- https://support.planet.com/hc/en-us/articles/360016570538-Registering-for-the-Education-and-Research-Basic-program
- https://docs.planet.com/data/imagery/arps/techspec/v1-2-0/

## 3. Brown University U-2 Egypt archive — historical only

The Brown/University of Toronto project digitizes declassified U-2 photographs from 1959 covering parts of the Nile Delta and Nile Valley. The project page reports nearly 300 available images and ongoing georeferencing; use for research/education is free with attribution. Published mission narratives mention Qena, Luxor, Edfu and Aswan, but this does not establish coverage at the AOI. The spatial index must be checked. Even if covered, 1959 imagery cannot replace modern observations or establish current conditions/ground truth.

Links:
- https://u2egypt.brown.edu/
- https://u2egypt.brown.edu/kiosk/
- https://u2egypt.brown.edu/bdr/
- https://jasonur.scholars.harvard.edu/b8649-30-oct-1959
- Ur & Hammer (2018), Harvard Dataverse: https://doi.org/10.7910/DVN/VD74QX

## 4. NASA CSDA — conditional, not assumed open

NASA lists commercial providers including Planet and Satellogic. Access is governed by product-specific EULAs and authorization tiers. Standard eligible groups include U.S. government employees/contractors and U.S.-government-funded researchers/academic partners; other access depends on a specific Public or other applicable tier. An Earthdata Login or public browsing is not download authorization. Pursue only if the university/project has a qualifying funding relationship or NASA confirms and authorizes a Public-tier product.

Links:
- https://science.nasa.gov/earth-science/csda/faqs/
- https://science.nasa.gov/earth-science/csda/commercial-datasets/
- https://science.nasa.gov/earth-science/csda/vendor-planet/
- https://csdap.earthdata.nasa.gov/

## Non-qualifying alternatives

| Source | Why it does not solve the current requirement |
|---|---|
| SkyFi ordinary Open Data | Its support FAQ says free Open Data currently contains Sentinel-1/2, not the separate Satellogic sample. |
| Sentinel-2 | Native 10 m bands cannot provide nine distinct native pixel centres in the 10 m square. |
| PlanetScope 3 m delivered grid | Resampled spacing is not native resolving power; native GSD is about 3.7–4.2 m and grid alignment must be tested. |
| Google Earth / Esri basemap screenshots | Visual reconnaissance only unless original raster, licence, calibration and reproducible provenance are independently available. |
| U-2 / CORONA historical imagery | Historical context only; not modern repeat observations and exact coverage is unverified. |
| NASA CSDA without authorization | Commercial archive access is not open to every Earthdata account holder. |

## Acquisition protocol

Before download or database insertion, create a metadata-only discovery record confirming: exact AOI intersection; acquisition time and scene ID; native GSD separately from pixel spacing; sensor generation and product level; orthorectification/geolocation accuracy/registration; bands and radiometric calibration; cloud/shadow/nodata QA; licence; and estimated native pixel-centre count. After download, independently count valid native centres within the exact target polygon per acquisition.

A scene failing registration, calibration, QA or the nine-centre gate remains rejected evidence, not a learning sample. High-resolution optical imagery measures the surface; it does not directly image a void 20–25 m underground or establish depth.

## Programmatic free-archive discovery implementation

SkyFi's Platform API documents authenticated archive search at POST /archives using the X-Skyfi-Api-Key header. It supports AOI WKT, date range, provider, product type, openData filter and minimum overlap ratio. The repository now includes:
- scripts/discover-free-high-resolution-archives.py — builds the exact private target polygon from the AOI secret, sends that polygon to SkyFi's API for the requested catalogue search, searches only openData=true and SATELLOGIC, filters to reported GSD <=1.5 m and zero price, and writes a report without coordinates or footprints. The AOI is not printed in logs or stored in the report, but SkyFi necessarily receives it in the API request.
- .github/workflows/private-free-high-resolution-discovery.yml — manual workflow_dispatch only; it performs metadata search and uploads a short-retention report. It contains no archive-order, tasking or download call.
- tests/test_free_high_resolution_archive_discovery.py — checks coordinate sign handling, exact target geometry, and exclusion of paid/coarse/non-Satellogic results.

Required repository secret: SKYFI_API_KEY. API keys are available to free SkyFi accounts. The user must create a free SkyFi account and add the key as a GitHub Actions secret; never paste it into chat or source code. Then run the manual workflow. This openData=true API search may still not expose the separately announced 50-scene sample entitlement. If no free archive appears, the next action is to request the announced non-commercial sample access from SkyFi, not to place a paid order.

## Current status and next operation

Status: public_Satellogic_free_sample_offer_confirmed; exact_AOI_search_returned_zero_candidates; sample_entitlement_access_unresolved.

The user added the private GitHub Actions secret `SKYFI_API_KEY`. Manual discovery run `53197651445` completed successfully on 2027-01-01:
- Both private credential-presence checks passed.
- SkyFi API request completed without authentication or HTTP errors.
- `catalogue_item_count=0` and `free_suitable_candidate_count=0` for the exact target query.
- No image download, order, tasking, or Neon insertion occurred.
- The report artifact is `free-high-resolution-archive-discovery-53197651445` (7-day retention).

This result only establishes that the current API query returned no records. It does not establish that the separate Satellogic Free Sample Data offer is unavailable. SkyFi's current Open Data product page explicitly lists Satellogic Free Sample Data at roughly 1 m over more than 30 million km² and links to an Explore Satellogic experience. This is distinct from treating all results as ordinary Sentinel Open Data. The official page and sample-access links must be checked in an authenticated SkyFi session; the public web crawler cannot inspect the app's dynamic, account-specific results.

Next operation:
1. In SkyFi, open the official Satellogic exploration entry from https://skyfi.com/en/products/open-data (the "Explore Satellogic" link), search the study location, and inspect whether free sample scenes are listed. Do not add anything to a cart or submit an order.
2. If no eligible scene appears, ask SkyFi support to clarify how the separately advertised non-commercial sample allocation (up to 50 scenes) is claimed, whether the Egypt study area is covered, and whether a research/academic use licence permits thesis analysis and private database storage. The official contact form is https://skyfi.com/en/contact; API support documentation also lists api@skyfi.com.
3. Record support response, eligibility, scene IDs, footprints, acquisition dates, native GSD, product level, calibration, geolocation accuracy, co-registration, and licence before any download.
4. Keep the exact AOI and nine-valid-native-pixel-centres gate unchanged. Do not buy imagery, place an archive order, or request paid tasking without a separate explicit user decision.

SkyFi's current product page: https://skyfi.com/en/products/open-data. The public page states that Satellogic Free Sample Data is approximately 1 m and spans more than 30 million km², and provides an Explore Satellogic link. This is a provider/platform claim, not proof of scene coverage at the private AOI or proof of positional accuracy.
