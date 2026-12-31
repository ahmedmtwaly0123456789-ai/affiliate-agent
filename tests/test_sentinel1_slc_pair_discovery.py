import importlib.util
import pathlib
import unittest

path = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "discover-sentinel1-slc-network.py"
spec = importlib.util.spec_from_file_location("sentinel1_slc_pair_discovery", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def scene(item_id, date, orbit=42, state="ascending", mode="IW", pols=None):
    if pols is None:
        pols = ["VV", "VH"]
    return {
        "id": item_id,
        "datetime": date + "T10:00:00Z",
        "datetime_valid": True,
        "mode": mode,
        "relative_orbit": orbit,
        "orbit_state": state,
        "polarizations": pols,
    }


class Sentinel1SlcPairDiscoveryTests(unittest.TestCase):
    def test_same_relative_orbit_builds_candidate_pair_without_claiming_baseline(self):
        items = [
            scene("S1A_IW_SLC__1SDV_20250101", "2025-01-01"),
            scene("S1A_IW_SLC__1SDV_20250113", "2025-01-13"),
        ]
        pairs, excluded, groups = module.build_pair_candidates(items)
        self.assertEqual(len(pairs), 1)
        self.assertEqual(pairs[0]["temporal_baseline_days"], 12)
        self.assertIsNone(pairs[0]["perpendicular_baseline_m"])
        self.assertFalse(pairs[0]["interferogram_generated"])
        self.assertEqual(excluded, [])
        self.assertEqual(groups, 1)

    def test_pairs_below_six_day_revisit_floor_are_not_candidates(self):
        items = [
            scene("S1A_IW_SLC__1SDV_20250101", "2025-01-01"),
            scene("S1A_IW_SLC__1SDV_20250105", "2025-01-05"),
        ]
        pairs, _, _ = module.build_pair_candidates(items)
        self.assertEqual(pairs, [])

    def test_different_relative_orbits_are_never_paired(self):
        items = [
            scene("S1A_IW_SLC__1SDV_20250101", "2025-01-01", orbit=42),
            scene("S1A_IW_SLC__1SDV_20250113", "2025-01-13", orbit=43),
        ]
        pairs, excluded, groups = module.build_pair_candidates(items)
        self.assertEqual(pairs, [])
        self.assertEqual(groups, 2)

    def test_missing_relative_orbit_is_excluded_not_guessed(self):
        item = scene("S1A_IW_SLC__1SDV_20250101", "2025-01-01", orbit=None)
        pairs, excluded, groups = module.build_pair_candidates([item])
        self.assertEqual(pairs, [])
        self.assertEqual(excluded[0]["reason"], "missing_or_incompatible_iw_slc_pair_metadata")

    def test_ew_and_non_vv_scenes_are_excluded(self):
        items = [
            scene("S1A_EW_SLC__1SDV_20250101", "2025-01-01", mode="EW"),
            scene("S1A_IW_SLC__1SSH_20250113", "2025-01-13", pols=["HH"]),
        ]
        pairs, excluded, _ = module.build_pair_candidates(items)
        self.assertEqual(pairs, [])
        self.assertEqual(len(excluded), 2)

    def test_product_id_mode_and_polarization_parsing(self):
        item = {"id": "S1C_IW_SLC__1SDV_20261228T193306_20261228T193333_006109_00BD6D_D920",
                "properties": {"datetime": "2026-12-28T19:33:06Z"}}
        summary = module.summarize_item(item)
        self.assertEqual(summary["mode"], "IW")
        self.assertEqual(summary["polarizations"], ["VH", "VV"])

    def test_target_smaller_than_iw_azimuth_resolution_is_not_observable(self):
        result = module.discover([0, 0, 1, 1], "2025-01-01", "2025-02-01", 10,
                                 fetcher=lambda *args: {"features": [], "links": []})
        self.assertEqual(result["target_observability"]["status"], "not_observable_at_target_scale")
        self.assertFalse(result["interferograms_generated"])

    def test_provider_failure_is_not_misreported_as_no_data(self):
        def fail(*args):
            raise RuntimeError("service unavailable")
        result = module.discover([0, 0, 1, 1], "2025-01-01", "2025-02-01", 10, fetcher=fail)
        self.assertEqual(result["status"], "provider_unavailable_or_search_failed")
        self.assertIn("service unavailable", result["provider_error"])


if __name__ == "__main__":
    unittest.main()
