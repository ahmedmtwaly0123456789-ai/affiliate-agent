import importlib.util
import pathlib
import unittest

path = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "prepare-multimodal-evidence.py"
spec = importlib.util.spec_from_file_location("prepare_multimodal_evidence", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class PrepareMultimodalEvidenceTests(unittest.TestCase):
    def test_preserves_missing_exact_scene_time_and_native_resolution(self):
        report = {
            "aoi": {"target_side_meters": 10},
            "period_results": [{
                "period_id": "p01",
                "period": {"start": "2025-01-01", "end": "2025-03-31"},
                "sentinel2_metadata": {
                    "sensor": "Sentinel-2 L2A", "acquired_at": "2025-01-03T10:00:00Z",
                    "acquisition_window": ["2025-01-01", "2025-03-31"],
                    "native_resolution_by_band_m": {"B02": 10, "B03": 10, "B04": 10, "B08": 10, "B11": 20}
                },
                "sentinel1_metadata": {
                    "sensor": "Sentinel-1 IW GRD", "acquired_at": "2025-01-07T10:00:00Z",
                    "acquisition_window": ["2025-01-01", "2025-03-31"],
                    "native_resolution_range_azimuth_m": {"range": [20.3, 20.5], "azimuth": [22.5, 22.6]}
                },
                "optical": {"target_sampling_status": "insufficient_spatial_sampling", "target_vs_context": {"NDBI": {"robust_z": 2.1}}},
                "radar": {"target_sampling_status": "insufficient_spatial_sampling", "target_vs_context": {"VV_dB": {"robust_z": -1.2}}}
            }]
        }
        result = module.build(report, {"status": "not_observable", "period_count": 1})
        optical = next(x for x in result["observations"] if x["indicator"] == "NDBI")
        radar = next(x for x in result["observations"] if x["indicator"] == "VV_dB")
        self.assertEqual(optical["acquired_at"], "2025-01-03T10:00:00Z")
        self.assertEqual(optical["sensor_family"], "sentinel-2")
        self.assertEqual(radar["sensor_family"], "sentinel-1")
        self.assertTrue(optical["dependency_group"].startswith("sentinel-2:p01:"))
        self.assertTrue(radar["dependency_group"].startswith("sentinel-1:p01:"))
        self.assertEqual(radar["acquired_at"], "2025-01-07T10:00:00Z")
        self.assertNotEqual(optical["acquired_at"], radar["acquired_at"])
        self.assertEqual(optical["effective_resolution_m"], 20)
        self.assertEqual(radar["effective_resolution_m"], [20.5, 22.6])
        self.assertIsNone(radar["registration_error_m"])
        self.assertIn("Exact scene acquisition timestamps", result["adapter_notes"][0])
        self.assertEqual(optical["acquisition_window"], ["2025-01-01", "2025-03-31"])
        self.assertEqual(radar["acquisition_window"], ["2025-01-01", "2025-03-31"])

    def test_accepts_completed_hyp3_inventory_without_turning_it_into_an_observation(self):
        import tempfile, json, os
        product = {
            "method_version": "hyp3-insar-results-v1", "status": "downloaded_and_summarized",
            "job_id": "job-123", "job_status": "SUCCEEDED", "download_performed": True,
            "downloaded_file_count": 2, "downloaded_files": ["wrapped_phase.tif", "corr.tif"],
            "product_summary": {"effective_resolution_m": 40, "target_side_m": 10,
                "target_observability": "not_observable_at_target_scale",
                "rasters": [{"file": "wrapped_phase.tif", "pixel_spacing_m": [20, 20],
                    "target_aoi": {"observability": "not_observable_at_target_scale"}}]}
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", encoding="utf-8", delete=False) as handle:
            json.dump(product, handle)
            path = handle.name
        try:
            result = module.build({"aoi": {"target_side_meters": 10}, "period_results": []}, {}, [path])
        finally:
            os.unlink(path)
        self.assertEqual(result["insar_processing_products"][0]["job_id"], "job-123")
        self.assertEqual(result["insar_processing_products"][0]["product_summary"]["effective_resolution_m"], 40)
        self.assertEqual(result["observations"], [])
        self.assertIn("no deformation signal", result["adapter_notes"][3].lower())

    def test_preserves_insar_stack_validation_without_creating_observation(self):
        import tempfile, json, os
        report = {
            "method_version": "hyp3-insar-los-stack-validation-v1",
            "status": "eligible_for_context_time_series_only",
            "pair_count": 3, "rejected_pair_count": 0, "unique_acquisition_count": 4,
            "network_connected": True, "effective_resolution_m": 40,
            "target_scale_observable": False, "pass_direction": "ASCENDING",
            "reference_point": {"x_projected_m": 500000, "y_projected_m": 900},
            "time_series_inversion_performed": False,
            "scientific_guardrails": ["No inversion performed."]
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", encoding="utf-8", delete=False) as handle:
            json.dump(report, handle)
            path = handle.name
        try:
            result = module.build({"aoi": {"target_side_meters": 10}, "period_results": []}, {},
                                  insar_stack_validation=path)
        finally:
            os.unlink(path)
        self.assertEqual(result["insar_los_stack_validation"]["status"], "eligible_for_context_time_series_only")
        self.assertFalse(result["insar_los_stack_validation"]["target_scale_observable"])
        self.assertEqual(result["insar_los_stack_validation"]["evidence_vote_count"], 0)
        self.assertEqual(result["observations"], [])

    def test_rejects_stack_report_that_claims_inversion_was_performed(self):
        import tempfile, json, os
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", encoding="utf-8", delete=False) as handle:
            json.dump({"method_version": "hyp3-insar-los-stack-validation-v1",
                       "status": "eligible_for_context_time_series_only",
                       "time_series_inversion_performed": True}, handle)
            path = handle.name
        try:
            with self.assertRaisesRegex(ValueError, "Only validation-only"):
                module.build({"period_results": []}, {}, insar_stack_validation=path)
        finally:
            os.unlink(path)

    def test_rejects_hyp3_job_that_was_not_downloaded(self):
        import tempfile, json, os
        product = {"method_version": "hyp3-insar-results-v1", "status": "job_not_complete",
                   "job_id": "job-pending", "download_performed": False}
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", encoding="utf-8", delete=False) as handle:
            json.dump(product, handle)
            path = handle.name
        try:
            with self.assertRaisesRegex(ValueError, "Only explicitly downloaded"):
                module.build({"period_results": []}, {}, [path])
        finally:
            os.unlink(path)

    def test_does_not_invent_native_resolution_if_metadata_absent(self):
        result = module.build({"aoi": {"target_side_meters": 10}, "period_results": [{
            "sentinel2_metadata": {}, "sentinel1_metadata": {},
            "optical": {}, "radar": {}, "period": {}
        }]}, {})
        self.assertIsNone(result["observations"][0]["effective_resolution_m"])
        self.assertIsNone(result["observations"][-1]["effective_resolution_m"])


if __name__ == "__main__":
    unittest.main()
