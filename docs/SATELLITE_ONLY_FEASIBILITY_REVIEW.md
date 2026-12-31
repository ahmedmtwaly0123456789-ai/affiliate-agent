# Satellite-only feasibility review: 100 m² targets and a 25 m depth objective

Review date: 2026-12-31
Project: Satellite Intelligence Research
Scope: Spaceborne Earth-observation data only. No ground instruments, geophysical surveys, drilling, or field measurements are part of the system.

## Executive finding

The required capability — reliably detecting a cavity of 100 m² or less at about 25 m depth using satellites alone — has not been demonstrated by the literature reviewed. The correct starting point is therefore an observability experiment, not a cavity classifier.

The most important spaceborne radar opportunity is now ESA's BIOMASS P-band mission (about 70 cm wavelength), alongside NISAR L-band (24 cm) and historical ALOS/PALSAR data. BIOMASS is particularly relevant because ESA states that its P-band radar can penetrate dry sand by as much as about 5 m and that its data can support mapping subsurface geological features in deserts. However, BIOMASS standard products are much coarser than our target: the mission is designed primarily for forest biomass, and commonly delivered products are around 50 m (some product scales around 200 m). It cannot spatially resolve a 100 m² cavity footprint. It is useful for regional geological context and testing whether subsurface desert signatures exist, not as a direct small-cavity detector.

NISAR offers much finer spatial sampling (mode-dependent 3–10 m) and repeat-pass L-band measurements. A 10 m × 10 m target remains close to the sensor's sampling limit, and its 24 cm wavelength does not imply 25 m soil penetration. The target depth and target footprint are separate constraints: a sensor may have adequate map resolution yet receive no measurable signal from a deep target.

## 1. Published evidence and what it really establishes

### 1.1 Western Desert, Egypt — ALOS/PALSAR L-band

Gaber et al. (2013) reported a geometrically distinctive buried feature in the Western Desert using ALOS/PALSAR L-band polarimetric radar. The enclosing feature was approximately 500 m² and contained an internal circular feature of approximately 53 m². The setting was flat and covered by dry, homogeneous sand and gravel. Optical imagery, DEM context, field investigation, and 28 GPR profiles were used by the researchers to investigate and validate the interpretation. The GPR profiles showed subsurface responses around 1.5 m depth.

What this supports: L-band satellite radar may reveal selected buried or near-surface expressions in unusually favourable arid environments.

What it does not support: It does not demonstrate a 100 m² cavity at 25 m depth. The paper explicitly notes that radar data alone cannot determine whether an apparent feature is at the surface or beneath it. Ground radar validation in the paper is evidence about that study, not a component of our satellite-only system.

Reference: https://doi.org/10.1016/j.jas.2012.12.019

### 1.2 Eastern Sahara and dry-sand penetration

Historical SIR-A/SIR-B and later orbital radar studies mapped palaeochannels and geological structures beneath very dry, homogeneous sand. Some historical estimates discuss several metres of penetration under exceptional conditions. These results concern broad geological structures and favourable desert cover; they do not establish 25 m penetration or small isolated cavity detection.

Reference: https://ntrs.nasa.gov/citations/19830032131

### 1.3 L-band penetration depends strongly on the medium

Published estimates for L-band vary substantially with soil type, water content, dielectric loss, grain size, layering, and roughness. A 2017 desert InSAR study reports an L-band skin-depth estimate of roughly 1.5–2 m for samples from the Selima Sand Sheet. A 2022 dielectric-model comparison for NISAR L-band reports modelled penetration ranging from 0 to 25 cm across the soil conditions it examined. These are not universal constants; they show why every proposed AOI needs a material/condition uncertainty envelope.

References:
- https://www.mdpi.com/2072-4292/9/6/638
- https://www.mdpi.com/2673-7086/2/4/45

### 1.4 ESA BIOMASS — P-band, the longest-wave orbital SAR opportunity

ESA's BIOMASS satellite carries the first P-band SAR flown in space, with a wavelength of about 70 cm. ESA states that the signal can penetrate dry sand by as much as about 5 m and that BIOMASS data will be used to study subsurface geological features in deserts, including ancient riverbeds and lakes.

