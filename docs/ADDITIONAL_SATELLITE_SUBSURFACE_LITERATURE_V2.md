# Additional literature review V2: propagation, layered soils and satellite observability

Research scope: satellite-only observations for indirect indicators of buried voids and cavities. Ground-based and airborne experiments are used only to understand physics and establish limits; they are not operational sensors in this project.

## 1. Directly relevant subsurface radar studies

### 1.1 Gaber et al. (2013), Western Desert, Egypt
Ahmed Gaber, Magaly Koch, M. Helmi Griesh, Motoyuki Sato and Farouk El-Baz, "Near-surface imaging of a buried foundation in the Western Desert, Egypt, using space-borne and ground penetrating radar", Journal of Archaeological Science 40 (2013), 1946–1955. DOI: https://doi.org/10.1016/j.jas.2012.12.019

ALOS/PALSAR L-band full-polarimetric imagery revealed a buried geometric target beneath dry sand and gravel. The mapped rectangle covered about 500 m² and contained a feature around 53 m². Optical imagery and field inspection supported the interpretation; 28 GPR profiles were used for validation. The paper itself cautions that SAR alone cannot establish whether a feature is at the surface or buried. This is a valuable Egyptian analogue, but it does not demonstrate a 100 m² cavity at 20–25 m depth.

### 1.2 Lasne et al. (2004), Pyla dune
Y. Lasne et al., "A Phase Signature for Detecting Wet Subsurface Structures Using Polarimetric L-Band SAR", IEEE Transactions on Geoscience and Remote Sensing 42(8), 1683–1694. DOI: https://doi.org/10.1109/TGRS.2004.830645

Airborne polarimetric L-band SAR detected wet paleosol structures beneath a bare sand dune. A co-polarized HH/VV phase difference near 23° was reported. The phase signature was observed down to approximately 5.2 m, compared with approximately 3.5 m using HH/HV amplitude information. The work combined field measurements, a two-layer integral equation model and FDTD simulations. This motivates preserving complex/polarimetric phase information when a mission product genuinely provides it. It is not proof of deep cavity detection or a spaceborne result.

### 1.3 Grandjean et al. (2002–2003), Bir Safsaf, southern Egypt
Grandjean et al., "Subsurface imaging with low frequency SAR: Field validation in France and Egypt using a ground-penetrating radar", Proceedings of SPIE 4758 (2002), DOI: https://doi.org/10.1117/12.462247.
Related work: "Subsurface imaging in south-central Egypt using low-frequency radar: Bir Safsaf revisited", IEEE TGRS 41(7), DOI: https://doi.org/10.1109/TGRS.2003.813275.

These studies combine low-frequency SAR with GPR interpretation in the Egyptian desert and discuss buried sedimentary structures and the potential of lower-frequency P/L-band systems. The GPR is validation/reference data in those papers, not an input to this satellite-only system. Results concern geological structures and several-metre-scale subsurface context, not a demonstrated 25 m-deep small cavity from orbit.

### 1.4 2026 controlled penetration experiment
Guanxin Liu et al., "Penetration Depth Investigation of L-Band and S-Band SAR Signals into Soils and Hard Ground Surfaces", Remote Sensing 18(15), 2566, published 4 August 2026. DOI: https://doi.org/10.3390/rs18152566.

A ground-based SAR system in a microwave anechoic chamber measured buried corner-reflector responses at known depths. Under the tested setup, L-band penetration intervals were 85–90 cm in sand at 3% volumetric moisture, 45–50 cm in clay at 4% moisture, and 30–35 cm in clay at 18% moisture. These are controlled sample-specific measurements, not orbital satellite performance. They show why moisture and material must be represented explicitly, and they provide no support for assuming 25 m penetration.

### 1.5 Daniels et al. (2003), Negev Desert
"Microwave remote sensing of physically buried objects in the Negev Desert: implications for environmental research", Remote Sensing of Environment 86 (2003), 243–256. DOI: https://doi.org/10.1016/S0034-4257(03)00111-1.

This paper is useful because it reports controlled P-band experiments with buried specular reflectors and distinguishes ground-based measurements from airborne/spaceborne remote sensing. The small reflector experiment described in the abstract was shallow (centimetres), so it must not be cited as evidence for tens-of-metres penetration.

