import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


TIER = load("evidence_tier_t", "evidence_tier.py")
VALIDATOR = load("validate_learning_dataset_t", "validate-learning-dataset.py")
INGEST = load("ingest_s2_t", "ingest-sentinel2-cog-windows.py")
INTAKE = load("intake_t", "run-sentinel2-multi-aoi-intake.py")


class EvidenceTierTests(unittest.TestCase):
    def test_boundaries(self):
        expected = {0: "none", 1: "C", 3: "C", 4: "B", 8: "B", 9: "A", 100: "A"}
        for count, tier in expected.items():
            self.assertEqual(TIER.classify_evidence_tier(count), tier, count)
        with self.assertRaises(ValueError):
            TIER.classify_evidence_tier(-1)

    def test_minimums_and_invalid_tier(self):
        self.assertEqual([TIER.minimum_pixels_for_tier(t) for t in "ABC"], [9, 4, 1])
        with self.assertRaises(ValueError):
            TIER.minimum_pixels_for_tier("D")

    def test_lowest_tier_is_weakest_acquisition(self):
        self.assertEqual(TIER.lowest_tier([12, 9, 5]), "B")
        self.assertEqual(TIER.lowest_tier([9, 1]), "C")
        self.assertEqual(TIER.lowest_tier([]), "none")

    def test_only_tier_a_is_training_eligible(self):
        self.assertEqual([TIER.is_training_eligible(t) for t in ("A", "B", "C", "none")],
                         [True, False, False, False])

    def test_validator_accepts_consistent_tier_c_and_rejects_tampering(self):
        good = {"minimum_valid_native_pixels_inside_target_per_acquisition": 1,
                "target_footprint_valid_native_pixel_count_by_date": [1, 1, 2],
                "evidence_tier": "C", "training_eligible": False}
        self.assertEqual(VALIDATOR.check_target_pixel_provenance([1, 1, 2], good), [])
        forged = dict(good, training_eligible=True)
        self.assertIn("sentinel2_evidence_tier_provenance_mismatch",
                      VALIDATOR.check_target_pixel_provenance([1, 1, 2], forged))
        relabelled = dict(good, evidence_tier="A", training_eligible=True)
        self.assertIn("sentinel2_evidence_tier_provenance_mismatch",
                      VALIDATOR.check_target_pixel_provenance([1, 1, 2], relabelled))
        below = dict(good, minimum_valid_native_pixels_inside_target_per_acquisition=4)
        self.assertIn("sentinel2_target_below_recorded_minimum_native_pixels",
                      VALIDATOR.check_target_pixel_provenance([1, 1, 2], below))

    def test_validator_keeps_nine_pixel_gate_for_legacy_samples(self):
        legacy = {"minimum_valid_native_pixels_inside_target_per_acquisition": 9,
                  "target_footprint_valid_native_pixel_count_by_date": [9, 4]}
        self.assertIn("sentinel2_target_has_fewer_than_9_valid_native_pixels",
                      VALIDATOR.check_target_pixel_provenance([9, 4], legacy))
        self.assertEqual(VALIDATOR.check_target_pixel_provenance(
            [9, 10], dict(legacy, target_footprint_valid_native_pixel_count_by_date=[9, 10])), [])

    def test_ingestion_default_gate_is_unchanged_and_tier_gate_has_own_code(self):
        import numpy as np
        mask = np.ones((2, 4, 4), dtype=bool)
        corners = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]
        with self.assertRaisesRegex(ValueError, "fewer_than_9"):
            INGEST.enforce_minimum_target_pixels(mask, corners, 9)
        with self.assertRaisesRegex(ValueError, "below_minimum_evidence_tier"):
            INGEST.enforce_minimum_target_pixels(mask, corners, 4)
        self.assertEqual(len(INGEST.enforce_minimum_target_pixels(mask, corners, 1)), 2)
        self.assertIn("target_footprint_below_minimum_evidence_tier", INGEST.SAFE_VALIDATION_CODES)
        self.assertEqual(
            INGEST.safe_error_code(ValueError("target_footprint_below_minimum_evidence_tier")),
            "target_footprint_below_minimum_evidence_tier")

    def _intake_config(self, **extra):
        import json
        site = {"split_group": "site-a", "bbox": [0, 0, 0.01, 0.01],
                "center_wgs84": {"latitude": 0.005, "longitude": 0.005},
                "start_date": "2024-01-01", "end_date": "today",
                "target_width_m": 10, "target_height_m": 10}
        site.update(extra)
        return json.dumps({"sites": [site], "max_scenes_per_site": 6, "minimum_scenes": 3,
                           "max_cloud_cover_percent": 25, "max_items_per_site": 100})

    def test_intake_default_is_still_nine_pixels_for_a_10m_target(self):
        with self.assertRaisesRegex(ValueError, "target_footprint_cannot_contain_9_native_sentinel2_pixels"):
            INTAKE.parse_config(self._intake_config())

    def test_intake_tier_b_still_rejects_a_single_native_pixel_target(self):
        with self.assertRaisesRegex(ValueError, "cannot_contain_4_native"):
            INTAKE.parse_config(self._intake_config(minimum_evidence_tier="B"))

    def test_intake_tier_c_is_accepted_only_when_explicitly_requested(self):
        self.assertTrue(INTAKE.parse_config(self._intake_config(minimum_evidence_tier="C")))

    def test_env_default_applies_but_config_value_wins(self):
        import os
        from unittest.mock import patch
        with patch.dict(os.environ, {"MINIMUM_EVIDENCE_TIER": "C"}):
            self.assertTrue(INTAKE.parse_config(self._intake_config()))
        with patch.dict(os.environ, {"MINIMUM_EVIDENCE_TIER": "C"}):
            import json
            cfg = json.loads(self._intake_config())
            cfg["minimum_evidence_tier"] = "A"
            with self.assertRaisesRegex(ValueError, "cannot_contain_9_native"):
                INTAKE.parse_config(json.dumps(cfg))
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MINIMUM_EVIDENCE_TIER", None)
            with self.assertRaisesRegex(ValueError, "cannot_contain_9_native"):
                INTAKE.parse_config(self._intake_config())

    def test_intake_rejects_unknown_tier(self):
        with self.assertRaisesRegex(ValueError, "minimum_evidence_tier_must_be_A_B_or_C"):
            INTAKE.parse_config(self._intake_config(minimum_evidence_tier="Z"))


if __name__ == "__main__":
    unittest.main()
