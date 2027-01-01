import importlib.util
import pathlib
import unittest

path = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "multimodal-satellite-evidence.py"
spec = importlib.util.spec_from_file_location("multimodal_satellite_evidence", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def observation(family, sensor, indicator, key=None, signal=0.5):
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

    def test_sentinel1_grd_and_insar_share_sensor_family_and_are_not_compared_as_independent(self):
        grd = observation("sar_backscatter", "Sentinel-1 IW GRD", "VV_dB", key="same_surface_metric")
        insar = observation("insar_deformation", "Sentinel-1 IW SLC", "LOS_displacement", key="same_surface_metric")
        grd["sensor_family"] = insar["sensor_family"] = "sentinel-1"
        result = module.build_ledger({"observations": [grd, insar]})
        self.assertEqual(result["evidence_families"]["sar_backscatter"]["observations"][0]["sensor_family"], "sentinel-1")
        self.assertEqual(result["evidence_families"]["insar_deformation"]["observations"][0]["sensor_family"], "sentinel-1")
        self.assertEqual(result["cross_sensor_comparisons"][0]["status"], "not_comparable")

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

    def test_observations_without_finite_signals_do_not_count_as_available(self):
        item = observation("optical", "Sentinel-2", "NDVI", signal=None)
        result = module.build_ledger({"observations": [item]})
        family = result["evidence_families"]["optical"]
        self.assertEqual(family["observation_count"], 1)
        self.assertEqual(family["signal_available_observation_count"], 0)
        self.assertEqual(family["status"], "not_available")
        self.assertEqual(result["evidence_family_count"], 0)
        self.assertEqual(result["integration_status"], "insufficient_satellite_evidence")
        self.assertIn("normalized_signal_unavailable", family["observations"][0]["quality_gaps"])

    def test_acquisition_window_and_stable_pair_ids_are_preserved(self):
        left = observation("optical", "S2", "NDVI", key="same_surface_metric", signal=1.0)
        right = observation("sar_backscatter", "S1", "custom", key="same_surface_metric", signal=2.0)
        left["observation_id"] = "optical-001"
        right["observation_id"] = "radar-001"
        left["acquisition_window"] = {"start": "2025-01-01", "end": "2025-01-03"}
        result = module.build_ledger({"observations": [left, right], "temporal_window_hours": 72})
        stored = result["evidence_families"]["optical"]["observations"][0]
        self.assertEqual(stored["acquisition_window"], left["acquisition_window"])
        self.assertEqual(len(result["cross_sensor_comparisons"]), 1)
        comparison = result["cross_sensor_comparisons"][0]
        self.assertEqual(comparison["left_observation_id"], "optical-001")
        self.assertEqual(comparison["right_observation_id"], "radar-001")

    def test_generated_observation_ids_are_stable_under_input_reordering(self):
        a = observation("optical", "S2", "NDVI")
        b = observation("sar_backscatter", "S1", "VV")
        a["source_product"] = "scene-a"
        b["source_product"] = "scene-b"
        one = module.build_ledger({"observations": [a, b]})
        two = module.build_ledger({"observations": [b, a]})
        ids_one = {x["sensor"]: x["observation_id"] for family in one["evidence_families"].values() for x in family["observations"]}
        ids_two = {x["sensor"]: x["observation_id"] for family in two["evidence_families"].values() for x in family["observations"]}
        self.assertEqual(ids_one, ids_two)

    def test_hyp3_processing_provenance_is_preserved_but_never_counted_as_evidence(self):
        product = {
            "method_version": "hyp3-insar-results-v1", "job_id": "job-123",
            "job_status": "SUCCEEDED", "download_performed": True,
            "downloaded_file_count": 1, "downloaded_files": ["wrapped_phase.tif"],
            "product_summary": {"effective_resolution_m": 40, "target_side_m": 10,
                "target_observability": "not_observable_at_target_scale",
                "rasters": [{"file": "wrapped_phase.tif", "pixel_spacing_m": [20, 20]}]}
        }
        result = module.build_ledger({"observations": [], "insar_processing_products": [product]})
        provenance = result["insar_processing_products"]
        self.assertEqual(provenance["product_count"], 1)
        self.assertEqual(provenance["evidence_vote_count"], 0)
        self.assertEqual(provenance["products"][0]["job_id"], "job-123")
        self.assertEqual(result["evidence_family_count"], 0)
        self.assertIsNone(result["fusion_policy"]["cavity_probability"])
        self.assertIsNone(result["fusion_policy"]["depth_estimate_m"])

    def test_unverified_hyp3_result_is_rejected_from_provenance_inventory(self):
        result = module.build_ledger({"observations": [], "insar_processing_products": [{
            "method_version": "hyp3-insar-results-v1", "job_id": "job-123",
            "download_performed": False, "status": "job_not_complete"
        }]})
        self.assertEqual(result["insar_processing_products"]["product_count"], 0)
        self.assertEqual(result["insar_processing_products"]["rejected_records"][0]["reason"],
                         "missing_verified_download_or_job_id")

    def test_stack_validation_is_persisted_as_zero_vote_metadata(self):
        report = {
            "method_version": "hyp3-insar-los-stack-validation-v1",
            "status": "eligible_for_context_time_series_only",
            "pair_count": 2, "rejected_pair_count": 0, "unique_acquisition_count": 3,
            "network_connected": True, "effective_resolution_m": 40,
            "target_scale_observable": False, "pass_direction": "ASCENDING",
            "reference_point": {"x_projected_m": 500000, "y_projected_m": 900},
            "time_series_inversion_performed": False
        }
        result = module.build_ledger({"observations": [], "insar_los_stack_validation": report})
        stack = result["insar_los_stack_validation"]
        self.assertEqual(stack["status"], "eligible_for_context_time_series_only")
        self.assertEqual(stack["evidence_vote_count"], 0)
        self.assertFalse(stack["time_series_inversion_performed"])
        self.assertEqual(result["evidence_family_count"], 0)
        self.assertIsNone(result["fusion_policy"]["cavity_probability"])
        self.assertIsNone(result["fusion_policy"]["depth_estimate_m"])

    def test_invalid_stack_validation_method_is_not_trusted(self):
        result = module.build_ledger({"observations": [], "insar_los_stack_validation": {
            "method_version": "unknown", "status": "eligible_for_target_and_context_time_series",
            "time_series_inversion_performed": False
        }})
        self.assertEqual(result["insar_los_stack_validation"]["status"], "rejected_invalid_report")
        self.assertEqual(result["insar_los_stack_validation"]["evidence_vote_count"], 0)

    def test_unknown_family_is_rejected(self):
        result = module.build_ledger({"observations": [{"family": "thermal_uav"}]})
        self.assertEqual(result["rejected_observations"][0]["reason"], "unsupported_or_missing_family")


if __name__ == "__main__":
    unittest.main()
