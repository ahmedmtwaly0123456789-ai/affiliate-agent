import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1] / "scripts"

def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

DISCOVERY = load("discover_s1_bursts", "discover-sentinel1-burst-pairs.py")
PLANNER = load("plan_s1_burst_jobs", "plan-sentinel1-burst-insar-jobs.py")


def burst(stamp, suffix="A1B2", pol="VV"):
    return f"S1_279916_IW1_{stamp}_{pol}_{suffix}-BURST"


def feature(stamp, full_id="017_034465_IW1", suffix="A1B2", pol="VV"):
    granule = burst(stamp, suffix, pol)
    return {"id": granule, "properties": {
        "fullBurstID": full_id, "polarization": pol, "flightDirection": "ASCENDING"
    }, "geometry": None}


class Sentinel1BurstDiscoveryTests(unittest.TestCase):
    def test_matches_repeat_passes_by_full_burst_id(self):
        features = [
            feature("20250101T060000", suffix="A1B2"),
            feature("20250113T060000", suffix="C3D4"),
            feature("20250113T060000", full_id="017_034466_IW1", suffix="E5F6")
        ]
        pairs, excluded, groups = DISCOVERY.build_pairs(features, "2025-01-01", "2025-12-31")
        self.assertEqual(groups, 2)
        self.assertEqual(len(pairs), 1)
        self.assertEqual(pairs[0]["full_burst_id"], "017_034465_IW1")
        self.assertEqual(pairs[0]["temporal_baseline_days"], 12)
        self.assertEqual(excluded, [])

    def test_rejects_cross_polarization_or_missing_full_burst_id(self):
        bad = feature("20250101T060000", suffix="A1B2", pol="VH")
        missing = feature("20250113T060000")
        missing["properties"].pop("fullBurstID")
        pairs, excluded, _ = DISCOVERY.build_pairs([bad, missing], "2025-01-01", "2025-12-31")
        self.assertEqual(pairs, [])
        self.assertEqual(len(excluded), 2)

    def test_catalog_request_uses_asf_burst_collection(self):
        seen = {}
        def fake(url):
            seen["url"] = url
            return {"features": []}
        result = DISCOVERY.discover([-1, 1, 2, 3], "2025-01-01", "2025-12-31", fetcher=fake)
        self.assertEqual(result["dataset"], "SLC-BURST")
        self.assertIn("dataset=SLC-BURST", seen["url"])
        self.assertIn("processingLevel=BURST", seen["url"])

    def test_provider_failure_not_reported_as_no_data(self):
        result = DISCOVERY.discover([-1, 1, 2, 3], "2025-01-01", "2025-12-31",
                                    fetcher=lambda url: (_ for _ in ()).throw(RuntimeError("offline")))
        self.assertEqual(result["status"], "provider_unavailable_or_search_failed")
        self.assertEqual(result["pairs"], [])


class Sentinel1BurstPlannerTests(unittest.TestCase):
    def test_prepares_one_burst_job_without_submitting(self):
        a = burst("20250101T060000", "A1B2")
        b = burst("20250113T060000", "C3D4")
        pair = {"pair_id": "burst-abc123", "reference_granule": a, "secondary_granule": b,
                "full_burst_id": "017_034465_IW1", "polarization": "VV",
                "flight_direction": "ASCENDING", "temporal_baseline_days": 12}
        result = PLANNER.plan({"pairs": [pair]}, target_side_m=10)
        self.assertEqual(result["jobs"][0]["job_type"], "INSAR_ISCE_BURST")
        self.assertEqual(result["jobs"][0]["job_parameters"]["looks"], "5x1")
        self.assertFalse(result["submission_performed"])
        self.assertEqual(result["credits_spent"], 0)
        self.assertEqual(result["target_observability"]["status"], "not_observable_at_target_scale")

    def test_rejects_bad_pair_and_invalid_looks(self):
        result = PLANNER.plan({"pairs": [{"reference_granule": "bad"}]})
        self.assertEqual(result["selected_job_count"], 0)
        self.assertEqual(result["rejected_count"], 1)
        with self.assertRaises(ValueError):
            PLANNER.plan({"pairs": []}, looks="3x3")

    def test_job_cap_and_target_validation(self):
        with self.assertRaises(ValueError):
            PLANNER.plan({"pairs": []}, target_side_m=0)
        with self.assertRaises(ValueError):
            PLANNER.plan({"pairs": []}, max_jobs=0)


if __name__ == "__main__":
    unittest.main()
