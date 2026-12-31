# Radar propagation physics model V1

## Purpose and scope
This module is the first physics-screening layer for satellite-only research. It estimates dielectric power attenuation through a homogeneous lossy medium and an ideal normal-incidence planar reflection from a soil-to-air boundary. It is a sensitivity experiment, not a forward model of a finite cavity and not a satellite radar equation.

## Governing equations
Complex relative permittivity (exp(+jωt) convention):

εr* = ε' − j(ε' tanδ + σ/(ω ε0))

Complex refractive index n = sqrt(εr*). The field attenuation coefficient is α = k0 |Im(n)| in nepers per metre. One-way power attenuation is 8.6859 α dB/m. For a reflector at depth z, the idealized two-way propagation loss is 2 z A, where A is the one-way power attenuation in dB/m.

At normal incidence the planar interface power reflectivity is |(n1−n2)/(n1+n2)|². The script reports an optimistic interface-reference return after applying the two surface transmission factors and the two-way material attenuation. This is not the radar echo from a finite cavity and must never be interpreted as satellite SNR.

## Literature-anchored values
- Williams & Greeley (2001), *Radar attenuation by sand: laboratory measurements of radar transmission*, IEEE TGRS 39(11), DOI https://doi.org/10.1109/36.964990. Laboratory transmission measurements across P through X band at volumetric moisture contents 0.3%, 4.7%, and 10.7%; attenuation varied strongly with frequency and moisture. The paper reports P/L-band attenuation below 10 dB/m even at the higher tested moisture levels. Those values are not universal natural-soil bounds.
- *Measurements of dielectric loss factors due to a Martian dust analog*, JGR Planets, DOI https://doi.org/10.1029/2002JE001957. Tabulated #60 Silver Sand values: at 0.5 GHz, ε'=2.11, tanδ≈0.0103, attenuation≈0.68 dB/m; at 1.24 GHz, ε'=2.11, tanδ≈0.0038, attenuation≈0.63 dB/m. The same paper summarizes Safsaf Oasis, Egypt samples at 1.5 GHz with ε'≈3.62 and attenuation around 1.5–2.2 dB/m. The model includes these as separate reference presets, not as one generic "desert sand".
- NISAR L-SAR Frequency A is approximately 1.2575 GHz / 24 cm wavelength. BIOMASS P-band centre frequency is approximately 435 MHz / 69 cm wavelength. The sensitivity presets use nearby literature frequencies (0.5 GHz and 1.24 GHz); the script preserves the exact preset frequency and does not silently relabel it as the mission carrier.

## How to run
```bash
python scripts/radar-propagation-physics.py --band NISAR_L
python scripts/radar-propagation-physics.py --band BIOMASS_P --depths-m 1,5,10,15,20,25
```

Output is JSON with separate scenarios, literature source notes, one-way attenuation, two-way path loss, ideal planar interface reflectivity and explicit omissions. Each scenario also reports its literature frequency beside the mission centre frequency, the percentage difference, and the model-minus-published attenuation difference. These comparisons expose frequency mismatch and equation/parameter differences; they are not a calibration and do not make a literature analogue representative of local soil.

## Critical limitations
The current model omits finite cavity dimensions and shape, 3-D scattering, orientation, roughness, layered and laterally varying geology, incidence angle, polarization effects, antenna gain, range spreading, waveform, calibration, system noise, speckle, clutter, geolocation and SAR focusing. It cannot determine whether a signal reaches a satellite above its noise/clutter floor. The ideal planar interface is deliberately favourable and can substantially overstate the return from a small irregular cavity.

The model does not convert volumetric moisture percentage directly into loss tangent: this requires a soil-specific dielectric mixing model and measured texture, density, salinity, temperature and frequency. Conductivity is an independent input. The literature presets are sensitivity anchors, not field-calibrated Egyptian soil profiles.

## Interpretation rules
- A calculated attenuation at 25 m is not proof of 25 m radar penetration.
- A non-zero planar reflection is not evidence that an orbital sensor can detect a cavity.
- Do not infer depth, cavity probability or detection probability from these outputs.
- Synthetic outputs are simulation labels only, never measured ground truth.
- A future detection model requires actual product noise/calibration parameters, finite-target scattering, realistic clutter and independent real reference data.
