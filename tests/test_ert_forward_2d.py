import importlib.util
import math
import sys
import unittest
from pathlib import Path

import numpy as np

PATH = Path(__file__).resolve().parents[1] / "scripts" / "geophysics" / "ert_forward_2d.py"
SPEC = importlib.util.spec_from_file_location("ert_forward_2d", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class ERTForward2DTests(unittest.TestCase):
    def model(self, **overrides):
        args = dict(
            host_conductivity_s_m=0.01,
            target_conductivity_s_m=1e-6,
            target_center_x_m=0.0,
            target_center_depth_m=4.0,
            target_radius_x_m=1.5,
            target_radius_z_m=1.5,
            profile_width_m=20.0,
            model_depth_m=12.0,
            grid_spacing_m=0.5,
            current_electrodes_x_m=(-3.0, 3.0),
            potential_electrodes_x_m=(-1.0, 1.0),
        )
        args.update(overrides)
        return MODULE.simulate_ert_2d(**args)

    def test_solver_converges_and_is_marked_synthetic(self):
        result = self.model()
        self.assertEqual(result["status"], "synthetic_forward_model_only")
        self.assertLessEqual(result["derived"]["relative_residual"], 1e-10)
        self.assertGreater(result["derived"]["solver_iterations"], 0)
        self.assertTrue(math.isfinite(result["derived"]["transfer_resistance_ohm_m"]))

    def test_voltage_scales_inversely_with_uniform_conductivity(self):
        first = self.model(target_conductivity_s_m=0.01)
        second = self.model(host_conductivity_s_m=0.02, target_conductivity_s_m=0.02)
        ratio = second["derived"]["transfer_resistance_ohm_m"] / first["derived"]["transfer_resistance_ohm_m"]
        self.assertAlmostEqual(ratio, 0.5, places=7)

    def test_lateral_symmetry_preserves_symmetric_array_response(self):
        left = self.model(target_center_x_m=-2.0)
        right = self.model(target_center_x_m=2.0)
        self.assertAlmostEqual(
            left["derived"]["transfer_resistance_ohm_m"],
            right["derived"]["transfer_resistance_ohm_m"],
            delta=abs(left["derived"]["transfer_resistance_ohm_m"]) * 1e-8,
        )

    def test_reciprocity_of_transfer_resistance(self):
        forward = self.model(
            current_electrodes_x_m=(-3.0, 3.0),
            potential_electrodes_x_m=(-1.0, 1.0),
        )
        reciprocal = self.model(
            current_electrodes_x_m=(-1.0, 1.0),
            potential_electrodes_x_m=(-3.0, 3.0),
        )
        self.assertAlmostEqual(
            forward["derived"]["transfer_resistance_ohm_m"],
            reciprocal["derived"]["transfer_resistance_ohm_m"],
            delta=abs(forward["derived"]["transfer_resistance_ohm_m"]) * 1e-8,
        )

    def test_conductive_and_resistive_targets_change_response(self):
        resistive = self.model(target_conductivity_s_m=1e-6)
        host_only = self.model(target_conductivity_s_m=0.01)
        conductive = self.model(target_conductivity_s_m=0.1)
        base = host_only["derived"]["transfer_resistance_ohm_m"]
        self.assertNotAlmostEqual(resistive["derived"]["transfer_resistance_ohm_m"], base, places=5)
        self.assertNotAlmostEqual(conductive["derived"]["transfer_resistance_ohm_m"], base, places=5)

    def test_rejects_target_intersecting_surface_or_bottom(self):
        with self.assertRaises(ValueError):
            self.model(target_center_depth_m=1.0, target_radius_z_m=1.0)
        with self.assertRaises(ValueError):
            self.model(target_center_depth_m=11.0, target_radius_z_m=1.5)

    def test_rejects_misaligned_electrode_and_invalid_grid(self):
        with self.assertRaises(ValueError):
            self.model(current_electrodes_x_m=(-3.1, 3.0))
        with self.assertRaises(ValueError):
            self.model(grid_spacing_m=0.3)

    def test_rejects_non_distinct_electrodes(self):
        with self.assertRaises(ValueError):
            self.model(potential_electrodes_x_m=(-3.0, 3.0))


if __name__ == "__main__":
    unittest.main()
