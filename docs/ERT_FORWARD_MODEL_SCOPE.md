# 2-D DC resistivity forward model scope

## Implemented
The first ERT computational stage is a finite-volume discretization of the steady DC
conduction equation:

\[
\nabla \cdot (\sigma \nabla V) = 0
\]

The model is a 2-D rectangular cross-section with unit out-of-plane thickness. It uses
harmonic face conductivity, current injection/extraction at surface nodes, a no-flow
surface elsewhere, and zero-potential Dirichlet boundaries on the sides and bottom.
A Jacobi-preconditioned conjugate-gradient solver computes the potential field.

One elliptical conductivity inclusion can represent an idealized air-filled void,
water-filled feature, or conductive body by selecting its conductivity. The output
includes transfer resistance, 2-D geometry-normalized apparent resistivity, mesh size,
solver iterations and relative residual.

## Units and geometry
- Conductivity: S/m.
- Injected current: A per metre of out-of-plane thickness (2-D line-electrode model).
- Potential: V.
- Transfer resistance and apparent resistivity: ohm m.
- Electrode coordinates are surface x positions and must align with the mesh.

The apparent-resistivity geometric factor is for the 2-D line-electrode approximation.
It is not interchangeable with a 3-D point-electrode geometric factor. Do not interpret
it as the true resistivity at a subsurface point.

## Deliberate limitations
- Homogeneous host plus one elliptical inclusion; no layered model yet.
- Isotropic scalar conductivity; no anisotropy, IP, frequency dependence or electrode
  contact impedance.
- Finite side and bottom boundaries can bias the response.
- The model does not yet calculate a full pseudosection or invert observed data.
- No field observations, local conductivity measurements or target labels are used.

## Validation gates before inversion or field interpretation
1. Homogeneous half-space comparison over increasing domain sizes.
2. Mesh-refinement convergence (for example, 1.0, 0.5, 0.25 m).
3. Boundary-distance sensitivity.
4. Reciprocity and conductivity scaling checks.
5. Comparison against a trusted ERT benchmark or independently verified solver.
6. Synthetic layered geology and multiple-target stress tests.
7. Only after these gates: survey-data import, uncertainty analysis and inversion.

All outputs are labelled synthetic. A modeled anomaly is not evidence that a cavity exists,
and the model cannot infer a real target's depth from satellite imagery.
