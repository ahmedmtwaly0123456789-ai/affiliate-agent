# Satellite-only feasibility review: 100 m² targets and a 25 m depth objective

Review date: 2026-12-31  
Project: Satellite Intelligence Research  
Scope: Spaceborne Earth observation only. No ground instruments, geophysical surveys, drilling, or field measurements are part of the system.

## Executive finding

The research objective is scientifically ambitious and currently unproven. The literature supports three narrower capabilities:

1. Spaceborne radar can, under exceptional arid conditions, reveal some buried geomorphic or archaeological structures beneath dry, homogeneous sand.
2. Satellite optical, SAR-interferometric, thermal, and terrain products can reveal surface expressions or precursors associated with some sinkholes and subsidence processes.
3. Newer L-band missions, especially NISAR, provide more useful spatial sampling and longer-wavelength radar data than Sentinel-1 C-band for a carefully designed research experiment.

The literature reviewed here does not establish that an orbital satellite can reliably detect an isolated cavity with a footprint of 100 m² at 25 m depth. A 25 m depth must therefore remain a hypothesis and research target, not a promised capability. The project should test whether any satellite-observable signal exists before attempting to train a detector.

## 1. Evidence from published work

### 1.1 Western Desert, Egypt — ALOS/PALSAR L-band
Gaber et al. (2013) reported a geometrically distinctive buried feature in the Western Desert of Egypt using ALOS/PALSAR L-band polarimetric radar, with a mapped enclosing feature of approximately 500 m² and an internal circular feature of approximately 53 m². The setting was flat and covered by dry, homogeneous sand and gravel. Optical imagery, DEM context, and 28 GPR profiles were used in the study to investigate and validate the interpretation.

What this supports: L-band satellite radar may reveal selected buried or near-surface expressions in unusually favourable arid environments.

What it does not support: It does not demonstrate a 100 m² cavity at 25 m depth. The paper cautions that radar alone cannot determine whether an apparent feature is on or below the surface.

Reference: https://doi.org/10.1016/j.jas.2012.12.019

### 1.2 Shuttle Imaging Radar over the eastern Sahara
NASA/USGS-linked work on SIR-A reported buried palaeovalleys and geological structures beneath extremely dry eastern-Sahara sand sheets. The cited work gives a calculated penetration depth of about 5 m for dry sand based on laboratory properties, while field observations verified penetration of at least about 1 m and 2 m or more in some dunes.

What this supports: Long-wavelength radar penetration is strongly dependent on dry, low-loss, homogeneous surface materials.

What it does not support: It does not establish 25 m penetration or detection of small isolated cavities.

Reference: https://ntrs.nasa.gov/citations/19830032131

### 1.3 Satellite observations of sinkholes and precursory deformation
Theron and Engelbrecht (2018) reviewed Earth-observation methods for sinkhole hazard assessment. Spaceborne InSAR can detect surface deformation in suitable conditions, sometimes at centimetre-to-millimetre scales. However, successful satellite case studies often involved broad subsidence features hundreds of metres to kilometres across. Small cover-collapse sinkholes can be missed because their signal occupies too few pixels, coherence is lost, or no measurable surface precursor exists.

What this supports: Multi-temporal InSAR can be an indirect surface-monitoring channel, not a direct subsurface cavity imager.

What it does not support: InSAR does not measure cavity depth or guarantee detection of an underground void.

Reference: https://doi.org/10.3390/rs10101506

### 1.4 Current L-band opportunity: NISAR
NASA reports that NISAR carries a 24 cm L-band SAR instrument with mode-dependent spatial resolution of roughly 3–10 m. Validated L-band products became publicly available in November 2026 through the Alaska Satellite Facility/NASA Earthdata. This is a significant new dataset opportunity for this project.

NISAR L-band data are open, but access requires a free Earthdata Login. Data availability, acquisition geometry, product maturity, and actual coverage must be checked for each study area.

References:
- https://science.nasa.gov/mission/nisar/
- https://nisar-docs.asf.alaska.edu/availability-overview/
- https://nisar-docs.asf.alaska.edu/access-overview/

## 2. Sensor suitability for a 100 m² target

| Sensor/product | Useful role | Small-target constraint |
|---|---|---|
| NISAR L-band | Highest-priority satellite radar experiment; repeat-pass and polarimetric analysis where products support it | 3–10 m resolution means a 10 × 10 m target is represented by only a few effective resolution cells at best; mixed pixels and geolocation uncertainty remain important |
| ALOS/PALSAR L-band | Historical arid-region comparison and polarimetric research | High-resolution modes may be restricted/paid; openly available ScanSAR products are much coarser |
| Sentinel-1 IW GRD | Backscatter time series and surface deformation context | Effective resolution about 20 × 22 m; 10 m pixel spacing is not 10 m resolution |
| Sentinel-2 | Surface reflectance, vegetation/moisture/bare-soil indicators | 10 m bands: a 100 m² square is approximately one pixel, insufficient to resolve internal shape |
| Landsat thermal | Regional thermal context and temporal anomalies | Thermal spatial support is far larger than 100 m² |
| Global DEMs | Regional geomorphology and drainage context | Grid spacing and vertical error generally exceed the dimensions of the target |

