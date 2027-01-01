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

    def test_json_decode_error_is_not_reported_as_network_error(self):
        exc = module.requests.exceptions.JSONDecodeError("bad json", "{", 0)
        self.assertEqual(module.safe_failure_code("brown_u2", exc), "brown_u2_json_parse_error")

    def test_partial_source_results_survive_later_failure(self):
        from unittest.mock import patch
        import os
        import tempfile

        def corona_then_fail(session, targets, outdir, state=None):
            state["confirmed"].append({"layer_id": "fixture", "coverage_status": "pixel_confirmed"})
            state["downloads"].append({"download_status": "downloaded_tiff",
                                       "download_info": {"sha256": "abc", "bytes": 4}})
            raise RuntimeError("private response text must not appear")

        def u2_ok(session, targets, outdir, state=None):
            state["footprint_intersection_count"] = 0
            return {"footprint_intersection_count": 0, "confirmed": state["confirmed"],
                    "downloads": state["downloads"]}

        raw = json.dumps({"sites": [{"center_wgs84": {"latitude": 27.0, "longitude": 31.0},
                                     "target_width_m": 10, "target_height_m": 10}]})
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "SATELLITE_AOI_CONFIG_JSON": raw, "HISTORICAL_OUTPUT_DIR": tmp
        }), patch.object(module, "run_corona", side_effect=corona_then_fail), patch.object(module, "run_u2", side_effect=u2_ok):
            self.assertEqual(module.main(), 1)
            report = json.loads((Path(tmp) / "historical-imagery-report.json").read_text())
        corona = report["sources"]["CORONA_CAST"]
        self.assertEqual(corona["status"], "failed")
        self.assertEqual(len(corona["confirmed"]), 1)
        self.assertEqual(len(corona["downloads"]), 1)
        self.assertEqual(report["downloaded_file_count"], 1)
        self.assertNotIn("private response text", json.dumps(report))
        self.assertEqual(report["sources"]["Brown_U2"]["status"], "completed")

    def test_corona_catalog_falls_back_when_gwc_returns_html(self):
        class Response:
            def __init__(self, content):
                self.content = content
            def raise_for_status(self):
                return None

        xml = (b'<WMT_MS_Capabilities><Capability><Layer>'
               b'<Layer><Name>corona:fixture</Name>'
               b'<LatLonBoundingBox minx="30" miny="26" maxx="32" maxy="28"/>'
               b'</Layer></Layer></Capability></WMT_MS_Capabilities>')

        class Session:
            def __init__(self):
                self.calls = []
            def get(self, url, **kwargs):
                self.calls.append((url, kwargs))
                if len(self.calls) == 1:
                    return Response(b'<html>temporary proxy response</html>')
                return Response(xml)

        session = Session()
        layers = module.corona_catalog(session)
        self.assertEqual(layers, [("fixture", (30.0, 26.0, 32.0, 28.0))])
        self.assertEqual(len(session.calls), 2)
        self.assertEqual(session.calls[1][0], module.WMS)
        self.assertEqual(session.calls[1][1]["params"]["request"], "GetCapabilities")

    def test_corona_gwc_tileset_parser_handles_non_wms_layer_document(self):
        # GWC capabilities are indexed by TileSet/ Layers records, not WMS Layer nodes.
        # Deliberately omit the outer closing tags: the TileSet records remain parseable.
        content = (b'<WMT_MS_Capabilities><TileSet><Layers>corona:fixture</Layers>'
                   b'<BoundingBox SRS="EPSG:4326" minx="20" miny="10" maxx="40" maxy="30"/>'
                   b'</TileSet><TileSet><Layers>corona:fixture</Layers>'
                   b'<BoundingBox SRS="EPSG:4326" minx="30" miny="20" maxx="31" maxy="21"/>'
                   b'</TileSet>')
        layers = module.parse_gwc_capabilities(content)
        self.assertEqual(layers, [("fixture", (30.0, 20.0, 31.0, 21.0))])

    def test_pass_frames_only_returns_matching_frame_family(self):
        names = {"1046-1015df015", "1046-1015df016", "1046-1015da001", "otherdf001"}
        self.assertEqual(module.pass_frames("1046-1015Fore", names),
                         ["1046-1015df015", "1046-1015df016"])
        self.assertEqual(module.pass_frames("1046-1015Aft", names),
                         ["1046-1015da001"])
        self.assertEqual(module.pass_frames("not-a-pass", names), [])

    def test_run_corona_queries_passes_then_matching_frames(self):
        from unittest.mock import patch
        import tempfile
        import requests

        raw = json.dumps({"sites": [{"center_wgs84": {"latitude": 27.0, "longitude": 31.0},
                                     "target_width_m": 10, "target_height_m": 10}]})
        targets = module.targets_from_secret(raw)
        bbox = (30.0, 26.0, 32.0, 28.0)
        catalogue = [("1046-1015Fore", bbox), ("1046-1015Aft", bbox),
                    ("1046-1015df015", bbox), ("1046-1015df016", bbox),
                    ("1046-1015da001", bbox), ("unrelateddf001", bbox)]
        session = requests.Session()
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(module, "corona_catalog", return_value=catalogue), \
             patch.object(module, "corona_layer_has_pixels", side_effect=lambda name, lon, lat, headers: (name, True, None)) as pixel_check, \
             patch.object(module, "wcs_bounded_coverage_params", return_value={"service": "WCS", "subset": ["Lat(27,27.01)", "Long(31,31.01)"]}), \
             patch.object(module, "verified_tiff_download", return_value=(True, {"bytes": 100, "sha256": "fixture"})):
            result = module.run_corona(session, targets, Path(tmp))
        self.assertEqual(result["candidate_pass_count"], 2)
        self.assertEqual(result["pass_pixel_confirmed_count"], 2)
        self.assertEqual(result["frame_candidate_count"], 3)
        self.assertEqual(result["pixel_confirmed_count"], 3)
        self.assertEqual(len(result["downloads"]), 3)
        queried = [call.args[0] for call in pixel_check.call_args_list]
        self.assertIn("1046-1015Fore", queried)
        self.assertIn("1046-1015df015", queried)
        self.assertNotIn("unrelateddf001", queried)


    def test_geotiff_inspection_blocks_identity_affine_with_gcps_or_rpcs(self):
        from unittest.mock import MagicMock, patch
        import rasterio
        from rasterio.crs import CRS
        from rasterio.transform import Affine

        for georef_kind in ("gcps", "rpcs"):
            with self.subTest(georef_kind=georef_kind):
                dataset = MagicMock()
                dataset.__enter__.return_value = dataset
                dataset.__exit__.return_value = None
                dataset.crs = CRS.from_epsg(4326)
                dataset.transform = Affine.identity()
                dataset.gcps = ([object()], CRS.from_epsg(4326)) if georef_kind == "gcps" else ([], None)
                dataset.rpcs = {"LINE_OFF": "1"} if georef_kind == "rpcs" else None

                with patch("rasterio.open", return_value=dataset):
                    result = module.inspect_geotiff_metadata("unused.tif", box(30, 26, 32, 28))

                self.assertEqual(result["status"], "blocked")
                self.assertEqual(result["reason"], "missing_affine_georeferencing")
                self.assertNotIn("target_grid_pixel_centres", result)
                self.assertNotIn("grid_spacing_m_approx", result)
                self.assertEqual(result["scientific_eligibility"], "blocked")

    def test_geotiff_inspection_rejects_singular_affine_transform(self):
        import tempfile
        import numpy as np
        import rasterio
        from rasterio.transform import Affine

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "singular.tif"
            with rasterio.open(path, "w", driver="GTiff", width=20, height=20,
                               count=1, dtype="uint8", crs="EPSG:4326",
                               transform=Affine(0.00002, 0.00002, 31.0,
                                                0.00002, 0.00002, 60.01)) as ds:
                ds.write(np.ones((20, 20), dtype="uint8"), 1)
            result = module.inspect_geotiff_metadata(path, box(30, 59, 32, 61))
        self.assertEqual(result["reason"], "degenerate_affine_transform")
        self.assertEqual(result["scientific_eligibility"], "blocked")

    def test_geotiff_inspection_records_affine_and_correct_rotated_spacing(self):
        import tempfile
        import numpy as np
        import rasterio
        from rasterio.transform import Affine

        transform = Affine(0.00002, 0.00002, 31.0,
                           0.00002, -0.00002, 60.01)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rotated.tif"
            with rasterio.open(path, "w", driver="GTiff", width=20, height=20,
                               count=1, dtype="uint8", crs="EPSG:4326",
                               transform=transform) as ds:
                ds.write(np.ones((20, 20), dtype="uint8"), 1)
            result = module.inspect_geotiff_metadata(path, box(30, 59, 32, 61))
        expected = ((0.00002 * 0.5) ** 2 + 0.00002 ** 2) ** 0.5 * 111320.0
        self.assertEqual(result["affine_transform"], {
            "a": transform.a, "b": transform.b, "c": transform.c,
            "d": transform.d, "e": transform.e, "f": transform.f
        })
        self.assertAlmostEqual(result["grid_spacing_m_approx"]["longitude_direction"],
                               expected, places=3)
        self.assertAlmostEqual(result["grid_spacing_m_approx"]["latitude_direction"],
                               expected, places=3)
        self.assertEqual(result["scientific_eligibility"],
                         "blocked_pending_independent_geolocation_calibration_and_registration_review")

    def test_geotiff_inspection_caps_pixels_before_reading_raster(self):
        import tempfile
        import numpy as np
        import rasterio
        from rasterio.transform import Affine

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "oversized.tif"
            with rasterio.open(path, "w", driver="GTiff", width=2001, height=2000,
                               count=1, dtype="uint8", crs="EPSG:4326",
                               transform=Affine(0.00002, 0, 31.0, 0, -0.00002, 60.01)) as ds:
                ds.write(np.zeros((2000, 2001), dtype="uint8"), 1)
            result = module.inspect_geotiff_metadata(path, box(30, 59, 32, 61))
        self.assertEqual(result["reason"], "raster_pixel_limit_exceeded")
        self.assertEqual(result["pixel_limit"], module.MAX_INSPECTION_PIXELS)
        self.assertGreater(result["raster_pixel_count"], result["pixel_limit"])
        self.assertEqual(result["scientific_eligibility"], "blocked")


if __name__ == "__main__":
    unittest.main()
