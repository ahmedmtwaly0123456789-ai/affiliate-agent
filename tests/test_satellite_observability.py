import importlib.util
import math
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "satellite_observability", ROOT / "scripts" / "satellite-observability.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

class SatelliteObservabilityTests(unittest.TestCase):
    def test_100m2_target_at_10m_resolution_is_below_screen(self):
        result = MODULE.evaluate(100, 10, 10)
        self.assertEqual(result["spatial_sampling_screen"], "below_basic_sampling_screen")
        self.assertAlmostEqual(result["approx_independent_resolution_cells"], 1.0)
        self.assertAlmostEqual(result["equivalent_square_side_m"], 10.0)

    def test_100m2_target_at_2m_resolution_passes_geometry_only(self):
        result = MODULE.evaluate(100, 2, 2)
        self.assertEqual(result["spatial_sampling_screen"], "passes_basic_sampling_screen")
        self.assertAlmostEqual(result["target_width_in_resolution_cells"]["x"], 5.0)
        self.assertEqual(result["depth_detection"], "not_evaluated") if "depth_detection" in result else None

    def test_pixel_spacing_is_not_counted_as_resolution(self):
        result = MODULE.evaluate(100, 20, 22, 10, 10)
        self.assertAlmostEqual(result["approx_independent_resolution_cells"], 100 / 440)
        self.assertAlmostEqual(result["grid_sample_count"]["x"], 1.0)
        self.assertIn("not independent", result["grid_sample_count"]["warning"])

    def test_rejects_invalid_resolution(self):
        with self.assertRaises(ValueError):
            MODULE.evaluate(100, 0, 10)

    def test_rejects_non_finite_values(self):
        with self.assertRaises(ValueError):
            MODULE.evaluate(100, math.inf, 10)

    def test_requires_pixel_spacing_pair(self):
        with self.assertRaises(ValueError):
            MODULE.evaluate(100, 5, 5, pixel_spacing_x_m=2)

if __name__ == "__main__":
    unittest.main()
