# Geophysical model scope and release gates

## Implemented: gravity forward model v1
The Python engine in scripts/geophysics/gravity_void_forward.py calculates the vertical gravity
response of an isolated uniform sphere whose density is lower than its host. The external field
is equivalent to the field of its mass contrast concentrated at the sphere centre.

Inputs: radius, centre depth, host density, fill density, profile width and station spacing.
Outputs: synthetic anomaly profile in mGal, derived volume/mass contrast and explicit assumptions.

### Deliberate limitations
- Homogeneous infinite host; no layering or lateral density variation.
- Flat surface datum; no terrain or regional gravity corrections.
- No instrument drift, tides, noise, positioning error or survey inversion.
- Spherical geometry only; fractures and connected cave systems are not represented.
- Not a detection threshold, cavity probability or depth estimate.

## Future engines — not implemented
1. **ERT forward solver:** solve the DC conduction equation on a 2D/3D conductivity mesh with
   explicit electrode geometry, boundary conditions and mesh-convergence tests.
2. **ERT inversion:** regularized inversion with synthetic recovery tests and uncertainty;
   never infer geometry from a forward response alone.
3. **SRT forward/inversion:** documented velocity model, acquisition geometry, picking uncertainty
   and resolution tests.
4. **Microgravity corrections:** terrain, elevation, drift, tides and regional field, followed by
   repeatability/noise analysis.
5. **Joint interpretation:** only after each method passes independent unit, synthetic recovery
   and benchmark tests. Do not multiply likelihoods for correlated evidence.

## Acceptance gates
- Tests for physical sign, symmetry, scaling, limiting behaviour and invalid inputs.
- Synthetic recovery tests before any inversion feature is released.
- Benchmarks against documented analytical or published references.
- Every output includes model version, parameters, assumptions and uncertainty status.
- No field-detection claim without real survey observations and independent validation.
