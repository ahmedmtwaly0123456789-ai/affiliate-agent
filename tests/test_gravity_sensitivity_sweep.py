import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORWARD_PATH = ROOT / "scripts" / "geophysics" / "gravity_void_forward.py"
SWEEP_PATH = ROOT / "scripts" / "geophysics" / "gravity_sensitivity_sweep.py"

forward_spec = importlib.util.spec_from_file_location("gravity_void_forward", FORWARD_PATH)
forward_module = importlib.util.module_from_spec(forward_spec)
import sys
sys.modules[forward_spec.name] = forward_module
forward_spec.loader.exec_module(forward_module)

sweep_spec = importlib.util.spec_from_file_location("gravity_sensitivity_sweep", SWEEP_PATH)
sweep_module = importlib.util.module_from_spec(sweep_spec)
sys.modules[sweep_spec.name] = sweep_module
sweep_spec.loader.exec_module(sweep_module)


class GravitySensitivitySweepTests(unittest.TestCase):
    def sweep(self, **overrides):
        args = dict(
            radii_m=[0.5, 1.0],
            depths_to_top_m=[10.0, 20.0, 25.0],
            host_densities_kg_m3=[2200.0],
            fill_densities_kg_m3=[1.2, 1000.0],
            illustrative_noise_floors_mgal=[0.001, 0.01],
        )
        args.update(overrides)
        return sweep_module.run_sensitivity_sweep(**args)

    def test_scenario_count_and_status(self):
        result = self.sweep()
        self.assertEqual(result["scenario_count"], 12)
        self.assertEqual(result["status"], "synthetic_sensitivity_analysis_only")
        self.assertTrue(all(row["status"] == "synthetic_scenario_not_field_detection"
                            for row in result["scenarios"]))

    def test_deeper_target_has_smaller_response_for_same_body(self):
        rows = self.sweep(radii_m=[1.0], depths_to_top_m=[10.0, 20.0, 25.0],
                          fill_densities_kg_m3=[1.2])["scenarios"]
        values = [row["absolute_central_anomaly_mgal"] for row in rows]
        self.assertGreater(values[0], values[1])
        self.assertGreater(values[1], values[2])

    def test_larger_body_has_larger_response(self):
        rows = self.sweep(radii_m=[0.5, 1.0], depths_to_top_m=[20.0],
                          fill_densities_kg_m3=[1.2])["scenarios"]
        self.assertGreater(rows[1]["absolute_central_anomaly_mgal"],
                           rows[0]["absolute_central_anomaly_mgal"])

    def test_air_filled_has_larger_deficit_than_water_filled(self):
        rows = self.sweep(radii_m=[1.0], depths_to_top_m=[20.0],
                          fill_densities_kg_m3=[1.2, 1000.0])["scenarios"]
        self.assertGreater(rows[0]["absolute_central_anomaly_mgal"],
                           rows[1]["absolute_central_anomaly_mgal"])

    def test_stricter_noise_floor_reduces_above_floor_flag(self):
        row = self.sweep(radii_m=[1.0], depths_to_top_m=[20.0],
                         fill_densities_kg_m3=[1.2])["scenarios"][0]
        comparisons = {item["illustrative_noise_floor_mgal"]: item["above_floor_in_ideal_model"]
                       for item in row["threshold_comparisons"]}
        self.assertGreaterEqual(comparisons[0.001], comparisons[0.01])

    def test_rejects_fill_not_less_dense_than_host(self):
        with self.assertRaises(ValueError):
            self.sweep(host_densities_kg_m3=[1000.0], fill_densities_kg_m3=[1200.0])

    def test_rejects_empty_or_nonpositive_ranges(self):
        with self.assertRaises(ValueError):
            self.sweep(radii_m=[])
        with self.assertRaises(ValueError):
            self.sweep(depths_to_top_m=[0.0])


if __name__ == "__main__":
    unittest.main()