## 2. Dielectric models needed for realistic soil layers

### 2.1 Hallikainen et al. (1985), measured soil dielectric properties
"Microwave Dielectric Behavior of Wet Soil—Part I: Empirical Models and Experimental Observations", IEEE TGRS GE-23(1), 25–34. DOI: https://doi.org/10.1109/TGRS.1985.289497.

Measurements across multiple soil textures and microwave frequencies show that sand/clay composition affects both real and imaginary dielectric permittivity, with particularly important texture dependence below 5 GHz. This is directly relevant to L/P-band material parameterization.

### 2.2 Dobson et al. (1985), dielectric mixing models
"Microwave Dielectric Behavior of Wet Soil—Part II: Dielectric Mixing Models", IEEE TGRS GE-23(1), 35–46. DOI: https://doi.org/10.1109/TGRS.1985.289498.

Provides semi-empirical refractive mixing and a four-component physical mixture including dry soil solids, bound water, bulk water and air. The bound-water treatment matters for clay-rich soils. It is a candidate for a later implementation, subject to checking its frequency range and assumptions against L/P-band use.

### 2.3 Mironov et al. (2017), texture and temperature dependence
"Temperature- and texture-dependent dielectric model for frozen and thawed mineral soils at a frequency of 1.4 GHz", Remote Sensing of Environment (2017), DOI: https://doi.org/10.1016/j.rse.2017.08.007.

This model demonstrates the importance of clay fraction and temperature around L-band frequencies. The specific paper addresses frozen/thawed soils and must not be applied uncritically to hot Egyptian desert conditions; its underlying modelling framework and validation approach are relevant.

### 2.4 Saline soils (2026)
Wang et al., "Modeling saline soil complex permittivity from bound-water microphysics: Laboratory validation at L-/C-bands", Remote Sensing of Environment, June 2026, DOI: https://doi.org/10.1016/j.rse.2026.115386.

This is particularly relevant to saline and evaporitic terrains. It motivates explicit salinity/ionic-conductivity treatment rather than representing all losses with a generic loss tangent. The paper's stated L/C-band validation does not automatically establish validity at BIOMASS P-band.

## 3. Surface deformation as an independent indirect indicator

### Nof et al. (2019), Dead Sea sinkholes
"SAR Interferometry for Sinkhole Early Warning and Susceptibility Assessment along the Dead Sea, Israel", Remote Sensing 11(1), 89. DOI: https://doi.org/10.3390/rs11010089.

The study demonstrates time-series InSAR monitoring of precursory subsidence associated with sinkhole development. In one road case, a 5 m wide and 9 m deep sinkhole was later exposed beneath a monitored subsiding area. This is not direct imaging of the cavity: the satellite signal tracked surface deformation. The paper's processing used coherent interferograms, and its detection conditions depend on coherent scatterer density and acquisition interval.

### Sinkhole Scanner (2021)
"Sinkhole Scanner: A New Method to Detect Sinkhole-Related Spatio-Temporal Patterns in InSAR Deformation Time Series", Remote Sensing 13(15), 2906. DOI: https://doi.org/10.3390/rs13152906.

Supports anomaly-pattern analysis of time-series deformation, while noting dependence on coherent scatterer density, temporal/spatial decorrelation and atmospheric heterogeneity. It should be used as a surface-deformation branch, not as evidence that InSAR sees the void itself.


### 3.1 Xiong, Muller & Li (2017), eastern Sahara L-band InSAR penetration
"The Application of ALOS/PALSAR InSAR to Measure Subsurface Penetration Depths in Deserts", Remote Sensing 9(6), 638. DOI: https://doi.org/10.3390/rs9060638.

The study compared ALOS/PALSAR L-band InSAR-derived elevations with SRTM C-band and ICESat references. It reported an approximately 1–2 m lower L-band DEM over sandy-covered areas, interpreted as evidence of L-band penetration. The paper also emphasizes very dry, fine-grained, homogeneous covers and notes sample-derived L-band skin depths around 1.5–2 m. This is a valuable spaceborne constraint, but the DEM elevation offset is not a direct depth measurement of an isolated buried target and must not be re-labelled as cavity depth.