Key product documentation:
- NISAR: https://science.nasa.gov/mission/nisar/about-the-satellite/
- Sentinel-1 IW GRD: https://sentiwiki.copernicus.eu/web/s1-products
- Sentinel-2 mission: https://sentinels.copernicus.eu/web/sentinel/missions/sentinel-2

## 3. The 25 m question: what must be tested

Radar penetration is not a fixed property of a wavelength. It depends on frequency, dielectric permittivity, electrical conductivity, water content, clay content, grain size, layering, roughness, incidence angle, polarization, and the contrast at the buried interface. A dry-sand result cannot be transferred to wet clay, alluvium, fractured rock, or mixed geology.

The project must test at least these environmental classes separately:
- Very dry, homogeneous aeolian sand.
- Dry sand/gravel with layering.
- Partly moist sand.
- Clay-rich or wet overburden.
- Fractured or heterogeneous rock.
- Unknown/poorly constrained material properties.

For each class, a physics-informed forward model must determine whether a cavity at 5, 10, 15, 20, and 25 m creates a signal that could survive propagation, surface scattering, sensor noise, speckle, and spatial averaging. The model must also include no-cavity controls and non-cavity causes of similar surface anomalies.

If the predicted difference at the satellite measurement level is smaller than realistic noise/uncertainty, the result must be not observable under these assumptions. No machine-learning classifier can recover information that is not present in the input measurements.

## 4. Synthetic data plan — without fabricating evidence

Synthetic data are useful for software testing, sensitivity analysis, and controlled hypothesis tests. They are not a replacement for real labelled sites.

The proposed benchmark has four layers:

1. Subsurface scenario generator: configurable cavity shape/size, depth, roof thickness, host-medium layers, dielectric properties, conductivity, moisture, and roughness.
2. Propagation/scattering model: calculate the physically expected radar interaction and attenuation using documented assumptions and validated equations. Include uncertainty ranges; do not use an arbitrary visual texture generator as a physical model.
3. Satellite observation model: apply sensor wavelength, acquisition geometry, polarization, effective resolution, point-spread/mixing, radiometric noise, speckle, and geolocation uncertainty.
4. Surface-expression scenarios: separately simulate possible surface subsidence, moisture, vegetation, and thermal changes, including cases where no precursor appears.

Every sample must carry data_origin=synthetic, scenario parameters, model version, random seed, and assumptions. Real satellite observations must carry source product IDs, acquisition time, processing level, native resolution, and quality flags. Synthetic and real data must never be silently mixed.

## 5. Machine-learning policy

- Do not train a cavity classifier on synthetic-only data and report its accuracy as real-world performance.
- First test whether the satellite observables contain separable information under the physical model.
- Use pretrained Earth-observation models for generic representations or surface-change screening only; they are not cavity detectors without task-specific validation.
- Keep spatially independent train/validation/test splits to avoid leakage between nearby pixels or repeated acquisitions.
- Report precision, recall, false-positive rate, calibration, uncertainty, and performance by geology and sensor.
- Require independent depth-verified labels before any depth regression model is considered.
- Include an explicit unknown / insufficient evidence class.

## 6. First implementation priorities

1. Add NISAR L-band product discovery and coverage checks to the cloud pipeline.
2. Record native resolution and product metadata per acquisition; never use output grid spacing as native resolution.
3. Build an AOI observability report that calculates how many effective resolution cells cover a 100 m² target.
4. Add a sensor-specific data-quality gate before running any small-AOI analysis.
5. Create the synthetic layered-medium benchmark with explicit physics assumptions and negative controls.
6. Add multi-temporal surface-indicator analysis; clearly separate deformation, optical, thermal, and terrain evidence.
7. Keep the UI/report in English and retain user-consented GPS/manual AOI entry.

## 7. Current verdict

| Requirement | Evidence-based status |
|---|---|
| Satellite-only workflow | Technically implementable |
| Search footprint ≤100 m² | AOI can be defined precisely; sensor observability is limited and must be measured per product |
| Detect surface expression of some sinkholes/subsidence | Demonstrated in selected settings |
| Detect buried structures beneath very dry homogeneous sand | Demonstrated in selected settings, generally shallow/few-metre conditions |
| Reliably detect a 100 m² cavity at 25 m using satellites alone | Not demonstrated in the reviewed literature |
| Measure actual cavity depth from satellite imagery alone | Not currently established |
| Build a research tool to test this hypothesis | Feasible, provided outputs are labelled as evidence, simulation, or hypothesis |

Research conclusion: Proceed with a satellite-only feasibility experiment centred on NISAR L-band, supported by Sentinel-1/2, Landsat, and space-derived terrain data. The first scientific deliverable is not a claimed detector; it is a reproducible observability and sensitivity study that can establish which combinations of target size, depth, and overburden could plausibly leave a measurable satellite signature.
