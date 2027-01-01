import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sentinel2_discovery", ROOT / "scripts/discover-sentinel2-scenes.py")
discovery = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(discovery)


def feature(item_id, tile="36RXX", day="2026-05-01", cloud=10):
    return {
        "type": "Feature", "id": item_id, "collection": "sentinel-2-l2a",
        "properties": {"datetime": day + "T08:00:00Z", "s2:mgrs_tile": tile,
                       "eo:cloud_cover": cloud, "platform": "sentinel-2a"},
        "assets": {key: {
            "href": "https://example.test/" + item_id + "/" + key + ".tif",
            "raster:bands": [{"scale": 0.0001, "offset": 0.0, "nodata": 0, "data_type": "uint16"}],
        } for key in discovery.REQUIRED_ASSETS + ("SCL",)},
    }


class Sentinel2DiscoveryTests(unittest.TestCase):
    def config(self, root):
        path = root / "aoi.json"
        path.write_text(json.dumps({
            "bbox": [31.0, 27.0, 31.01, 27.01],
            "start_date": "2025-01-01", "end_date": "2026-12-31",
            "max_cloud_cover_percent": 25, "max_items": 50,
            "minimum_scenes_per_tile": 2
        }))
        return path

    def test_selects_best_tile_and_filters_cloud(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = self.config(root)
            response = Mock()
            response.raise_for_status = Mock()
            response.status_code = 200
            response.json.return_value = {"features": [
                feature("a", "36RXX", "2026-05-01", 10),
                feature("b", "36RXX", "2026-04-01", 15),
                feature("c", "36RXY", "2026-05-01", 3),
                feature("cloudy", "36RXX", "2026-03-01", 80),
            ], "links": []}
            session = Mock()
            session.post.return_value = response
            output = discovery.discover(config, root / "out.json", session)
            self.assertEqual(output["selected_mgrs_tile"], "36RXX")
            self.assertEqual(output["selected_scene_count"], 2)
            self.assertTrue(output["minimum_temporal_coverage_met"])
            self.assertTrue(output["catalog_complete"])
            self.assertFalse(output["pagination_remaining"])
            self.assertEqual(output["scenes"][0]["acquisition_date"], "2026-04-01")
            self.assertIn("SCL", output["scenes"][0]["assets"])
            self.assertFalse(output["scenes"][0]["asset_urls_signed"])
            self.assertEqual(output["scenes"][0]["assets"]["B02"]["href"],
                             "https://example.test/b/B02.tif")
            self.assertEqual(output["scenes"][0]["assets"]["B02"]["raster:bands"][0]["scale"], 0.0001)


    def test_rejects_pagination_to_untrusted_host_before_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = self.config(root)
            first = Mock()
            first.raise_for_status = Mock()
            first.status_code = 200
            first.json.return_value = {
                "features": [feature("first")],
                "links": [{"rel": "next", "href": "https://attacker.example/collect", "method": "GET"}]
            }
            session = Mock()
            session.post.return_value = first
            with self.assertRaisesRegex(ValueError, "official_https_host"):
                discovery.discover(config, root / "out.json", session)
            session.get.assert_not_called()

    def test_rejects_http_pagination_link(self):
        with self.assertRaisesRegex(ValueError, "official_https_host"):
            discovery.validate_pagination_href("http://planetarycomputer.microsoft.com/api/stac/v1/search")

    def test_caps_pagination_pages_even_when_provider_repeats_empty_next_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = self.config(root)
            first = Mock()
            first.raise_for_status = Mock()
            first.status_code = 200
            first.json.return_value = {
                "features": [],
                "links": [{"rel": "next", "href": "https://planetarycomputer.microsoft.com/api/stac/v1/search?page=1", "method": "GET"}]
            }
            page = Mock()
            page.raise_for_status = Mock()
            page.status_code = 200
            page.json.return_value = {
                "features": [],
                "links": [{"rel": "next", "href": "https://planetarycomputer.microsoft.com/api/stac/v1/search?page=1", "method": "GET"}]
            }
            session = Mock()
            session.post.return_value = first
            session.get.return_value = page
            output = discovery.discover(config, root / "out.json", session)
            self.assertEqual(output["pages_read"], discovery.MAX_PAGINATION_PAGES)
            self.assertTrue(output["pagination_truncated"])
            self.assertTrue(output["pagination_remaining"])
            self.assertFalse(output["catalog_complete"])
            self.assertEqual(session.get.call_count, discovery.MAX_PAGINATION_PAGES - 1)

    def test_rejects_invalid_bbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text(json.dumps({"bbox": [1, 2, 0, 3], "start_date": "2025-01-01",
                                        "end_date": "2026-01-01"}))
            with self.assertRaisesRegex(ValueError, "invalid_wgs84_bbox"):
                discovery.load_config(path)

    def test_requires_minimum_temporal_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = self.config(root)
            response = Mock()
            response.raise_for_status = Mock()
            response.status_code = 200
            response.json.return_value = {"features": [feature("one")], "links": []}
            session = Mock()
            session.post.return_value = response
            output = discovery.discover(config, root / "out.json", session)
            self.assertFalse(output["minimum_temporal_coverage_met"])

    def test_rejects_missing_required_native_band(self):
        item = feature("bad")
        del item["assets"]["B08"]
        self.assertIsNone(discovery.normalize_item(item))

    def test_preserves_asset_calibration_and_does_not_invent_missing_metadata(self):
        item = feature("calibrated")
        item["assets"]["B02"]["raster:bands"] = [{"scale": 0.0002, "offset": -0.01}]
        normalized = discovery.normalize_item(item)
        self.assertEqual(normalized["assets"]["B02"]["raster:bands"],
                         [{"scale": 0.0002, "offset": -0.01}])
        del item["assets"]["B03"]["raster:bands"]
        normalized = discovery.normalize_item(item)
        self.assertEqual(normalized["assets"]["B03"]["raster:bands"], [])



    def test_catalog_incomplete_when_fetched_items_exceed_cap_without_next_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = self.config(root)
            cfg = json.loads(config.read_text())
            cfg["max_items"] = 150
            config.write_text(json.dumps(cfg))
            first = Mock()
            first.raise_for_status = Mock()
            first.status_code = 200
            first.json.return_value = {
                "features": [feature(f"first-{i}") for i in range(100)],
                "links": [{"rel": "next", "href": "https://planetarycomputer.microsoft.com/api/stac/v1/search?page=2", "method": "GET"}]
            }
            second = Mock()
            second.raise_for_status = Mock()
            second.status_code = 200
            second.json.return_value = {"features": [feature(f"second-{i}") for i in range(100)], "links": []}
            session = Mock()
            session.post.return_value = first
            session.get.return_value = second
            output = discovery.discover(config, root / "out.json", session)
            self.assertEqual(output["pages_read"], 2)
            self.assertTrue(output["requested_item_limit_reached"])
            self.assertFalse(output["pagination_remaining"])
            self.assertFalse(output["catalog_complete"])
            self.assertEqual(len(output["scenes"]), 150)

    def test_catalog_complete_when_fetched_item_count_exactly_matches_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = self.config(root)
            cfg = json.loads(config.read_text())
            cfg["max_items"] = 150
            config.write_text(json.dumps(cfg))
            first = Mock()
            first.raise_for_status = Mock()
            first.status_code = 200
            first.json.return_value = {
                "features": [feature(f"first-{i}") for i in range(100)],
                "links": [{"rel": "next", "href": "https://planetarycomputer.microsoft.com/api/stac/v1/search?page=2", "method": "GET"}]
            }
            second = Mock()
            second.raise_for_status = Mock()
            second.status_code = 200
            second.json.return_value = {"features": [feature(f"second-{i}") for i in range(50)], "links": []}
            session = Mock()
            session.post.return_value = first
            session.get.return_value = second
            output = discovery.discover(config, root / "out.json", session)
            self.assertEqual(output["pages_read"], 2)
            self.assertFalse(output["pagination_remaining"])
            self.assertTrue(output["catalog_complete"])
            self.assertEqual(len(output["scenes"]), 150)

if __name__ == "__main__":
    unittest.main()
