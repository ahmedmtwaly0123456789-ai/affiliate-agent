import importlib.util
import unittest
from pathlib import Path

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


if __name__ == '__main__':
    unittest.main()
