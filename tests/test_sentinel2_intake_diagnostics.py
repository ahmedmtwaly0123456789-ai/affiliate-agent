import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    'sentinel2_multi_aoi_intake',
    ROOT / 'scripts' / 'run-sentinel2-multi-aoi-intake.py',
)
intake = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(intake)


class Sentinel2IntakeDiagnosticsTests(unittest.TestCase):
    def test_catalogue_json_error_is_not_misclassified_as_request_error(self):
        exc = intake.DISCOVERY.requests.exceptions.JSONDecodeError('bad json', '{', 0)
        self.assertEqual(intake.safe_discovery_error_code(exc), 'catalogue_json_response_invalid')

    def test_catalogue_transport_error_has_bounded_code(self):
        exc = intake.DISCOVERY.requests.ConnectionError('https://example.test/private?sig=secret')
        self.assertEqual(intake.safe_discovery_error_code(exc), 'catalogue_request_error')

    def test_unrecognized_catalogue_validation_error_is_redacted(self):
        exc = ValueError('private url https://example.test/?token=secret')
        self.assertEqual(intake.safe_discovery_error_code(exc), 'catalogue_validation_error')

    def test_known_catalogue_validation_error_is_preserved(self):
        exc = ValueError('stac_redirects_are_not_followed')
        self.assertEqual(intake.safe_discovery_error_code(exc), 'stac_redirects_are_not_followed')


    def test_product_metadata_calibration_reads_baseline_04_offsets(self):
        xml = """<root><BOA_QUANTIFICATION_VALUE>10000</BOA_QUANTIFICATION_VALUE>
        <BOA_ADD_OFFSET_VALUES_LIST>
        <BOA_ADD_OFFSET band_id="1">-1000</BOA_ADD_OFFSET>
        <BOA_ADD_OFFSET band_id="2">-1000</BOA_ADD_OFFSET>
        <BOA_ADD_OFFSET band_id="3">-1000</BOA_ADD_OFFSET>
        <BOA_ADD_OFFSET band_id="7">-1000</BOA_ADD_OFFSET>
        </BOA_ADD_OFFSET_VALUES_LIST></root>"""
        calibration = intake.INGESTION.parse_product_reflectance_calibration(xml, "04.00")
        self.assertAlmostEqual(calibration["B02"]["scale"], 0.0001)
        self.assertAlmostEqual(calibration["B02"]["offset"], -0.1)
        self.assertAlmostEqual(calibration["B08"]["offset"], -0.1)

    def test_product_metadata_pre_04_has_zero_offset(self):
        xml = "<root><BOA_QUANTIFICATION_VALUE>10000</BOA_QUANTIFICATION_VALUE></root>"
        calibration = intake.INGESTION.parse_product_reflectance_calibration(xml, "03.01")
        self.assertAlmostEqual(calibration["B02"]["scale"], 0.0001)
        self.assertEqual(calibration["B02"]["offset"], 0.0)

    def test_product_metadata_baseline_04_requires_offsets(self):
        xml = "<root><BOA_QUANTIFICATION_VALUE>10000</BOA_QUANTIFICATION_VALUE></root>"
        with self.assertRaisesRegex(ValueError, "product_metadata_boa_offset_missing_for_required_band"):
            intake.INGESTION.parse_product_reflectance_calibration(xml, "04.00")

    def test_product_metadata_baseline_04_requires_each_selected_band_offset(self):
        xml = """<root><BOA_QUANTIFICATION_VALUE>10000</BOA_QUANTIFICATION_VALUE>
        <BOA_ADD_OFFSET_VALUES_LIST>
        <BOA_ADD_OFFSET band_id="1">-1000</BOA_ADD_OFFSET>
        <BOA_ADD_OFFSET band_id="2">-1000</BOA_ADD_OFFSET>
        <BOA_ADD_OFFSET band_id="3">-1000</BOA_ADD_OFFSET>
        </BOA_ADD_OFFSET_VALUES_LIST></root>"""
        with self.assertRaisesRegex(ValueError, "product_metadata_boa_offset_missing_for_required_band"):
            intake.INGESTION.parse_product_reflectance_calibration(xml, "04.00")

    def test_product_metadata_calibration_takes_precedence_over_missing_stac_scale(self):
        product = {"B02": {"scale": 0.0001, "offset": -0.1,
                           "scale_source": "product_metadata_boa_quantification",
                           "offset_source": "product_metadata_boa_add_offset"}}
        result = intake.INGESTION.resolve_reflectance_calibration(
            {"raster:bands": []}, {}, "B02", product
        )
        self.assertAlmostEqual(result["scale"], 0.0001)
        self.assertAlmostEqual(result["offset"], -0.1)

    def test_ingest_creates_and_reuses_http_session_for_product_metadata(self):
        ingestion = intake.INGESTION
        fake_session = object()
        captured = {}
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            candidate_path = root / "candidates.json"
            output_path = root / "output"
            assets = {band: {"href": "https://example.invalid/" + band} for band in ingestion.BANDS}
            assets["SCL"] = {"href": "https://example.invalid/SCL"}
            candidate_path.write_text(json.dumps({
                "scenes": [{"assets": assets, "product_metadata": {"href": "https://example.invalid/metadata.xml"}}],
                "selected_mgrs_tile": "test-tile",
            }), encoding="utf-8")

            def capture_product_metadata(item, token, session):
                captured["metadata_session"] = session
                raise ValueError("stop_after_session_assertion")

            with (
                patch.object(ingestion, "load_config", return_value=(
                    root / "config.json", {}, 0.0, 0.0, 2, 2, "test-group",
                    candidate_path, output_path
                )),
                patch.object(ingestion.requests, "Session", return_value=fake_session),
                patch.object(ingestion, "request_sas_token", side_effect=lambda session: (
                    captured.setdefault("token_session", session) and ("test-token", None)
                )),
                patch.object(ingestion, "fetch_product_reflectance_calibration",
                             side_effect=capture_product_metadata),
            ):
                with self.assertRaisesRegex(ValueError, "stop_after_session_assertion"):
                    ingestion.ingest(root / "config.json")

        self.assertIs(captured["token_session"], fake_session)
        self.assertIs(captured["metadata_session"], fake_session)

    def test_target_footprint_counts_native_pixel_centres_inside_polygon(self):
        mask = __import__("numpy").ones((2, 4, 4), dtype=bool)
        corners = [[0, 0], [3, 0], [3, 3], [0, 3]]
        self.assertEqual(
            intake.INGESTION.count_valid_pixels_inside_target(mask, corners),
            [9, 9],
        )

    def test_target_footprint_rejects_fewer_than_nine_valid_native_pixels(self):
        np = __import__("numpy")
        mask = np.ones((2, 4, 4), dtype=bool)
        mask[:, 0, 0] = False
        corners = [[0, 0], [3, 0], [3, 3], [0, 3]]
        self.assertEqual(
            intake.INGESTION.count_valid_pixels_inside_target(mask, corners),
            [8, 8],
        )
        with self.assertRaisesRegex(
            ValueError, "target_footprint_has_fewer_than_9_valid_native_pixels"
        ):
            intake.INGESTION.enforce_minimum_target_pixels(mask, corners, 9)

    def test_target_footprint_does_not_count_context_pixels_outside_target(self):
        np = __import__("numpy")
        mask = np.ones((1, 5, 5), dtype=bool)
        corners = [[1, 1], [3, 1], [3, 3], [1, 3]]
        self.assertEqual(
            intake.INGESTION.count_valid_pixels_inside_target(mask, corners),
            [4],
        )

    def test_10m_target_fails_preflight_for_nine_native_sentinel2_pixels(self):
        config = {
            "sites": [{
                "split_group": "test-aoi",
                "start_date": "2017-01-01",
                "bbox": [-1, -1, 1, 1],
                "center_wgs84": {"latitude": 0, "longitude": 0},
                "target_width_m": 10,
                "target_height_m": 10,
            }],
        }
        with self.assertRaisesRegex(
            ValueError, "target_footprint_cannot_contain_9_native_sentinel2_pixels"
        ):
            intake.parse_config(json.dumps(config))

    def test_target_larger_than_two_native_pixels_per_axis_passes_upper_bound(self):
        config = {
            "sites": [{
                "split_group": "test-aoi",
                "start_date": "2017-01-01",
                "bbox": [-1, -1, 1, 1],
                "center_wgs84": {"latitude": 0, "longitude": 0},
                "target_width_m": 21,
                "target_height_m": 21,
            }],
        }
        parsed = intake.parse_config(json.dumps(config))
        self.assertEqual(parsed[0]["sites"][0]["target_width_m"], 21)

    def test_catalogue_item_limit_allows_2000(self):
        config = {
            "max_items_per_site": 2000,
            "sites": [{
                "split_group": "test-aoi",
                "start_date": "2017-01-01",
                "bbox": [-1, -1, 1, 1],
                "center_wgs84": {"latitude": 0, "longitude": 0},
                "target_width_m": 21, "target_height_m": 21,
            }],
        }
        self.assertEqual(intake.parse_config(__import__("json").dumps(config))[4], 2000)

    def test_catalogue_item_limit_rejects_above_2000(self):
        config = {
            "max_items_per_site": 2001,
            "sites": [{
                "split_group": "test-aoi",
                "start_date": "2017-01-01",
                "bbox": [-1, -1, 1, 1],
                "center_wgs84": {"latitude": 0, "longitude": 0},
                "target_width_m": 21, "target_height_m": 21,
            }],
        }
        with self.assertRaisesRegex(ValueError, "max_items_per_site_must_be_1_to_2000"):
            intake.parse_config(__import__("json").dumps(config))


if __name__ == '__main__':
    unittest.main()
