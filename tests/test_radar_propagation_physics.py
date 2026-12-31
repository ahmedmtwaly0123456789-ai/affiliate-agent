import importlib.util
import math
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "radar_propagation", ROOT / "scripts" / "radar-propagation-physics.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

class RadarPropagationPhysicsTests(unittest.TestCase):
    def test_lossless_medium_has_zero_attenuation(self):
        self.assertAlmostEqual(MODULE.attenuation_db_per_m(1.2e9, 3.0, 0.0), 0.0, places=10)

    def test_attenuation_increases_with_loss_tangent(self):
        low = MODULE.attenuation_db_per_m(1.2e9, 3.0, 0.001)
        high = MODULE.attenuation_db_per_m(1.2e9, 3.0, 0.01)
        self.assertGreater(high, low)

    def test_conductivity_increases_attenuation(self):
        dry = MODULE.attenuation_db_per_m(1.2e9, 3.0, 0.001, 0.0)
        conductive = MODULE.attenuation_db_per_m(1.2e9, 3.0, 0.001, 0.01)
        self.assertGreater(conductive, dry)

    def test_round_trip_loss_is_twice_one_way_path_loss(self):
        row = MODULE.simulate_depth(1.2e9, 25, 3.0, 0.005)
        self.assertAlmostEqual(row["round_trip_path_loss_db"], 2 * row["one_way_path_loss_db"])

    def test_depth_increases_path_loss(self):
        shallow = MODULE.simulate_depth(1.2e9, 5, 3.0, 0.005)
        deep = MODULE.simulate_depth(1.2e9, 25, 3.0, 0.005)
        self.assertGreater(deep["round_trip_path_loss_db"], shallow["round_trip_path_loss_db"])

    def test_reflectivity_is_bounded(self):
        r = MODULE.power_reflectivity(3 - 0.01j, 1 + 0j)
        self.assertGreaterEqual(r, 0.0)
        self.assertLessEqual(r, 1.0)

    def test_sensitivity_includes_25m_and_no_detection_claim(self):
        result = MODULE.run_sensitivity("NISAR_L")
        for scenario in result["scenario_results"]:
            self.assertIn(25, [row["depth_m"] for row in scenario["depth_results"]])
        self.assertIn("not_detection_model", result["scientific_status"])

    def test_literature_analogue_frequency_is_not_mislabelled_as_mission_frequency(self):
        result = MODULE.run_sensitivity("BIOMASS_P")
        scenario = result["scenario_results"][0]
        self.assertEqual(scenario["scenario_frequency_hz"], 0.5e9)
        self.assertEqual(scenario["mission_center_frequency_hz"], 435e6)
        self.assertNotEqual(scenario["scenario_frequency_hz"], scenario["mission_center_frequency_hz"])
        self.assertIn("not silently replaced", scenario["frequency_note"])
        self.assertEqual(scenario["source_doi"], "10.1029/2002JE001957")

    def test_modelled_attenuation_difference_from_published_value_is_reported(self):
        result = MODULE.run_sensitivity("NISAR_L")
        for scenario in result["scenario_results"]:
            self.assertIsNotNone(scenario["model_minus_reported_attenuation_db_m"])
            self.assertTrue(math.isfinite(scenario["model_minus_reported_attenuation_db_m"]))
            self.assertIn("not a calibration", scenario["attenuation_comparison_note"])

    def test_invalid_frequency_rejected(self):
        with self.assertRaises(ValueError):
            MODULE.attenuation_db_per_m(0, 3.0, 0.01)

    def test_negative_conductivity_rejected(self):
        with self.assertRaises(ValueError):
            MODULE.attenuation_db_per_m(1.2e9, 3.0, 0.01, -1)

if __name__ == "__main__":
    unittest.main()