This is the strongest new mission lead for the subsurface-desert part of our research. But there is a decisive scale limitation: BIOMASS is a forest-biomass mission, with standard ground products at tens of metres (commonly around 50 m and some products around 200 m). A 100 m² target is far below the area of one standard product cell. BIOMASS therefore belongs in the regional subsurface-context workstream, not the final small-target detection stage.

References:
- https://www.esa.int/articles/about-us/directorates/earth-observation-programmes/futureeo/biomass/biomass-beyond-forests
- https://www.esa.int/articles/about-us/directorates/earth-observation-programmes/futureeo/biomass/esa-s-biomass-goes-live-with-data-now-open-to-all
- https://step.esa.int/main/doc/list-of-supported-satellite-products-and-formats-v2/

### 1.5 NISAR — L-band high-resolution time series

NASA reports that NISAR's L-band instrument operates at 24 cm wavelength and provides mode-dependent spatial resolution of approximately 3–10 m. It supports calibrated amplitude, complex SAR, interferometric, coherence, and displacement products where acquisition/product conditions permit. Validated L-band products are publicly available through NASA/ASF for acquisitions beginning in October 2026.

A 100 m² square (10 m × 10 m) may occupy only a small number of effective resolution cells in the finest NISAR modes. Pixel spacing is not the same as independent spatial resolution. NISAR is the leading candidate for small-area surface-expression and temporal-change experiments, not proof of deep penetration.

References:
- https://science.nasa.gov/mission/nisar/about-the-satellite/
- https://science.nasa.gov/mission/nisar/mission-overview/
- https://nisar-docs.asf.alaska.edu/nisar-intro/

### 1.6 Satellite InSAR and sinkhole precursors

Multi-temporal InSAR can detect surface deformation in suitable conditions. It is an indirect indicator only. Small collapse features may be missed because their signal occupies too few pixels, coherence is lost, or no measurable surface precursor exists. It cannot measure cavity depth.

Reference: https://doi.org/10.3390/rs10101506

## 2. Sensor suitability for the project

| Satellite/product | Role in this research | Limitation for ≤100 m² at ~25 m depth |
|---|---|---|
| BIOMASS P-band | Regional subsurface desert geology; long-wavelength polarimetric context | Up to ~5 m dry-sand penetration stated by ESA; standard product scale tens to hundreds of metres; cannot resolve 100 m² |
| NISAR L-band | Priority small-area SAR, polarimetry, repeat-pass coherence and surface deformation | 3–10 m mode-dependent resolution; few effective cells over 100 m²; no demonstrated 25 m soil penetration |
| ALOS/PALSAR L-band | Historical comparison with published Egyptian and Saharan studies | Selected high-resolution products may be access-limited; reported examples are not 25 m cavity tests |
| Sentinel-1 C-band | Long time series, backscatter changes, InSAR surface-deformation context | Effective resolution coarser than 10 m pixel spacing; weak subsurface penetration relative to longer wavelengths |
| Sentinel-2 | Surface reflectance, bare-soil, vegetation and moisture indicators | 10 m bands: a 100 m² square is about one pixel |
| Landsat 8/9 thermal and optical | Long-term surface thermal/optical context | Thermal spatial support is far larger than the target |
| Space-derived DEMs | Regional terrain morphology, drainage and depression context | Global DEMs cannot resolve internal geometry of a 100 m² underground target |

Store native resolution, pixel spacing, acquisition mode, incidence angle, polarization, processing level, geolocation error, product scale, and resampling history separately. Resampling must never be described as improved native resolution.

## 3. The 25 m question: first-principles test

Radar penetration is not determined by wavelength alone. It depends on dielectric permittivity, conductivity/loss, water content, clay, grain size, layering, roughness, incidence angle, polarization, and the geometry/contrast of the buried interface.

The first physics-informed experiment must evaluate at least:
- Dry, homogeneous fine sand.
- Dry sand with gravel or layered horizons.
- Partly moist sand.
- Clay-rich or wet overburden.
- Fractured/heterogeneous rock.
- Unknown material properties.

For each material class, evaluate cavity depths of 1, 2, 5, 10, 15, 20, and 25 m, and multiple target footprints around and below 100 m². Estimate two-way attenuation and the expected perturbation in the satellite-observable return. Then apply the actual sensor bandwidth, incidence geometry, polarization, effective resolution, speckle, radiometric noise, geolocation uncertainty, and spatial mixing.

