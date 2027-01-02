import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "discover-free-high-resolution-archives.py"
SPEC = importlib.util.spec_from_file_location("free_archive_discovery", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class FakeResponse:
    status_code = 200

    def json(self):
        return {
            "archives": [
                {
                    "archiveId": "free-1", "provider": "SATELLOGIC",
                    "openData": True, "priceForOneSquareKm": 0,
                    "gsd": 0.99, "overlapRatio": 1.0,
                    "captureTimestamp": "2026-01-01T00:00:00Z",
                },
                {
                    "archiveId": "paid-1", "provider": "SATELLOGIC",
                    "openData": False, "priceForOneSquareKm": 2,
                    "gsd": 0.7,
                },
                {
                    "archiveId": "coarse-1", "provider": "SATELLOGIC",
                    "openData": True, "priceForOneSquareKm": 0,
                    "gsd": 10,
                },
                {
                    "archiveId": "other-provider", "provider": "PLANET",
                    "openData": True, "priceForOneSquareKm": 0,
                    "gsd": 0.5,
                },
            ],
            "nextPage": None,
        }


class FakeSession:
    def __init__(self):
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return FakeResponse()


class FreeArchiveDiscoveryTests(unittest.TestCase):
    def test_private_target_polygon_preserves_southern_and_western_signs(self):
        wkt = MODULE.target_polygon_wkt(
            {"latitude": -27.0, "longitude": -31.0}, 10, 10
        )
        self.assertIn("-27.", wkt)
        self.assertIn("-31.", wkt)
        self.assertTrue(wkt.startswith("POLYGON (("))

    def test_config_uses_exact_target_dimensions_not_context_bbox(self):
        targets = MODULE.load_targets(
            '{"start_date":"2024-01-01","end_date":"today","sites":['
            '{"center_wgs84":{"latitude":27.1,"longitude":31.2},'
            '"target_width_m":10,"target_height_m":10}]}'
        )
        self.assertEqual(len(targets), 1)
        self.assertEqual(targets[0]["target_width_m"], 10)
        self.assertEqual(targets[0]["target_height_m"], 10)
        self.assertNotIn("bbox", targets[0])

    def test_only_free_suitable_satellogic_open_data_is_retained(self):
        session = FakeSession()
        target = {
            "wkt": "POLYGON ((31 27, 31.1 27, 31.1 27.1, 31 27.1, 31 27))",
            "from_date": "2024-01-01T00:00:00+00:00",
            "to_date": "2026-12-31T00:00:00+00:00",
        }
        matches, count = MODULE.search_one_target(session, "dummy-key", target)
        self.assertEqual(count, 4)
        self.assertEqual([item["archive_id"] for item in matches], ["free-1"])
        self.assertEqual(len(session.calls), 1)
        self.assertEqual(session.calls[0][1]["json"]["openData"], True)
        self.assertEqual(session.calls[0][1]["json"]["providers"], ["SATELLOGIC"])
        self.assertEqual(session.calls[0][1]["headers"]["X-Skyfi-Api-Key"], "dummy-key")

    def test_result_without_open_data_field_is_kept_when_server_filtered(self):
        class NoFieldResponse(FakeResponse):
            def json(self):
                return {"archives": [
                    {"archiveId": "a", "provider": "SATELLOGIC", "priceForOneSquareKm": 0, "gsd": 0.99},
                    {"archiveId": "b", "provider": "SATELLOGIC", "openData": False, "priceForOneSquareKm": 0, "gsd": 0.99},
                ]}

        class NoFieldSession(FakeSession):
            def post(self, url, **kwargs):
                self.calls.append((url, kwargs))
                return NoFieldResponse()

        target = {"wkt": "POLYGON ((31 27, 31.1 27, 31.1 27.1, 31 27.1, 31 27))",
                  "from_date": "2024-01-01T00:00:00+00:00", "to_date": "2026-12-31T00:00:00+00:00"}
        matches, _ = MODULE.search_one_target(NoFieldSession(), "dummy-key", target)
        self.assertEqual([m["archive_id"] for m in matches], ["a"])

    def test_diagnosis_reports_counts_and_schema_without_identifiers_or_coordinates(self):
        session = FakeSession()
        target = {
            "wkt": "POLYGON ((31 27, 31.1 27, 31.1 27.1, 31 27.1, 31 27))",
            "context_wkt": "POLYGON ((30 26, 32 26, 32 28, 30 28, 30 26))",
            "region_wkt": "POLYGON ((20 20, 40 20, 40 40, 20 40, 20 20))",
            "from_date": "2024-01-01T00:00:00+00:00",
            "to_date": "2026-12-31T00:00:00+00:00",
        }
        report = MODULE.diagnose_target(session, "dummy-key", target)
        self.assertEqual(len(session.calls), 8)
        self.assertEqual(
            set(report),
            {"baseline_as_production", "target_no_overlap_filter", "target_no_open_data_filter",
             "context_1km_open_data", "context_1km_all_satellogic", "context_1km_wide_dates",
             "region_100km_satellogic_wide_dates", "region_100km_any_provider_wide_dates"},
        )
        bodies = [c[1]["json"] for c in session.calls]
        self.assertIn("minOverlapRatio", bodies[0])
        self.assertNotIn("minOverlapRatio", bodies[1])
        self.assertNotIn("openData", bodies[2])
        self.assertEqual(bodies[3]["aoi"], target["context_wkt"])
        self.assertEqual(bodies[5]["fromDate"], MODULE.WIDE_FROM_DATE)
        self.assertNotIn("providers", bodies[7])
        self.assertEqual(bodies[0]["providers"], ["SATELLOGIC"])
        self.assertEqual(report["baseline_as_production"]["item_count"], 4)
        self.assertIn("openData", report["baseline_as_production"]["item_field_names"])
        dumped = str(report)
        for forbidden in ("free-1", "paid-1", "POLYGON", "31.1"):
            self.assertNotIn(forbidden, dumped)

    def test_config_builds_1km_context_polygon_without_keeping_the_centre(self):
        targets = MODULE.load_targets(
            '{"start_date":"2024-01-01","end_date":"today","sites":['
            '{"center_wgs84":{"latitude":27.1,"longitude":31.2},'
            '"target_width_m":10,"target_height_m":10}]}'
        )
        self.assertIn("context_wkt", targets[0])
        self.assertNotIn("center", targets[0])


if __name__ == "__main__":
    unittest.main()
