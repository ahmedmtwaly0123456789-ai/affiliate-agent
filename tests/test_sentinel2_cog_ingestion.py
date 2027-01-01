import importlib.util
import unittest
import numpy as np

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sentinel2_cog_ingest", ROOT / "scripts/ingest-sentinel2-cog-windows.py")
ingest = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ingest)


class Sentinel2CogIngestionTests(unittest.TestCase):
    def test_signs_only_unsigned_official_sentinel2_blob_asset(self):
        href = "https://sentinel2l2a01.blob.core.windows.net/sentinel2-l2/path/B02.tif"
        signed = ingest.signed_href(href, "sv=token")
        self.assertEqual(signed, href + "?sv=token")

    def test_rejects_untrusted_asset_host(self):
        with self.assertRaisesRegex(ValueError, "unsigned_sentinel2_blob_url"):
            ingest.signed_href("https://example.test/sentinel2-l2/B02.tif", "sv=token")

    def test_rejects_raw_and_percent_encoded_path_traversal(self):
        base = "https://sentinel2l2a01.blob.core.windows.net"
        for path in (
            "/sentinel2-l2/../other-container/B02.tif",
            "/sentinel2-l2/%2e%2e/other-container/B02.tif",
            "/sentinel2-l2/%252e%252e/other-container/B02.tif",
            "/sentinel2-l2/%2e%2e%2fother-container/B02.tif",
        ):
            with self.subTest(path=path):
                with self.assertRaisesRegex(ValueError, "unsigned_sentinel2_blob_url"):
                    ingest.signed_href(base + path, "sv=token")

    def test_rejects_non_https_asset_url(self):
        with self.assertRaisesRegex(ValueError, "unsigned_sentinel2_blob_url"):
            ingest.signed_href("http://sentinel2l2a01.blob.core.windows.net/sentinel2-l2/B02.tif", "sv=token")

    def test_rejects_pre_signed_or_query_bearing_asset_url(self):
        href = "https://sentinel2l2a01.blob.core.windows.net/sentinel2-l2/B02.tif?sig=attacker"
        with self.assertRaisesRegex(ValueError, "unsigned_sentinel2_blob_url"):
            ingest.signed_href(href, "sv=token")

    def test_rejects_token_control_or_url_delimiters(self):
        href = "https://sentinel2l2a01.blob.core.windows.net/sentinel2-l2/B02.tif"
        for token in ("", "sv=x\nInjected: true", "sv=x#fragment"):
            with self.subTest(token=token):
                with self.assertRaisesRegex(ValueError, "planetary_computer_token_invalid"):
                    ingest.signed_href(href, token)

    def test_scl_window_is_bounded_and_inside_source(self):
        from rasterio.windows import Window
        self.assertTrue(ingest.validate_qa_read_window(Window(0, 0, 128, 128), 256, 256, 256, 256))
        with self.assertRaisesRegex(ValueError, "scl_window_exceeds_safe_read_limit"):
            ingest.validate_qa_read_window(Window(0, 0, 2048, 128), 4096, 4096, 256, 256)
        with self.assertRaisesRegex(ValueError, "scl_window_outside_source_bounds"):
            ingest.validate_qa_read_window(Window(-1, 0, 128, 128), 256, 256, 256, 256)
        with self.assertRaisesRegex(ValueError, "scl_window_outside_source_bounds"):
            ingest.validate_qa_read_window(Window(200, 0, 128, 128), 256, 256, 256, 256)

    def test_remote_gdal_reads_use_bounded_retry_and_timeout_options(self):
        self.assertEqual(ingest.REMOTE_GDAL_OPTIONS["GDAL_HTTP_TIMEOUT"], "30")
        self.assertEqual(ingest.REMOTE_GDAL_OPTIONS["GDAL_HTTP_MAX_RETRY"], "2")
        self.assertEqual(ingest.REMOTE_GDAL_OPTIONS["GDAL_HTTP_MAX_TOTAL_CONNECTIONS"], "4")

    def test_scl_validity_classes_are_explicit_and_exclude_clouds(self):
        self.assertEqual(ingest.VALID_SCL_CLASSES, (2, 4, 5, 6))
        self.assertNotIn(3, ingest.VALID_SCL_CLASSES)
        self.assertNotIn(8, ingest.VALID_SCL_CLASSES)
        self.assertNotIn(9, ingest.VALID_SCL_CLASSES)
        self.assertNotIn(10, ingest.VALID_SCL_CLASSES)
        self.assertNotIn(11, ingest.VALID_SCL_CLASSES)

    def test_band_order_is_native_10m_only(self):
        self.assertEqual(ingest.BANDS, ("B02", "B03", "B04", "B08"))

    def test_target_footprint_is_separate_from_context_window(self):
        from rasterio.crs import CRS
        from rasterio.transform import from_origin
        from rasterio.windows import Window
        geometry = ingest.build_target_context_geometry(1160.0, 840.0, CRS.from_epsg(32631),
            from_origin(1000.0, 1000.0, 10.0, 10.0), Window(0, 0, 32, 32), 32, 32, 10.0, 10.0)
        self.assertEqual(geometry["target_width_m"], 10.0)
        self.assertEqual(geometry["target_height_m"], 10.0)
        self.assertAlmostEqual(geometry["nominal_target_pixel_span"][0], 1.0)
        self.assertAlmostEqual(geometry["nominal_target_pixel_span"][1], 1.0)

    def test_target_footprint_must_fit_inside_context(self):
        from rasterio.crs import CRS
        from rasterio.transform import from_origin
        from rasterio.windows import Window
        with self.assertRaisesRegex(ValueError, "target_footprint_outside_context_window"):
            ingest.build_target_context_geometry(1000.0, 1000.0, CRS.from_epsg(32631),
                from_origin(1000.0, 1000.0, 10.0, 10.0), Window(0, 0, 32, 32), 32, 32, 10.0, 10.0)

    def test_uses_stac_scale_and_offset(self):
        result = ingest.resolve_reflectance_calibration(
            {"raster:bands": [{"scale": 0.0002, "offset": -0.01}]}, {}, "B02")
        self.assertEqual(result["scale"], 0.0002)
        self.assertEqual(result["offset"], -0.01)
        self.assertEqual(result["scale_source"], "stac_raster_bands")

    def test_requires_explicit_fallback_when_stac_values_missing(self):
        with self.assertRaisesRegex(ValueError, "reflectance_scale_missing_for_B02"):
            ingest.resolve_reflectance_calibration({}, {}, "B02")

    def test_uses_and_records_explicit_fallback(self):
        result = ingest.resolve_reflectance_calibration(
            {}, {"reflectance_scale_factor": 0.0001, "reflectance_offset": 0.0}, "B02")
        self.assertEqual(result["scale_source"], "explicit_config_fallback")
        self.assertEqual(result["offset_source"], "explicit_config_fallback")

    def test_rejects_nonfinite_or_implausible_values(self):
        with self.assertRaisesRegex(ValueError, "reflectance_scale_outside_plausible_range_for_B02"):
            ingest.resolve_reflectance_calibration(
                {"raster:bands": [{"scale": float("nan"), "offset": 0.0}]}, {}, "B02")
        with self.assertRaisesRegex(ValueError, "reflectance_offset_outside_plausible_range_for_B02"):
            ingest.resolve_reflectance_calibration(
                {"raster:bands": [{"scale": 0.0001, "offset": 2.0}]}, {}, "B02")

    def test_quality_gate_reports_percentiles_and_valid_fraction(self):
        cube = np.full((2, 4, 4, 4), 0.25, dtype=np.float32)
        mask = np.ones((2, 4, 4), dtype=bool)
        result_mask, report = ingest.validate_reflectance_quality(cube, mask, {})
        self.assertTrue(result_mask.all())
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["scene_reports"][0]["bands"]["B02"]["percentiles"]["p50"], 0.25)

    def test_quality_gate_rejects_excessive_out_of_range_reflectance(self):
        cube = np.full((1, 4, 4, 4), 0.25, dtype=np.float32)
        cube[0, 0, 0, 0] = 2.0
        with self.assertRaisesRegex(ValueError, "reflectance_out_of_range_fraction_exceeds_limit"):
            ingest.validate_reflectance_quality(cube, np.ones((1, 4, 4), dtype=bool), {})

    def test_quality_gate_masks_outliers_and_enforces_coverage(self):
        cube = np.full((1, 4, 4, 4), 0.25, dtype=np.float32)
        cube[0, 0, 0, 0] = 2.0
        mask, report = ingest.validate_reflectance_quality(
            cube, np.ones((1, 4, 4), dtype=bool), {"max_out_of_range_fraction": 0.1})
        self.assertFalse(mask[0, 0, 0])
        self.assertEqual(report["scene_reports"][0]["valid_pixel_count_after_reflectance_gate"], 15)
        with self.assertRaisesRegex(ValueError, "valid_pixel_fraction_below_minimum"):
            ingest.validate_reflectance_quality(
                cube, np.ones((1, 4, 4), dtype=bool),
                {"max_out_of_range_fraction": 0.1, "minimum_valid_pixel_fraction": 0.99})

    def test_quality_gate_rejects_zero_minimum_coverage_threshold(self):
        cube = np.full((1, 4, 2, 2), 0.25, dtype=np.float32)
        mask = np.ones((1, 2, 2), dtype=bool)
        with self.assertRaisesRegex(ValueError, "quality_thresholds_invalid"):
            ingest.validate_reflectance_quality(
                cube, mask, {"minimum_valid_pixel_fraction": 0.0})

    def test_quality_gate_rejects_empty_post_screening_selection(self):
        cube = np.full((1, 4, 2, 2), 2.0, dtype=np.float32)
        mask = np.ones((1, 2, 2), dtype=bool)
        with self.assertRaisesRegex(ValueError, "valid_pixel_fraction_below_minimum"):
            ingest.validate_reflectance_quality(
                cube, mask, {"max_out_of_range_fraction": 1.0})

    def test_quality_gate_rejects_incompatible_shapes(self):
        with self.assertRaisesRegex(ValueError, "quality_tensor_and_mask_shapes_incompatible"):
            ingest.validate_reflectance_quality(np.zeros((2, 4, 4, 4)), np.ones((1, 4, 4)), {})

    def test_error_code_does_not_echo_signed_urls_or_query_tokens(self):
        exc = RuntimeError("GET https://example.test/band.tif?sig=very-secret-token failed")
        code = ingest.safe_error_code(exc)
        self.assertEqual(code, "unexpected_error")
        self.assertNotIn("example.test", code)
        self.assertNotIn("secret", code)

    def test_safe_internal_validation_codes_remain_diagnostic(self):
        self.assertEqual(
            ingest.safe_error_code(ValueError("candidate_missing_SCL_cloud_quality_asset")),
            "candidate_missing_SCL_cloud_quality_asset",
        )
        self.assertEqual(ingest.safe_error_code(ValueError("URL=https://secret.test/?sig=abc")), "validation_error")


if __name__ == "__main__":
    unittest.main()
