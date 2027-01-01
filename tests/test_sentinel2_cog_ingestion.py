import importlib.util
import unittest

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sentinel2_cog_ingest", ROOT / "scripts/ingest-sentinel2-cog-windows.py")
ingest = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ingest)


class Sentinel2CogIngestionTests(unittest.TestCase):
    def test_signs_https_url_without_replacing_existing_query(self):
        signed = ingest.signed_href("https://example.test/band.tif?foo=bar", "sv=token")
        self.assertEqual(signed, "https://example.test/band.tif?foo=bar&sv=token")

    def test_signs_https_url_without_query(self):
        signed = ingest.signed_href("https://example.test/band.tif", "sv=token")
        self.assertEqual(signed, "https://example.test/band.tif?sv=token")

    def test_rejects_non_https_asset_url(self):
        with self.assertRaisesRegex(ValueError, "must_be_https"):
            ingest.signed_href("http://example.test/band.tif", "sv=token")

    def test_scl_validity_classes_are_explicit_and_exclude_clouds(self):
        self.assertEqual(ingest.VALID_SCL_CLASSES, (2, 4, 5, 6))
        self.assertNotIn(3, ingest.VALID_SCL_CLASSES)
        self.assertNotIn(8, ingest.VALID_SCL_CLASSES)
        self.assertNotIn(9, ingest.VALID_SCL_CLASSES)
        self.assertNotIn(10, ingest.VALID_SCL_CLASSES)
        self.assertNotIn(11, ingest.VALID_SCL_CLASSES)

    def test_band_order_is_native_10m_only(self):
        self.assertEqual(ingest.BANDS, ("B02", "B03", "B04", "B08"))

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
