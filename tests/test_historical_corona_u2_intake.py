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

    def test_wcs_axis_labels_are_discovered_case_sensitively(self):
        xml = b'''<wcs:CoverageDescriptions xmlns:wcs="http://www.opengis.net/wcs/2.0"
          xmlns:gml="http://www.opengis.net/gml/3.2">
          <gml:Envelope srsName="urn:ogc:def:crs:EPSG::4326" axisLabels="Lat Long">
            <gml:lowerCorner>26 30</gml:lowerCorner>
            <gml:upperCorner>28 32</gml:upperCorner>
          </gml:Envelope></wcs:CoverageDescriptions>'''
        self.assertEqual(module.parse_wcs_axis_labels(xml), ("Lat", "Long"))

    def test_wcs_axis_labels_reject_unknown_axes(self):
        xml = b'''<gml:Envelope xmlns:gml="http://www.opengis.net/gml/3.2"
          axisLabels="northing easting"><gml:lowerCorner>0 0</gml:lowerCorner>
          <gml:upperCorner>1 1</gml:upperCorner></gml:Envelope>'''
        with self.assertRaisesRegex(ValueError, "wcs_lat_lon_axis_labels_unavailable"):
            module.parse_wcs_axis_labels(xml)

    def test_wcs_subset_uses_described_axis_labels_and_small_buffer(self):
        from unittest.mock import patch
        from shapely.geometry import box
        xml = b'''<gml:Envelope xmlns:gml="http://www.opengis.net/gml/3.2"
          axisLabels="Lat Long"><gml:lowerCorner>26 30</gml:lowerCorner>
          <gml:upperCorner>28 32</gml:upperCorner></gml:Envelope>'''
        class Response:
            content = xml
            def raise_for_status(self): return None
        class Session:
            def get(self, *args, **kwargs): return Response()
        params = module.wcs_bounded_coverage_params(Session(), "fixture", box(31, 27, 31.0001, 27.0001))
        self.assertEqual(params["coverageId"], "corona__fixture")
        self.assertEqual(params["subset"][0].split("(")[0], "Lat")
        self.assertEqual(params["subset"][1].split("(")[0], "Long")
        self.assertLess(float(params["subset"][0].split("(")[1].split(",")[1].rstrip(")")) -
                        float(params["subset"][0].split("(")[1].split(",")[0]), 0.02)

    def test_geotiff_metadata_inspection_reports_grid_but_never_eligibility(self):
        import tempfile
        import numpy as np
        import rasterio
        from rasterio.transform import from_origin
        from shapely.geometry import box
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixture.tif"
            transform = from_origin(-0.0002, 0.0002, 0.00002, 0.00002)
            with rasterio.open(path, "w", driver="GTiff", width=20, height=20, count=1,
                               dtype="uint8", crs="EPSG:4326", transform=transform, nodata=0) as ds:
                ds.write(np.ones((20, 20), dtype="uint8"), 1)
            target = box(-0.00005, -0.00005, 0.00005, 0.00005)
            result = module.inspect_geotiff_metadata(path, target)
        self.assertEqual(result["status"], "metadata_present_accuracy_unverified")
        self.assertEqual(result["crs"], "EPSG:4326")
        self.assertEqual(result["target_grid_pixel_centres"], 36)
        self.assertEqual(result["target_non_nodata_grid_centres"], 36)
        self.assertEqual(set(result["affine_transform"]), {"a", "b", "c", "d", "e", "f"})
        self.assertFalse(result["native_resolution_verified"])
        self.assertFalse(result["positional_accuracy_verified"])
        self.assertEqual(result["scientific_eligibility"],
                         "blocked_pending_independent_geolocation_calibration_and_registration_review")


    def test_geotiff_metadata_blocks_missing_and_singular_affines_but_accepts_rotated(self):
        import tempfile
        import numpy as np
        import rasterio
        from rasterio.transform import Affine
        with tempfile.TemporaryDirectory() as tmp:
            target = box(30, 26, 32, 28)
            missing = Path(tmp) / "missing.tif"
            with rasterio.open(missing, "w", driver="GTiff", width=10, height=10, count=1,
                               dtype="uint8", crs="EPSG:4326") as ds:
                ds.write(np.ones((10, 10), dtype="uint8"), 1)
            singular = Path(tmp) / "singular.tif"
            with rasterio.open(singular, "w", driver="GTiff", width=10, height=10, count=1,
                               dtype="uint8", crs="EPSG:4326",
                               transform=Affine(0.00002, 0.00002, 30, 0.00002, 0.00002, 27)) as ds:
                ds.write(np.ones((10, 10), dtype="uint8"), 1)
            rotated = Path(tmp) / "rotated.tif"
            with rasterio.open(rotated, "w", driver="GTiff", width=10, height=10, count=1,
                               dtype="uint8", crs="EPSG:4326",
                               transform=Affine(0, -0.00002, 31, 0.00002, 0, 27)) as ds:
                ds.write(np.ones((10, 10), dtype="uint8"), 1)
            self.assertEqual(module.inspect_geotiff_metadata(missing, target)["reason"],
                             "missing_affine_georeferencing")
            self.assertEqual(module.inspect_geotiff_metadata(singular, target)["reason"],
                             "degenerate_affine_transform")
            rotated_result = module.inspect_geotiff_metadata(rotated, target)
            self.assertEqual(rotated_result["status"], "metadata_present_accuracy_unverified")
            self.assertFalse(rotated_result["positional_accuracy_verified"])

    def test_shared_corona_frame_keeps_distinct_target_subset_files(self):
        from unittest.mock import patch
        import tempfile
        import requests
        raw = json.dumps({"sites": [{"patch_centers": [
            {"latitude": 27.0, "longitude": 31.0},
            {"latitude": 27.002, "longitude": 31.002}],
            "target_width_m": 10, "target_height_m": 10}]})
        targets = module.targets_from_secret(raw)
        catalogue = [("1046-1015Fore", (30.0, 26.0, 32.0, 28.0)),
                     ("1046-1015df015", (30.0, 26.0, 32.0, 28.0))]
        def write_tiff(session, url, path):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"II*\\x00fixture")
            return True, {"bytes": 11, "sha256": "fixture"}
        session = requests.Session()
        with tempfile.TemporaryDirectory() as tmp, \\
             patch.object(module, "corona_catalog", return_value=catalogue), \\
             patch.object(module, "corona_layer_has_pixels",
                          side_effect=lambda name, lon, lat, headers: (name, True, None)), \\
             patch.object(module, "wcs_bounded_coverage_params",
                          return_value={"service": "WCS", "subset": ["Lat(27,27.01)", "Long(31,31.01)"]}), \\
             patch.object(module, "verified_tiff_download", side_effect=write_tiff), \\
             patch.object(module, "inspect_geotiff_metadata",
                          return_value={"status": "blocked", "scientific_eligibility": "blocked"}):
            result = module.run_corona(session, targets, Path(tmp))
        files = [r["artifact_relative_path"] for r in result["downloads"]]
        self.assertEqual(len(files), 2)
        self.assertEqual(len(set(files)), 2)
        self.assertTrue(all(Path(tmp, "corona", Path(f).name).exists() for f in files))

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


if __name__ == "__main__":
    unittest.main()
