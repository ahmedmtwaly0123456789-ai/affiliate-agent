import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "radar_discovery", ROOT / "scripts" / "discover-radar-missions.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

class RadarMissionDiscoveryTests(unittest.TestCase):
    def test_bbox_validation(self):
        self.assertEqual(MODULE.validate_bbox(["30", "25", "31", "26"]), [30.0, 25.0, 31.0, 26.0])
        with self.assertRaises(ValueError):
            MODULE.validate_bbox(["31", "25", "30", "26"])

    def test_wkt_is_closed_and_lon_lat_ordered(self):
        wkt = MODULE.bbox_polygon_wkt([30, 25, 31, 26])
        self.assertEqual(wkt, "POLYGON((30 25, 31 25, 31 26, 30 26, 30 25))")

    def test_nisar_query_requests_validated_products(self):
        url = MODULE.build_nisar_url([30,25,31,26], "2026-01-01", "2026-12-31", "GCOV")
        self.assertIn("dataset=NISAR", url)
        self.assertIn("dataMaturity=VALIDATED", url)
        self.assertIn("processingLevel=GCOV", url)
        self.assertIn("intersectsWith=", url)

    def test_biomass_stac_query(self):
        payload = MODULE.build_biomass_payload([30,25,31,26], "2026-01-01", "2026-12-31")
        self.assertEqual(payload["collections"], ["BiomassLevel1b"])
        self.assertEqual(payload["bbox"], [30,25,31,26])

    def test_metadata_only_and_no_invented_resolution(self):
        def fake_fetch(url, payload=None, token=None):
            if "asf.alaska.edu" in url:
                return {"features": [{"id": "NISAR_TEST", "properties": {"dataMaturity": "VALIDATED"}, "assets": {}}]}
            return {"features": [{"id": "BIOMASS_TEST", "properties": {"productType": "S2_DGM__1S"}, "assets": {}}]}
        result = MODULE.discover([30,25,31,26], "2026-01-01", "2026-12-31", fetcher=fake_fetch)
        self.assertEqual(result["nisar"]["count"], 2)
        self.assertEqual(result["biomass"]["count"], 1)
        self.assertFalse(result["raster_downloaded"])
        self.assertIsNone(result["nisar"]["records"][0]["native_resolution_m"])

    def test_provider_failure_does_not_discard_other_provider(self):
        def fake_fetch(url, payload=None, token=None):
            if "asf.alaska.edu" in url:
                raise RuntimeError("ASF unavailable")
            return {"features": [{"id": "BIOMASS_TEST", "properties": {}}]}
        result = MODULE.discover([30,25,31,26], "2026-01-01", "2026-12-31", fetcher=fake_fetch)
        self.assertEqual(result["nisar"]["count"], 0)
        self.assertEqual(result["biomass"]["count"], 1)
        self.assertIn("NISAR_GCOV", result["provider_errors"])

    def test_dates_must_be_ordered(self):
        with self.assertRaises(ValueError):
            MODULE.validate_dates("2026-12-31", "2026-01-01")

if __name__ == "__main__":
    unittest.main()
