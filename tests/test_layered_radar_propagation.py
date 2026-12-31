import importlib.util
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "layered-radar-propagation.py"
SPEC = importlib.util.spec_from_file_location("layered_radar", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

class LayeredRadarTests(unittest.TestCase):
    def setUp(self):
        self.layers = [
            {"thickness_m": 5, "epsilon_real": 2.5, "loss_tangent": 0.002},
            {"thickness_m": 20, "epsilon_real": 6.0, "loss_tangent": 0.08,
             "conductivity_s_m": 0.002}
        ]

    def test_stack_sums_layer_losses(self):
        result = MODULE.simulate_stack(1.2575e9, self.layers, 10)
        expected = (5 * MODULE.attenuation_db_m(1.2575e9,
                    MODULE.medium_epsilon(2.5, 0.002, 0, 1.2575e9))
                    + 5 * MODULE.attenuation_db_m(1.2575e9,
                    MODULE.medium_epsilon(6.0, 0.08, 0.002, 1.2575e9)))
        self.assertAlmostEqual(result["one_way_material_path_loss_db"], expected)

    def test_target_depth_clips_final_layer(self):
        result = MODULE.simulate_stack(435e6, self.layers, 7)
        self.assertEqual(len(result["layers_traversed"]), 2)
        self.assertAlmostEqual(result["layers_traversed"][1]["traversed_thickness_m"], 2)

    def test_more_lossy_second_layer_increases_path_loss(self):
        low = [self.layers[0], {**self.layers[1], "loss_tangent": 0.01}]
        high = [self.layers[0], {**self.layers[1], "loss_tangent": 0.2}]
        a = MODULE.simulate_stack(1.2575e9, low, 15)
        b = MODULE.simulate_stack(1.2575e9, high, 15)
        self.assertGreater(b["round_trip_material_path_loss_db"],
                           a["round_trip_material_path_loss_db"])

    def test_interface_reflectivity_is_bounded(self):
        result = MODULE.simulate_stack(1.2575e9, self.layers, 10)
        for row in result["interfaces"]:
            self.assertGreaterEqual(row["power_reflectivity"], 0)
            self.assertLessEqual(row["power_reflectivity"], 1)

    def test_depth_beyond_stack_rejected(self):
        with self.assertRaises(ValueError):
            MODULE.simulate_stack(1.2575e9, self.layers, 30)

    def test_negative_conductivity_rejected(self):
        bad = [{"thickness_m": 10, "epsilon_real": 4, "loss_tangent": 0.01,
                "conductivity_s_m": -0.1}]
        with self.assertRaises(ValueError):
            MODULE.simulate_stack(1e9, bad, 5)

    def test_output_never_claims_detection(self):
        result = MODULE.simulate_stack(1.2575e9, self.layers, 10)
        self.assertIn("not_satellite_echo", result["scientific_status"])

    def test_extreme_frequency_rejected_as_value_error(self):
        with self.assertRaises(ValueError):
            MODULE.simulate_stack(1e308, [{"thickness_m": 1, "epsilon_real": 4,
                "loss_tangent": 0.01}], 1)

    def test_tiny_frequency_rejected_as_value_error(self):
        with self.assertRaises(ValueError):
            MODULE.simulate_stack(5e-324, [{"thickness_m": 1, "epsilon_real": 4,
                "loss_tangent": 0.01}], 1)

    def test_unrepresentable_integer_rejected_as_value_error(self):
        with self.assertRaises(ValueError):
            MODULE.simulate_stack(10**400, [{"thickness_m": 1, "epsilon_real": 4,
                "loss_tangent": 0.01}], 1)

    def test_many_layers_keep_finite_log_domain_return(self):
        # Alternate impedance contrasts to create a very small, but non-zero,
        # transmission product without multiplying it into underflow.
        layers = [{"thickness_m": 0.001, "epsilon_real": 1.0 if i % 2 == 0 else 1e6,
                   "loss_tangent": 0.0} for i in range(800)]
        result = MODULE.simulate_stack(1e6, layers, 0.8,
                                       target_epsilon_real=4.0)
        self.assertIsNotNone(result["idealized_relative_interface_return_db"])
        self.assertTrue(math.isfinite(result["idealized_relative_interface_return_db"]))

    def test_cli_rejects_non_finite_derived_json(self):
        config = {"frequency_hz": 1e308, "target_depth_m": 1,
                  "layers": [{"thickness_m": 1, "epsilon_real": 4,
                              "loss_tangent": 0.01}]}
        with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8") as handle:
            json.dump(config, handle)
            handle.flush()
            proc = subprocess.run([sys.executable, str(SCRIPT), "--input", handle.name],
                                  capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn('"status": "invalid_input"', proc.stderr)

if __name__ == "__main__":
    unittest.main()
