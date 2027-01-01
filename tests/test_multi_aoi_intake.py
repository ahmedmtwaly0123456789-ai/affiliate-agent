import importlib.util
import json
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("multi_aoi_intake", ROOT / "scripts/run-sentinel2-multi-aoi-intake.py")
orchestrator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(orchestrator)


class MultiAoiIntakeTests(unittest.TestCase):
    def config(self, sites=None):
        return {
            "sites": sites if sites is not None else [
                {"split_group": "site-a", "bbox": [0, 0, 0.01, 0.01],
                 "center_wgs84": {"latitude": 0.005, "longitude": 0.005},
                 "start_date": "2024-01-01", "end_date": "today"}
            ],
            "max_scenes_per_site": 6, "minimum_scenes": 3,
            "max_cloud_cover_percent": 25, "max_items_per_site": 100
        }

    def test_requires_secret_and_unique_independent_groups(self):
        with self.assertRaisesRegex(ValueError, "secret_missing"):
            orchestrator.parse_config("")
        cfg = self.config([
            {"split_group": "site-a"}, {"split_group": "site-a"}
        ])
        with self.assertRaisesRegex(ValueError, "must_be_unique"):
            orchestrator.parse_config(json.dumps(cfg))

    def test_caps_sites_and_scenes(self):
        cfg = self.config([{"split_group": "site-" + str(i)} for i in range(13)])
        with self.assertRaisesRegex(ValueError, "1_to_12"):
            orchestrator.parse_config(json.dumps(cfg))
        cfg = self.config()
        cfg["max_scenes_per_site"] = 24
        with self.assertRaisesRegex(ValueError, "scene_limits"):
            orchestrator.parse_config(json.dumps(cfg))

    def test_today_is_resolved_to_utc_calendar_date(self):
        self.assertRegex(orchestrator.effective_date("today"), r"^\d{4}-\d{2}-\d{2}$")

    def test_run_reports_without_coordinates_and_handles_insufficient_scenes(self):
        cfg = self.config()
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(orchestrator.DISCOVERY, "discover", return_value={
                "status": "scene_candidates_found", "scenes": [{"item_id": "one"}]
            }):
                report = orchestrator.run_intake(json.dumps(cfg), tmp)
            self.assertEqual(report["status"], "not_ready")
            self.assertEqual(report["successful_site_count"], 0)
            self.assertFalse(report["coordinates_written_to_log"])
            stored = json.loads((Path(tmp) / "intake-run-report.json").read_text())
            self.assertNotIn("center_wgs84", json.dumps(stored))


import tempfile


if __name__ == "__main__":
    unittest.main()