Include no-cavity controls and competing explanations such as buried channels, lithological boundaries, moisture contrasts, dunes, vegetation, irrigation, groundwater withdrawal, mining, construction, and atmospheric artefacts.

If the target-induced signal is below the noise/uncertainty floor, classify that scenario as not observable under the stated assumptions. Machine learning cannot reconstruct information absent from the measurements.

## 4. Synthetic data — legitimate use

Synthetic data are appropriate for software tests, sensitivity analysis, and controlled hypothesis tests. They are not measured satellite observations and cannot establish real-world detection accuracy.

The benchmark must contain:
1. Layered-medium scenario generator with cavity size/shape/depth, roof thickness, dielectric properties, conductivity, moisture, and roughness.
2. Documented propagation/scattering calculations with uncertainty ranges.
3. Satellite observation simulator using real sensor parameters and effective spatial resolution.
4. Negative controls with no cavity and confounding surface/subsurface structures.
5. Surface-expression cases both with and without detectable precursors.

Every record must carry data_origin=synthetic, model version, random seed, parameter manifest, and assumptions. Real observations must carry product IDs, acquisition time, processing level, native resolution, and quality flags. Never silently combine synthetic and real labels.

## 5. Machine-learning policy

- Do not train a cavity detector on synthetic-only data and report synthetic test accuracy as real-world performance.
- First establish physical observability and signal separability.
- Use pretrained Earth-observation models for generic surface representations only until task-specific labels and independent evaluation exist.
- Split train/validation/test geographically to prevent leakage across neighbouring pixels and repeat acquisitions.
- Report false-positive rate, precision, recall, calibration, uncertainty, and performance by sensor and environment.
- Do not estimate depth without independent, geographically held-out depth labels.
- Always allow "insufficient evidence" and "not observable with available satellite data."

## 6. The actual starting point — research work packages

1. **Mission/data audit:** verify BIOMASS and NISAR coverage, product levels, access terms, acquisition geometry, native resolution, and actual data availability for candidate desert regions.
2. **Observability calculator:** for every product, compute target-to-resolution-cell support, expected mixing, and whether a 100 m² footprint is spatially resolvable.
3. **Radar physics feasibility:** implement and independently test layered dielectric attenuation and scattering sensitivity. Compare model outputs with published laboratory/desert parameter ranges; do not claim 25 m detection.
4. **P-band desert benchmark:** analyse BIOMASS scenes over known broad palaeochannel/desert features to characterize real P-band subsurface signatures at its native product scale.
5. **L-band small-area benchmark:** evaluate NISAR and available ALOS/PALSAR scenes for surface expressions and any repeatable small-scale signatures.
6. **Satellite-only fusion:** combine radar, optical, thermal, and terrain indicators with explicit provenance and dependence controls.
7. **Synthetic dataset:** generate scenarios only after the forward model is documented and unit-tested; keep synthetic and real datasets separate.
8. **Independent validation:** no performance claims until there are independently documented satellite scenes and reliable reference labels. A research result may be negative.

No AOI is selected yet. Do not invent a site or download a real AOI until the user selects a location or explicitly consents to phone GPS.

## 7. Current verdict

| Requirement | Evidence-based status |
|---|---|
| Satellite-only research platform | Feasible |
| Define a study area ≤100 m² | Feasible geometrically |
| Resolve a 100 m² target with BIOMASS standard products | Not feasible at standard product scale |
| Screen a 100 m² area with finest NISAR modes | Marginal; measure actual effective resolution and geolocation uncertainty |
| Detect selected buried features beneath very dry sand | Demonstrated in selected cases, generally shallow/few-metre and often broad features |
| Detect a 100 m² cavity at 25 m depth from satellites alone | Not demonstrated; major open research question |
| Measure true cavity depth from satellite imagery alone | Not established |
| Build a reproducible scientific test of this hypothesis | Feasible |

**Research starting conclusion:** Begin with BIOMASS P-band for regional dry-desert subsurface signatures and NISAR L-band for finer spatial/temporal analysis. Neither currently proves the 100 m² / 25 m requirement. The first deliverable must be a reproducible sensor-observability and physical-sensitivity report, not a map claiming to detect cavities.
