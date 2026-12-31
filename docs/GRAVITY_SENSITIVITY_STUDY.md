# Gravity sensitivity study: small buried density deficits

## Purpose
This study extends the idealized spherical gravity forward model into a parameter sweep.
It compares how sphere radius, depth to top, host density and infill density change the
predicted central vertical gravity anomaly. It is a physics-learning and feasibility
screening tool only.

## Default synthetic sweep
- Sphere radii: 0.5, 1, 2, 3 and 5 m (diameters 1–10 m).
- Depth to top: 5, 10, 15, 20 and 25 m.
- Host density: 1,800, 2,200 and 2,600 kg/m³.
- Infill density: 1.2 kg/m³ (idealized air) and 1,000 kg/m³ (water-like).
- Illustrative comparison floors: 0.001, 0.005 and 0.01 mGal.

These are deliberately explicit scenario assumptions, not claims about local geology,
instrument capability, survey precision or actual target dimensions. All values can
be changed from the command line.

## Run
```bash
python scripts/geophysics/gravity_sensitivity_sweep.py \
  --output gravity-sweep.json \
  --csv-output gravity-sweep.csv
```

The JSON records assumptions and per-scenario threshold comparisons. CSV contains one
row per physical scenario; the illustrative noise comparisons remain in JSON.

## Interpretation limits
1. The model is an isolated uniform sphere in a homogeneous infinite host.
2. It omits topography, regional gravity, nearby geology, groundwater complexity,
   instrument drift, tides, positioning/elevation error and measurement noise.
3. An above-floor flag means only that a noiseless model value exceeds a user-entered
   comparison number. It is not a detection probability or a promise of field detection.
4. Gravity is non-unique: different combinations of geometry, depth and density contrast
   can produce similar signals. A single anomaly cannot uniquely determine depth.
5. This sweep does not use satellite data and cannot infer a subsurface cavity from imagery.
6. No field depth estimate is permitted without measured survey data, density constraints,
   corrections, calibration and independent validation.

## Next scientific gate
Use the sweep to identify parameter regimes that warrant more rigorous modelling. Before
any field interpretation, add realistic survey geometry and noise, terrain/regional
corrections, uncertainty propagation, non-spherical bodies, layered/heterogeneous geology,
and independent benchmark cases. Then implement and validate a DC resistivity forward
solver before attempting inversion. Do not label synthetic results as observations.
