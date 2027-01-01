import importlib.util
import json
import unittest
from pathlib import Path
from shapely.geometry import box

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "intake-historical-corona-u2.py"
spec = importlib.util.spec_from_file_location("historical_intake", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class HistoricalIntakeTests(unittest.TestCase):
    def test_secret_is_required(self):
        with self.assertRaisesRegex(ValueError, "SATELLITE_AOI_CONFIG_JSON_secret_missing"):
            module.targets_from_secret("")

    def test_target_geometry_keeps_ten_metre_limit(self):
        raw = json.dumps({"sites": [{"center_wgs84": {"latitude": 27.0, "longitude": 31.0},
                                     "target_width_m": 10, "target_height_m": 10}]})
        targets = module.targets_from_secret(raw)
        self.assertEqual(len(targets), 1)
        self.assertTrue(targets[0]["geom"].is_valid)
        self.assertLess(targets[0]["geom"].area, 0.00001)

    def test_larger_target_is_rejected(self):
        raw = json.dumps({"sites": [{"center_wgs84": {"latitude": 27.0, "longitude": 31.0},
                                     "target_width_m": 10.1, "target_height_m": 10}]})
        with self.assertRaisesRegex(ValueError, "target_dimensions_must_remain_at_most_10m"):
            module.targets_from_secret(raw)

    def test_bbox_overlap_is_only_candidate(self):
        broad = box(30, 26, 32, 28)
        target = box(31, 27, 31.0001, 27.0001)
        self.assertTrue(broad.intersects(target))
        self.assertFalse(hasattr(broad, "pixel_confirmed"))

    def test_tiff_magic_check_rejects_html(self):
        class Response:
            headers = {"Content-Type": "text/html"}
            def raise_for_status(self):
                return None
            def iter_content(self, size):
                yield b"<html>not an image</html>"
        class Session:
            def get(self, *args, **kwargs):
                return Response()
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            ok, reason = module.verified_tiff_download(Session(), "https://example.org/file",
                                                        Path(tmp) / "bad.tif")
        self.assertFalse(ok)
        self.assertEqual(reason, "response_not_verified_tiff")


if __name__ == "__main__":
    unittest.main()
