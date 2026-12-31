import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "satellite_evidence_gate", ROOT / "scripts" / "satellite-evidence-gate.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

class SatelliteEvidenceGateTests(unittest.TestCase):
    def observation(self, role="subsurface_sensitive_radar", resolution=3.0):
        return {
            "observation_id": "nisar-001",
            "sensor": "NISAR L-SAR",
            "product": "GSLC",
            "acquisition_date": "2026-11-01",
            "native_effective_resolution_m": resolution,
            "pixel_spacing_m": 10.0,
            "polarization": ["HH", "HV", "VV"],
            "evidence_role": role,
            "evidence_class": "measured",
            "source_url": "https://example.org/product-metadata",
        }

    def payload(self, observations=None):
        return {
            "target": {"area_m2": 100, "depth_m": 25},
            "observations": observations or [],
            "alternative_hypotheses": ["paleochannel", "surface sediment boundary"],
        }

    def test_100m2_resolution_screen_uses_native_resolution_not_pixel_spacing(self):
        result = MODULE.evaluate(self.payload([self.observation(resolution=3.0)]))
        self.assertEqual(result["scale_eligible_observation_count"], 1)
        self.assertEqual(result["status"], "candidate_anomaly_requires_competing_explanation_review")

    def test_coarse_pixel_spacing_does_not_fail_when_native_resolution_is_suitable(self):
        result = MODULE.evaluate(self.payload([self.observation(resolution=3.0)]))
        self.assertEqual(result["observations"][0]["pixel_spacing_m"], 10.0)
        self.assertEqual(result["observations"][0]["target_scale_screen"], "passes_heuristic_scale_screen")

    def test_10m_native_resolution_fails_100m2_target_screen(self):
        result = MODULE.evaluate(self.payload([self.observation(resolution=10.0)]))
        self.assertEqual(result["status"], "not_observable_at_target_scale_with_supplied_observations")

    def test_optical_only_is_surface_proxy_only(self):
        result = MODULE.evaluate(self.payload([self.observation("optical_surface_proxy", 2.0)]))
        self.assertEqual(result["status"], "surface_proxy_evidence_only")

    def test_deformation_is_not_cavity_detection(self):
        result = MODULE.evaluate(self.payload([self.observation("surface_deformation", 2.0)]))
        self.assertEqual(result["status"], "surface_deformation_evidence_only")
        self.assertFalse(result["observations"][0]["can_establish_cavity_or_depth"])

    def test_missing_metadata_rejected(self):
        obs = self.observation()
        del obs["source_url"]
        with self.assertRaises(ValueError):
            MODULE.evaluate(self.payload([obs]))

    def test_unknown_evidence_role_rejected(self):
        obs = self.observation()
        obs["evidence_role"] = "cavity_confirmed"
        with self.assertRaises(ValueError):
            MODULE.evaluate(self.payload([obs]))

    def test_oversampled_pixel_spacing_is_recorded_but_gate_uses_native_resolution(self):
        obs = self.observation(resolution=10.0)
        obs["pixel_spacing_m"] = 0.1
        result = MODULE.evaluate(self.payload([obs]))
        self.assertEqual(result["observations"][0]["pixel_spacing_m"], 0.1)
        self.assertEqual(result["observations"][0]["target_scale_screen"], "fails_heuristic_scale_screen")

    def test_no_observations_is_explicitly_not_observable(self):
        result = MODULE.evaluate(self.payload())
        self.assertEqual(result["status"], "not_observable_at_target_scale_with_supplied_observations")

if __name__ == "__main__":
    unittest.main()