### 3.2 ML inversion of L-band penetration depth, Kufra Basin
"ML based approach for inverting penetration depth of SAR signals over large desert areas", Remote Sensing of Environment (2023), DOI: https://www.sciencedirect.com/science/article/pii/S0034425723001943.

The study combines InSAR, polarimetric SAR, Landsat optical data, terrain properties and a scattering-model-derived set of local penetration-depth estimates. A Random Forest model then maps penetration-depth patterns over the Kufra Basin (~60,000 km²). Reported mean estimates were approximately 2.84 m over paleochannels, 1.97 m over sandy plains, and 1.21 m over rocks/man-made features. The authors identify backscatter, dielectric constant, surface roughness and mineral composition as important variables; hematite can increase dielectric dissipation and shorten penetration. These are regional model estimates, not direct measurements at every pixel, and not cavity detections. This is the strongest methodological precedent for a spatially varying, uncertainty-aware penetration prior in our system.

### 3.3 Stewart et al. (2018), Qasrawet, North Sinai — an important negative result
"Satellite Remote Sensing Analysis of the Qasrawet Archaeological Site in North Sinai", Remote Sensing 10(7), 1090. DOI: https://doi.org/10.3390/rs10071090.

The study processed TerraSAR-X amplitude and consecutive coherence time series and compared them with Pleiades optical imagery and archaeological survey evidence. At Qasrawet, similarity between SAR and optical features suggested that structures were surface residues; the authors concluded that TerraSAR-X subsurface mapping capability in that setting was limited. This negative result is important: the system must explicitly reject a subsurface interpretation when optical/SAR evidence is better explained by surface remains. It also supports combining amplitude, coherence and optical context rather than trusting a single SAR anomaly.

## 4. Implications for this project

1. Keep two separate inference branches:
   - subsurface-sensitive radar signatures in exceptionally dry, low-loss materials, only where mission data and products support the required frequency/polarization;
   - surface deformation and geomorphological/optical proxies, which can indicate instability or karst context but do not reveal cavity depth.
2. Add explicit layered propagation. Each layer needs thickness, ε', loss tangent or conductivity, frequency and a source/confidence label. Do not infer a unique geology profile from satellite imagery alone.
3. Keep water content, clay fraction, bulk density, temperature and salinity separate. Do not map moisture percentage directly to loss tangent.
4. Preserve complex polarimetric observables only for actual full-polarimetric acquisitions; do not synthesize missing HH/VV phase or P-band polarimetry.
5. Use competing explanations: buried channel, lithologic boundary, shallow wet layer, surface roughness, anthropogenic structure, subsidence, and true cavity are distinct hypotheses.
6. A surface anomaly is not a confirmed cavity. A modelled attenuation at 25 m is not evidence that a satellite echo can return from 25 m.
7. The system must be allowed to report "not observable with available satellite data" when target size, depth, medium loss, product resolution or sensor sensitivity make the problem underdetermined.\n8. Add a spatial penetration-prior layer inspired by the Kufra ML inversion study. It must be trained only on literature/field-calibrated or independently estimated labels, carry per-pixel uncertainty and geographic transfer warnings, and never be called ground truth.\n9. Add a negative-evidence/alternative-explanation gate inspired by Qasrawet: when anomalies align with visible surface structures or land-cover boundaries, reduce subsurface confidence and retain the surface explanation.\n10. Treat L-band InSAR-versus-C-band/ICESat elevation offsets as a regional penetration indicator with systematic uncertainties, not a direct buried-object depth label.

## 5. Project status and next validation needs

The layered screening script added with this review computes per-layer attenuation and ideal normal-incidence interface transmission/reflection. It is an intentionally limited, incoherent stack model. It does not yet solve coherent multiple reflections or finite-cavity scattering. The next research step is to validate material parameter ranges and compare the simplified model with a trusted full-wave electromagnetic solver on synthetic geometries. Such simulations are synthetic physics experiments, not ground truth and not operational ground sensors.\n\nThe literature does not establish spaceborne detection of a 100 m²-or-smaller cavity at 20–25 m depth. The most relevant reported desert L-band penetration estimates are generally on the order of metres, vary with material and surface conditions, and are not equivalent to a target's detectable depth. The 25 m requirement remains a research hypothesis to test, not a promised capability.
