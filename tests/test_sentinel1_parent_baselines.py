import importlib.util
import pathlib
import unittest
import urllib.parse

MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "fetch-sentinel1-burst-parent-baselines.py"
SPEC = importlib.util.spec_from_file_location("fetch_s1_parent_baselines", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
enrich = MODULE.enrich


def pair():
    return {
        "pair_id": "burst-test",
        "reference_granule": "S1_279916_IW1_20250101T060000_VV_A1B2-BURST",
        "secondary_granule": "S1_279916_IW1_20250113T060000_VV_C3D4-BURST",
        "reference_group_id": "group-ref",
        "secondary_group_id": "group-sec",
        "full_burst_id": "017_034465_IW1",
        "polarization": "VV",
        "flight_direction": "ASCENDING"
    }


class Sentinel1ParentBaselineTests(unittest.TestCase):
    def test_resolves_parent_scenes_and_reports_parent_baseline(self):
        calls = []
        def fake(url):
            calls.append(url)
            query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            if "/param" in url:
                return {"features": [
                    {"id": "S1A_IW_SLC__1SDV_20250101T060000_20250101T060027_000001_ABCDEF_0001",
                     "properties": {"groupID": "group-ref", "fileID": "S1A_IW_SLC__1SDV_20250101T060000_20250101T060027_000001_ABCDEF_0001"}},
                    {"id": "S1A_IW_SLC__1SDV_20250113T060000_20250113T060027_000002_ABCDEF_0002",
                     "properties": {"groupID": "group-sec", "fileID": "S1A_IW_SLC__1SDV_20250113T060000_20250113T060027_000002_ABCDEF_0002"}}
                ]}
            return {"features": [
                {"properties": {"fileID": "S1A_IW_SLC__1SDV_20250113T060000_20250113T060027_000002_ABCDEF_0002",
                                "perpendicularBaseline": -42.5, "temporalBaseline": 12}}
            ]}
        result = enrich({"pairs": [pair()]}, fetcher=fake)
        self.assertEqual(result["parent_slc_baseline_available_pair_count"], 1)
        baseline = result["pairs"][0]["parent_slc_baseline"]
        self.assertEqual(baseline["parent_slc_perpendicular_baseline_m"], -42.5)
        self.assertEqual(baseline["scope"], "parent_slc_scene_level_screening_only")
        self.assertEqual(len(calls), 2)

    def test_missing_baseline_is_not_replaced_with_zero(self):
        def fake(url):
            if "/param" in url:
                return {"features": [
                    {"id": "ref", "properties": {"groupID": "group-ref", "fileID": "REF-SLC"}},
                    {"id": "sec", "properties": {"groupID": "group-sec", "fileID": "SEC-SLC"}}
                ]}
            return {"features": [{"properties": {"fileID": "SEC-SLC", "perpendicularBaseline": None}}]}
        result = enrich({"pairs": [pair()]}, fetcher=fake)
        self.assertIsNone(result["pairs"][0]["parent_slc_baseline"])
        self.assertEqual(result["pairs"][0]["parent_slc_baseline_status"],
                         "baseline_record_found_without_numeric_perpendicular_baseline")

    def test_parent_lookup_failure_is_not_no_data(self):
        result = enrich({"pairs": [pair()]},
                        fetcher=lambda url: (_ for _ in ()).throw(RuntimeError("provider offline")))
        self.assertEqual(result["parent_slc_search"]["status"], "parent_slc_lookup_failed")
        self.assertIsNone(result["pairs"][0]["parent_slc_baseline"])

    def test_no_pairs_is_explicit(self):
        result = enrich({"pairs": []}, fetcher=lambda url: self.fail("No request expected"))
        self.assertEqual(result["status"], "no_burst_pairs_to_enrich")
        self.assertEqual(result["parent_slc_baseline_available_pair_count"], 0)


if __name__ == "__main__":
    unittest.main()
