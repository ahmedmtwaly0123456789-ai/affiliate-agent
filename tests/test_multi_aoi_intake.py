import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("multi_aoi_intake", ROOT / "scripts/run-sentinel2-multi-aoi-intake.py")
orchestrator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(orchestrator)


class MultiAoiIntakeTests(unittest.TestCase):
    def site(self, group="site-a"):
        return {
            "split_group": group,
            "bbox": [0, 0, 0.01, 0.01],
            "center_wgs84": {"latitude": 0.005, "longitude": 0.005},
            "start_date": "2024-01-01", "end_date": "today",
            "target_width_m": 21, "target_height_m": 21
        }

    def config(self, sites=None):
        return {
            "sites": sites if sites is not None else [self.site()],
            "max_scenes_per_site": 6, "minimum_scenes": 3,
            "max_cloud_cover_percent": 25, "max_items_per_site": 100
        }

    def test_requires_secret_and_unique_independent_groups(self):
        with self.assertRaisesRegex(ValueError, "secret_missing"):
            orchestrator.parse_config("")
        cfg = self.config([self.site("site-a"), self.site("site-a")])
        with self.assertRaisesRegex(ValueError, "unique_across_independent"):
            orchestrator.parse_config(json.dumps(cfg))

    def test_caps_sites_scenes_and_patch_centers(self):
        cfg = self.config([self.site("site-" + str(i)) for i in range(13)])
        with self.assertRaisesRegex(ValueError, "1_to_12"):
            orchestrator.parse_config(json.dumps(cfg))
        cfg = self.config()
        cfg["max_scenes_per_site"] = 24
        with self.assertRaisesRegex(ValueError, "scene_limits"):
            orchestrator.parse_config(json.dumps(cfg))
        cfg = self.config()
        cfg["sites"][0]["patch_centers"] = [self.site()["center_wgs84"]] * 9
        with self.assertRaisesRegex(ValueError, "1_to_8"):
            orchestrator.parse_config(json.dumps(cfg))

    def test_rejects_invalid_bbox_and_centers_outside_bbox(self):
        cfg = self.config()
        cfg["sites"][0]["bbox"] = [0.01, 0, 0, 0.01]
        with self.assertRaisesRegex(ValueError, "bbox_must_be_ordered"):
            orchestrator.parse_config(json.dumps(cfg))

        cfg = self.config()
        cfg["sites"][0]["center_wgs84"] = {"latitude": 0.02, "longitude": 0.005}
        with self.assertRaisesRegex(ValueError, "patch_center_outside_site_bbox"):
            orchestrator.parse_config(json.dumps(cfg))

        cfg = self.config()
        cfg["sites"][0]["bbox"] = [0, 0, float("nan"), 0.01]
        with self.assertRaisesRegex(ValueError, "bbox_coordinates_must_be_finite"):
            orchestrator.parse_config(json.dumps(cfg))

    def test_rejects_duplicate_centers_and_invalid_patch_dimensions(self):
        cfg = self.config()
        center = self.site()["center_wgs84"]
        cfg["sites"][0]["patch_centers"] = [center, dict(center)]
        with self.assertRaisesRegex(ValueError, "duplicate_patch_centers"):
            orchestrator.parse_config(json.dumps(cfg))

        cfg = self.config()
        cfg["sites"][0]["patch_width_pixels"] = 257
        with self.assertRaisesRegex(ValueError, "patch_dimensions_must_be_2_to_256"):
            orchestrator.parse_config(json.dumps(cfg))

        cfg = self.config()
        cfg["sites"][0]["patch_height_pixels"] = 1
        with self.assertRaisesRegex(ValueError, "patch_dimensions_must_be_2_to_256"):
            orchestrator.parse_config(json.dumps(cfg))

    def test_validate_only_returns_safe_summary_without_coordinates(self):
        cfg = self.config()
        result = orchestrator.validate_config_only(json.dumps(cfg))
        self.assertEqual(result["status"], "configuration_valid")
        self.assertEqual(result["site_count"], 1)
        self.assertEqual(result["requested_patch_count"], 1)
        self.assertFalse(result["coordinates_written_to_log"])
        self.assertNotIn("bbox", json.dumps(result))
        self.assertNotIn("center_wgs84", json.dumps(result))

    def test_validate_only_rejects_invalid_json(self):
        with self.assertRaises(json.JSONDecodeError):
            orchestrator.validate_config_only('{"sites": [}')

    def test_preflight_rejects_invalid_or_reversed_site_dates(self):
        cfg = self.config()
        cfg["sites"][0]["start_date"] = "2024-13-40"
        with self.assertRaisesRegex(ValueError, "site_dates_must_be_iso_8601"):
            orchestrator.validate_config_only(json.dumps(cfg))
        cfg = self.config()
        cfg["sites"][0]["start_date"] = "2026-12-31"
        cfg["sites"][0]["end_date"] = "2026-01-01"
        with self.assertRaisesRegex(ValueError, "site_start_date_after_end_date"):
            orchestrator.validate_config_only(json.dumps(cfg))

    def test_today_is_resolved_to_utc_calendar_date(self):
        self.assertRegex(orchestrator.effective_date("today"), r"^\d{4}-\d{2}-\d{2}$")

    def test_target_dimensions_are_validated(self):
        cfg = self.config()
        cfg["sites"][0]["target_width_m"] = 21
        cfg["sites"][0]["target_height_m"] = 22
        orchestrator.parse_config(json.dumps(cfg))
        cfg["sites"][0]["target_width_m"] = 0
        with self.assertRaisesRegex(ValueError, "target_width_m_must_be_between_1_and_1000"):
            orchestrator.parse_config(json.dumps(cfg))

    def test_calibration_fallbacks_are_optional(self):
        cfg = self.config()
        parsed, *_ = orchestrator.parse_config(json.dumps(cfg))
        self.assertNotIn("reflectance_scale_factor", parsed)
        self.assertNotIn("reflectance_offset", parsed)
        cfg["reflectance_scale_factor"] = 0.0001
        cfg["reflectance_offset"] = 0.0
        parsed, *_ = orchestrator.parse_config(json.dumps(cfg))
        self.assertEqual(parsed["reflectance_scale_factor"], 0.0001)

    def test_quality_thresholds_are_propagated_and_validated(self):
        cfg = self.config()
        cfg["minimum_valid_pixel_fraction"] = 0.4
        parsed, *_ = orchestrator.parse_config(json.dumps(cfg))
        self.assertEqual(parsed["minimum_valid_pixel_fraction"], 0.4)
        cfg["max_out_of_range_fraction"] = 1.5
        with self.assertRaisesRegex(ValueError, "quality_max_out_of_range_fraction_must_be_0_to_1"):
            orchestrator.parse_config(json.dumps(cfg))

    def test_rejects_zero_minimum_valid_fraction(self):
        cfg = self.config()
        cfg["minimum_valid_pixel_fraction"] = 0.0
        with self.assertRaisesRegex(ValueError, "quality_minimum_valid_pixel_fraction_must_be_positive"):
            orchestrator.parse_config(json.dumps(cfg))

    def test_rejects_invalid_calibration_fallback(self):
        cfg = self.config()
        cfg["reflectance_scale_factor"] = float("nan")
        with self.assertRaisesRegex(ValueError, "reflectance_scale_factor_outside_plausible_range"):
            orchestrator.parse_config(json.dumps(cfg))

    def test_run_reports_without_coordinates_and_handles_insufficient_scenes(self):
        cfg = self.config()
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(orchestrator.DISCOVERY, "discover", return_value={
                "status": "scene_candidates_found", "catalog_complete": True, "scenes": [{"item_id": "one"}]
            }):
                report = orchestrator.run_intake(json.dumps(cfg), tmp)
            self.assertEqual(report["status"], "not_ready")
            self.assertEqual(report["successful_sample_count"], 0)
            self.assertFalse(report["coordinates_written_to_log"])
            stored = json.loads((Path(tmp) / "intake-run-report.json").read_text())
            self.assertNotIn("center_wgs84", json.dumps(stored))


    def test_incomplete_catalog_is_not_ingested_even_when_scene_count_is_sufficient(self):
        cfg = self.config()
        scenes = [
            {"item_id": "a", "acquisition_date": "2026-01-01"},
            {"item_id": "b", "acquisition_date": "2026-02-01"},
            {"item_id": "c", "acquisition_date": "2026-03-01"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(orchestrator.DISCOVERY, "discover", return_value={
                "status": "scene_candidates_found", "catalog_complete": False,
                "pagination_truncated": True, "pagination_remaining": True,
                "requested_item_limit_reached": False, "scenes": scenes,
                "selected_mgrs_tile": "36RXX"
            }):
                with patch.object(orchestrator.INGESTION, "ingest") as ingest_mock:
                    report = orchestrator.run_intake(json.dumps(cfg), tmp)
            self.assertEqual(report["status"], "not_ready")
            self.assertEqual(report["successful_sample_count"], 0)
            self.assertEqual(report["results"][0]["status"], "catalog_incomplete")
            self.assertTrue(report["results"][0]["pagination_truncated"])
            ingest_mock.assert_not_called()

    def test_multiple_patches_from_one_site_keep_one_geographic_group(self):
        cfg = self.config()
        cfg["sites"][0]["patch_centers"] = [
            {"latitude": 0.001 + i * 0.001, "longitude": 0.005} for i in range(4)
        ]
        scenes = [
            {"item_id": "a", "acquisition_date": "2026-01-01"},
            {"item_id": "b", "acquisition_date": "2026-02-01"},
            {"item_id": "c", "acquisition_date": "2026-03-01"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(orchestrator.DISCOVERY, "discover", return_value={
                "status": "scene_candidates_found", "catalog_complete": True, "scenes": scenes, "selected_mgrs_tile": "36RXX"
            }):
                with patch.object(orchestrator.INGESTION, "ingest",
                                  side_effect=lambda path: {"status": "sample_ingested",
                                                            "sample_id": Path(path).stem,
                                                            "scene_count": 3}) as ingest_mock:
                    report = orchestrator.run_intake(json.dumps(cfg), tmp)
            self.assertEqual(report["successful_sample_count"], 4)
            self.assertEqual(report["independent_group_count"], 1)
            self.assertEqual(ingest_mock.call_count, 4)
            self.assertEqual(report["results"][0]["sample_count"], 4)


if __name__ == "__main__":
    unittest.main()
