import importlib.util
import math
import unittest
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "scripts" / "geophysics" / "gravity_void_forward.py"
SPEC = importlib.util.spec_from_file_location("gravity_void_forward", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

class GravityVoidForwardTests(unittest.TestCase):
    def model(self, **overrides):
        args = dict(radius_m=2.0, depth_to_center_m=12.0, host_density_kg_m3=2400.0,
                    fill_density_kg_m3=1.2, profile_half_width_m=20.0, station_spacing_m=1.0)
        args.update(overrides)
        return MODULE.simulate_spherical_density_deficit(**args)

    def test_density_deficit_is_negative_and_marked_synthetic(self):
        result = self.model()
        self.assertLess(result["derived"]["central_anomaly_mgal"], 0)
        self.assertEqual(result["status"], "synthetic_forward_model_only")

    def test_profile_is_symmetric(self):
        values = [p["delta_g_mgal"] for p in self.model()["profile"]]
        for left, right in zip(values, reversed(values)):
            self.assertTrue(math.isclose(left, right, rel_tol=1e-12, abs_tol=1e-12))

    def test_deeper_body_has_smaller_central_response(self):
        shallow = self.model(depth_to_center_m=8.0)
        deep = self.model(depth_to_center_m=18.0)
        self.assertGreater(abs(shallow["derived"]["central_anomaly_mgal"]),
                           abs(deep["derived"]["central_anomaly_mgal"]))

    def test_larger_body_has_larger_central_response(self):
        self.assertGreater(abs(self.model(radius_m=2.0)["derived"]["central_anomaly_mgal"]),
                           abs(self.model(radius_m=1.0)["derived"]["central_anomaly_mgal"]))

    def test_rejects_surface_intersection(self):
        with self.assertRaises(ValueError):
            self.model(depth_to_center_m=1.0)

    def test_rejects_non_density_deficit(self):
        with self.assertRaises(ValueError):
            self.model(fill_density_kg_m3=2500.0)

    def test_rejects_excessive_profile(self):
        with self.assertRaises(ValueError):
            self.model(profile_half_width_m=10000, station_spacing_m=0.1)

if __name__ == "__main__":
    unittest.main()
