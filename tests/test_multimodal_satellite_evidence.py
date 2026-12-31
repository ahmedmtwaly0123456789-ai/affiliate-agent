import importlib.util
import pathlib
import unittest

path = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "multimodal-satellite-evidence.py"
spec = importlib.util.spec_from_file_location("multimodal_satellite_evidence", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def observation(family, sensor, indicator, key=None, signal=None):
    return {
        "family": family, "sensor": sensor, "indicator": indicator,
        "acquired_at": "2025-01-01T10:00:00Z", "target_side_m": 10,
        "effective_resolution_m": 2, "pixel_spacing_m": 1,
        "registration_error_m": 0.5, "registration_tolerance_m": 1,
        "processing_consistent": True, "radiometric_consistent": True,
        "quality_status": "adequate", "uncertainty_bounded": True,
        "comparison_key": key, "normalized_signal": signal,
        "source_product": "synthetic-test-fixture"
    }


class MultimodalEvidenceTests(unittest.TestCase):
    def test_optical_indices_are_one_family_not_four_votes(self):
        payload = {"observations": [
            observation("optical", "Sentinel-2", "NDVI"),
            observation("optical", "Sentinel-2", "NDWI"),
            observation("optical", "Sentinel-2", "NDBI"),
            observation("optical", "Sentinel-2", "BSI")
        ]}
        result = module.build_ledger(payload)
        self.assertEqual(result["evidence_family_count"], 1)
        self.assertEqual(result["evidence_families"]["optical"]["observation_count"], 4)
        self.assertEqual(result["evidence_families"]["optical"]["observations"][0]["assessability_status"], "assessable_metadata_complete")

    def test_sar_backscatter_and_insar_are_separate_families(self):
        result = module.build_ledger({"observations": [
            observation("sar_backscatter", "Sentinel-1 IW GRD", "VV_dB"),
            observation("insar_deformation", "Sentinel-1 IW SLC", "LOS_displacement")
        ]})
        self.assertEqual(result["evidence_family_count"], 2)
        self.assertIsNone(result["fusion_policy"]["numeric_fusion_score"])

    def test_missing_native_resolution_is_retained_not_imputed(self):
        item = observation("optical", "Sentinel-2", "NDVI")
        item["effective_resolution_m"] = None
        result = module.build_ledger({"observations": [item]})
        family = result["evidence_families"]["optical"]
        self.assertEqual(family["observation_count"], 1)
        self.assertEqual(family["observations"][0]["assessability_status"], "insufficient_metadata")
        self.assertIn("missing_or_invalid_native_effective_resolution", family["observations"][0]["quality_gaps"])

    def test_pixel_spacing_does_not_replace_effective_resolution(self):
        item = observation("optical", "Sentinel-2", "NDVI")
        item["effective_resolution_m"] = None
        item["pixel_spacing_m"] = 0.5
        result = module.build_ledger({"observations": [item]})
        family = result["evidence_families"]["optical"]
        self.assertEqual(family["observation_count"], 1)
        self.assertEqual(family["observations"][0]["assessability_status"], "insufficient_metadata")

    def test_temporal_recurrence_is_not_counted_as_an_independent_sensor(self):
        result = module.build_ledger({
            "observations": [observation("optical", "Sentinel-2", "NDVI")],
            "temporal_assessment": {"status": "descriptive_multi_temporal_surface_screen",
                                    "period_count": 5, "recurring_surface_contrasts": [{"indicator": "NDVI"}]}
        })
        self.assertEqual(result["evidence_family_count"], 1)
        self.assertEqual(result["temporal_assessment"]["status"], "descriptive_multi_temporal_surface_screen")

    def test_foundation_model_embeddings_are_representation_only(self):
        model = {"model_role": "feature_extractor", "output_type": "embedding",
                 "model_id": "Prithvi-EO-2.0", "checkpoint_id": "tiny-tl",
                 "input_sensor": "HLS", "pretraining_domain": "Earth observation"}
        result = module.build_ledger({"observations": [], "deep_learning": model})
        self.assertEqual(result["deep_learning"]["status"], "representation_only")
        self.assertEqual(result["evidence_family_count"], 0)

    def test_unvalidated_classifier_probability_is_rejected(self):
        model = {"model_role": "classifier", "output_type": "probability",
                 "model_id": "unvalidated-model"}
        result = module.build_ledger({"deep_learning": model})
        self.assertEqual(result["deep_learning"]["status"], "rejected")

    def test_timezone_naive_observation_is_rejected(self):
        item = observation("sar_backscatter", "Sentinel-1", "VV_dB")
        item["acquired_at"] = "2025-01-01T10:00:00"
        result = module.build_ledger({"observations": [item]})
        self.assertEqual(result["evidence_family_count"], 1)
        self.assertEqual(result["evidence_families"]["sar_backscatter"]["observations"][0]["assessability_status"], "insufficient_metadata")

    def test_two_families_enable_surface_evidence_status_without_cavity_claim(self):
        result = module.build_ledger({"observations": [
            observation("optical", "Sentinel-2", "NDVI"),
            observation("sar_backscatter", "Sentinel-1 IW GRD", "VV_dB")
        ]})
        self.assertEqual(result["integration_status"], "multi_family_surface_evidence_available")
        self.assertIsNone(result["fusion_policy"]["cavity_probability"])
        self.assertIsNone(result["fusion_policy"]["depth_estimate_m"])

    def test_missing_native_resolution_is_retained_as_insufficient_metadata(self):
        item = observation("optical", "Sentinel-2", "NDVI")
        item["effective_resolution_m"] = None
        result = module.build_ledger({"observations": [item]})
        family = result["evidence_families"]["optical"]
        self.assertEqual(family["observation_count"], 1)
        self.assertEqual(family["observations"][0]["assessability_status"], "insufficient_metadata")
        self.assertIn("missing_or_invalid_native_effective_resolution", family["observations"][0]["quality_gaps"])

    def test_missing_exact_time_is_retained_as_insufficient_metadata(self):
        item = observation("optical", "Sentinel-2", "NDVI")
        item["acquired_at"] = None
        result = module.build_ledger({"observations": [item]})
        self.assertEqual(result["evidence_family_count"], 1)
        self.assertEqual(result["evidence_families"]["optical"]["observations"][0]["assessability_status"], "insufficient_metadata")
        self.assertIn("exact_acquisition_timestamp_unavailable", result["evidence_families"]["optical"]["observations"][0]["quality_gaps"])

    def test_unknown_family_is_rejected(self):
        result = module.build_ledger({"observations": [{"family": "thermal_uav"}]})
        self.assertEqual(result["rejected_observations"][0]["reason"], "unsupported_or_missing_family")


if __name__ == "__main__":
    unittest.main()
