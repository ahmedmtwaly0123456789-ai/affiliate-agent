#!/usr/bin/env python3
"""2-D DC resistivity finite-volume forward model (unit-thickness line-electrode approximation).

The model solves div(sigma grad(V)) = 0 on a rectangular cross-section. Current is
injected/extracted at surface nodes; the remaining top boundary is insulating and
the lateral/bottom boundaries are fixed at zero potential. Results are synthetic.
This is not an inversion engine or a field-validated cavity detector.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np


def _finite_positive(name: str, value: float) -> None:
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be a positive finite number.")


def _grid_count(length: float, spacing: float, name: str) -> int:
    ratio = length / spacing
    count = round(ratio)
    if count < 2 or not math.isclose(ratio, count, rel_tol=1e-9, abs_tol=1e-9):
        raise ValueError(f"{name} must be an integer multiple of grid spacing.")
    return count + 1


def _harmonic(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return 2.0 * a * b / (a + b)


def _solve_cg(
    gx: np.ndarray,
    gz: np.ndarray,
    rhs_full: np.ndarray,
    unknown: np.ndarray,
    *,
    tolerance: float,
    max_iterations: int,
) -> tuple[np.ndarray, int, float]:
    """Jacobi-preconditioned conjugate gradients for the symmetric FV operator."""
    nz, nx = rhs_full.shape
    diagonal = np.zeros((nz, nx), dtype=np.float64)
    diagonal[:, :-1] += gx
    diagonal[:, 1:] += gx
    diagonal[:-1, :] += gz
    diagonal[1:, :] += gz
    diag_u = diagonal[unknown]
    if np.any(diag_u <= 0):
        raise ValueError("The grid contains an unconstrained or disconnected potential node.")

    def matvec(vector: np.ndarray) -> np.ndarray:
        full = np.zeros((nz, nx), dtype=np.float64)
        full[unknown] = vector
        result = np.zeros_like(full)
        horizontal_flux = gx * (full[:, :-1] - full[:, 1:])
        result[:, :-1] += horizontal_flux
        result[:, 1:] -= horizontal_flux
        vertical_flux = gz * (full[:-1, :] - full[1:, :])
        result[:-1, :] += vertical_flux
        result[1:, :] -= vertical_flux
        return result[unknown]

    b = rhs_full[unknown]
    x = np.zeros_like(b)
    r = b.copy()
    z = r / diag_u
    p = z.copy()
    rz_old = float(np.dot(r, z))
    norm_b = float(np.linalg.norm(b))
    if norm_b == 0:
        raise ValueError("Current injection produced a zero right-hand side.")
    relative_residual = float(np.linalg.norm(r) / norm_b)

    for iteration in range(1, max_iterations + 1):
        ap = matvec(p)
        denominator = float(np.dot(p, ap))
        if denominator <= 0 or not math.isfinite(denominator):
            raise RuntimeError("Conjugate-gradient solver lost positive definiteness.")
        alpha = rz_old / denominator
        x += alpha * p
        r -= alpha * ap
        relative_residual = float(np.linalg.norm(r) / norm_b)
        if relative_residual <= tolerance:
            full_solution = np.zeros((nz, nx), dtype=np.float64)
            full_solution[unknown] = x
            return full_solution, iteration, relative_residual
        z = r / diag_u
        rz_new = float(np.dot(r, z))
        beta = rz_new / rz_old
        p = z + beta * p
        rz_old = rz_new

    raise RuntimeError(
        f"Conjugate-gradient solver did not converge in {max_iterations} iterations "
        f"(relative residual {relative_residual:.3e})."
    )


def simulate_ert_2d(
    *,
    host_conductivity_s_m: float,
    target_conductivity_s_m: float,
    target_center_x_m: float,
    target_center_depth_m: float,
    target_radius_x_m: float,
    target_radius_z_m: float,
    profile_width_m: float = 20.0,
    model_depth_m: float = 12.0,
    grid_spacing_m: float = 0.5,
    current_electrodes_x_m: tuple[float, float] = (-3.0, 3.0),
    potential_electrodes_x_m: tuple[float, float] = (-1.0, 1.0),
    current_per_m_a: float = 1.0,
    tolerance: float = 1e-10,
    max_iterations: int = 20000,
) -> dict[str, Any]:
    """Compute a 2-D DC transfer-resistance response for one elliptical target.

    Conductivity is in S/m. The 2-D line-electrode approximation uses current per
    unit out-of-plane thickness (A/m), so transfer resistance is reported in ohm·m.
    """
    positive = {
        "host_conductivity_s_m": host_conductivity_s_m,
        "target_conductivity_s_m": target_conductivity_s_m,
        "target_radius_x_m": target_radius_x_m,
        "target_radius_z_m": target_radius_z_m,
        "profile_width_m": profile_width_m,
        "model_depth_m": model_depth_m,
        "grid_spacing_m": grid_spacing_m,
        "current_per_m_a": current_per_m_a,
        "tolerance": tolerance,
    }
    for name, value in positive.items():
        _finite_positive(name, value)
    if not math.isfinite(target_center_x_m) or not math.isfinite(target_center_depth_m):
        raise ValueError("Target centre coordinates must be finite.")
    if target_center_depth_m <= target_radius_z_m:
        raise ValueError("The elliptical target must be fully below the ground surface.")
    if target_center_depth_m + target_radius_z_m >= model_depth_m:
        raise ValueError("The target must remain above the bottom model boundary.")
    if abs(target_center_x_m) + target_radius_x_m >= profile_width_m / 2:
        raise ValueError("The target must remain inside the lateral model boundaries.")
    if not 0 < tolerance < 1:
        raise ValueError("tolerance must be between zero and one.")
    if max_iterations < 1:
        raise ValueError("max_iterations must be positive.")

    electrode_positions = (
        float(current_electrodes_x_m[0]), float(current_electrodes_x_m[1]),
        float(potential_electrodes_x_m[0]), float(potential_electrodes_x_m[1]),
    )
    if not all(math.isfinite(v) for v in electrode_positions):
        raise ValueError("Electrode positions must be finite.")
    if len(set(electrode_positions)) != 4:
        raise ValueError("All four electrodes must occupy distinct surface positions.")
    if any(abs(v) >= profile_width_m / 2 for v in electrode_positions):
        raise ValueError("All electrodes must lie inside the lateral model boundaries.")

    nx_intervals = _grid_count(profile_width_m, grid_spacing_m, "profile_width_m")
    nz_intervals = _grid_count(model_depth_m, grid_spacing_m, "model_depth_m")
    nx, nz = nx_intervals + 1, nz_intervals + 1
    if nx * nz > 40000:
        raise ValueError("Grid exceeds 40,000 nodes; increase grid_spacing_m or reduce domain size.")

    x = np.linspace(-profile_width_m / 2, profile_width_m / 2, nx)
    z = np.linspace(0.0, model_depth_m, nz)
    xx, zz = np.meshgrid(x, z)
    conductivity = np.full((nz, nx), host_conductivity_s_m, dtype=np.float64)
    ellipse = (
        ((xx - target_center_x_m) / target_radius_x_m) ** 2
        + ((zz - target_center_depth_m) / target_radius_z_m) ** 2
    ) <= 1.0
    conductivity[ellipse] = target_conductivity_s_m

    dx = profile_width_m / nx_intervals
    dz = model_depth_m / nz_intervals
    gx = _harmonic(conductivity[:, :-1], conductivity[:, 1:]) * (dz / dx)
    gz = _harmonic(conductivity[:-1, :], conductivity[1:, :]) * (dx / dz)

    # Dirichlet sides and bottom; the ground surface is otherwise no-flow.
    unknown = np.zeros((nz, nx), dtype=bool)
    unknown[:-1, 1:-1] = True
    rhs = np.zeros((nz, nx), dtype=np.float64)

    def electrode_index(position: float) -> int:
        fractional = (position + profile_width_m / 2) / dx
        index = round(fractional)
        if not math.isclose(fractional, index, rel_tol=1e-9, abs_tol=1e-9):
            raise ValueError(
                f"Electrode x={position} m is not aligned to the grid; "
                "choose a multiple of grid_spacing_m from the left boundary."
            )
        return int(index)

    a_idx, b_idx, m_idx, n_idx = [electrode_index(v) for v in electrode_positions]
    rhs[0, a_idx] += current_per_m_a
    rhs[0, b_idx] -= current_per_m_a

    potential, iterations, residual = _solve_cg(
        gx, gz, rhs, unknown, tolerance=tolerance, max_iterations=max_iterations
    )
    transfer_resistance = float(
        (potential[0, m_idx] - potential[0, n_idx]) / current_per_m_a
    )

    a_x, b_x, m_x, n_x = electrode_positions
    geometric_ratio = (
        abs(b_x - m_x) * abs(a_x - n_x)
        / (abs(a_x - m_x) * abs(b_x - n_x))
    )
    log_geometry = math.log(geometric_ratio)
    if log_geometry <= 0:
        raise ValueError("Electrode order does not define a positive 2-D geometric factor.")
    apparent_resistivity = math.pi * transfer_resistance / log_geometry

    return {
        "model": "dc_resistivity_2d_finite_volume_line_electrode_v1",
        "status": "synthetic_forward_model_only",
        "formulation": "div(sigma * grad(V)) = 0",
        "units": {
            "conductivity": "S/m",
            "current": "A per metre of out-of-plane thickness",
            "potential": "V",
            "transfer_resistance": "ohm m",
            "apparent_resistivity": "ohm m",
        },
        "parameters": {
            "host_conductivity_s_m": host_conductivity_s_m,
            "target_conductivity_s_m": target_conductivity_s_m,
            "target_center_x_m": target_center_x_m,
            "target_center_depth_m": target_center_depth_m,
            "target_radius_x_m": target_radius_x_m,
            "target_radius_z_m": target_radius_z_m,
            "profile_width_m": profile_width_m,
            "model_depth_m": model_depth_m,
            "grid_spacing_m": grid_spacing_m,
            "current_electrodes_x_m": [a_x, b_x],
            "potential_electrodes_x_m": [m_x, n_x],
            "current_per_m_a": current_per_m_a,
        },
        "derived": {
            "grid_nodes_x": nx,
            "grid_nodes_z": nz,
            "target_grid_nodes": int(np.count_nonzero(ellipse)),
            "transfer_resistance_ohm_m": transfer_resistance,
            "apparent_resistivity_ohm_m": apparent_resistivity,
            "solver_iterations": iterations,
            "relative_residual": residual,
            "minimum_conductivity_s_m": float(np.min(conductivity)),
            "maximum_conductivity_s_m": float(np.max(conductivity)),
        },
        "surface_potentials_v_per_a_per_m": {
            "current_a": float(potential[0, a_idx]),
            "current_b": float(potential[0, b_idx]),
            "potential_m": float(potential[0, m_idx]),
            "potential_n": float(potential[0, n_idx]),
        },
        "boundary_conditions": {
            "top_surface": "no-flow except prescribed current source and sink",
            "left_right_sides": "Dirichlet V=0",
            "bottom": "Dirichlet V=0",
        },
        "assumptions": [
            "2-D cross-section with unit out-of-plane thickness and line electrodes",
            "isotropic scalar conductivity; no anisotropy or induced polarization",
            "steady-state DC conduction; no frequency dependence or electrode contact impedance",
            "homogeneous host and one elliptical conductivity inclusion",
            "finite rectangular domain; side and bottom boundaries can influence results",
        ],
        "interpretation": (
            "Synthetic forward response only. Apparent resistivity is geometry-normalized "
            "for the 2-D line-electrode approximation; it is not the true resistivity at "
            "a point and does not prove a cavity or determine target depth."
        ),
        "required_before_field_interpretation": [
            "mesh refinement and domain-size convergence",
            "comparison with analytical homogeneous half-space and a trusted ERT benchmark",
            "realistic 3-D electrode effects or a validated 2-D survey approximation",
            "measured electrode coordinates, topography and contact resistance",
            "layered/heterogeneous geology and independent field validation",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host-conductivity-s-m", type=float, required=True)
    parser.add_argument("--target-conductivity-s-m", type=float, default=1e-6)
    parser.add_argument("--target-center-x-m", type=float, default=0.0)
    parser.add_argument("--target-center-depth-m", type=float, required=True)
    parser.add_argument("--target-radius-x-m", type=float, required=True)
    parser.add_argument("--target-radius-z-m", type=float, required=True)
    parser.add_argument("--profile-width-m", type=float, default=20.0)
    parser.add_argument("--model-depth-m", type=float, default=12.0)
    parser.add_argument("--grid-spacing-m", type=float, default=0.5)
    parser.add_argument("--current-a-x-m", type=float, default=-3.0)
    parser.add_argument("--current-b-x-m", type=float, default=3.0)
    parser.add_argument("--potential-m-x-m", type=float, default=-1.0)
    parser.add_argument("--potential-n-x-m", type=float, default=1.0)
    parser.add_argument("--current-per-m-a", type=float, default=1.0)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = simulate_ert_2d(
            host_conductivity_s_m=args.host_conductivity_s_m,
            target_conductivity_s_m=args.target_conductivity_s_m,
            target_center_x_m=args.target_center_x_m,
            target_center_depth_m=args.target_center_depth_m,
            target_radius_x_m=args.target_radius_x_m,
            target_radius_z_m=args.target_radius_z_m,
            profile_width_m=args.profile_width_m,
            model_depth_m=args.model_depth_m,
            grid_spacing_m=args.grid_spacing_m,
            current_electrodes_x_m=(args.current_a_x_m, args.current_b_x_m),
            potential_electrodes_x_m=(args.potential_m_x_m, args.potential_n_x_m),
            current_per_m_a=args.current_per_m_a,
        )
    except (ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    rendered = json.dumps(result, indent=2)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
