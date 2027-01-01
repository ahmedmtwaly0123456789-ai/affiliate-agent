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

    def test_does_not_invent_native_resolution_if_metadata_absent(self):
        result = module.build({"aoi": {"target_side_meters": 10}, "period_results": [{
            "sentinel2_metadata": {}, "sentinel1_metadata": {},
            "optical": {}, "radar": {}, "period": {}
        }]}, {})
        self.assertIsNone(result["observations"][0]["effective_resolution_m"])
        self.assertIsNone(result["observations"][-1]["effective_resolution_m"])


if __name__ == "__main__":
    unittest.main()
