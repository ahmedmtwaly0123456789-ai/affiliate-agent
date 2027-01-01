import importlib.util
import pathlib
import unittest

MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "plan-sentinel1-insar-network.py"
SPEC = importlib.util.spec_from_file_location("plan_sentinel1_insar_network", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
build_network = MODULE.build_network


def granule(stamp, suffix):
    return f"S1A_IW_SLC__1SDV_{stamp}_{stamp}_000001_ABCDEF_{suffix}"


def pair(a, b, days, orbit=12):
    return {
        "master_id": a, "slave_id": b,
        "master_datetime": f"2025-01-{days[0]:02d}T06:00:00Z",
        "slave_datetime": f"2025-01-{days[1]:02d}T06:00:00Z",
        "relative_orbit": orbit, "orbit_state": "ascending",
        "polarizations": ["VV", "VH"], "temporal_baseline_days": days[1] - days[0],
        "perpendicular_baseline_m": None,
        "precise_orbit_verified": False, "coregistration_verified": False,
        "coherence_assessed": False
    }


class Sentinel1InsarNetworkTests(unittest.TestCase):
    def test_builds_connected_redundant_network_without_claiming_sbas(self):
        ids = [granule(f"202501{i:02d}T060000", f"{i:04X}") for i in (1, 7, 13)]
        payload = {"provider": "CDSE", "collection": "sentinel-1-slc", "pairs": [
            pair(ids[0], ids[1], (1, 7)), pair(ids[1], ids[2], (7, 13)),
            pair(ids[0], ids[2], (1, 13))
        ]}
        result = build_network(payload, target_side_m=10)
        self.assertEqual(result["network_count"], 1)
        network = result["networks"][0]
        self.assertEqual(network["acquisition_count"], 3)
        self.assertEqual(network["selected_edge_count"], 3)
        self.assertEqual(network["temporal_graph_status"], "connected_redundant_temporal_network_candidate")
        self.assertFalse(network["sbas_processing_ready"])
        self.assertEqual(result["target_observability"]["status"], "not_observable_at_target_scale")
        self.assertFalse(result["jobs_submitted"])

    def test_separates_orbit_groups(self):
        a, b = granule("20250101T060000", "0001"), granule("20250107T060000", "0002")
        c, d = granule("20250113T060000", "0003"), granule("20250119T060000", "0004")
        result = build_network({"pairs": [pair(a, b, (1, 7), 12), pair(c, d, (13, 19), 44)]})
        self.assertEqual(result["network_count"], 2)

    def test_rejects_polarization_mismatch_and_invalid_pairs(self):
        a, b = granule("20250101T060000", "0001"), granule("20250107T060000", "0002")
        bad = pair(a, b, (1, 7))
        bad["slave_id"] = b.replace("1SDV", "1SSH")
        result = build_network({"pairs": [bad, {"master_id": "bad"}]})
        self.assertEqual(result["rejected_pair_count"], 2)
        self.assertEqual(result["network_count"], 0)

    def test_tree_is_not_marked_redundant(self):
        ids = [granule(f"202501{i:02d}T060000", f"{i:04X}") for i in (1, 7, 13)]
        result = build_network({"pairs": [
            pair(ids[0], ids[1], (1, 7)), pair(ids[1], ids[2], (7, 13))
        ]})
        self.assertEqual(result["networks"][0]["temporal_graph_status"], "connected_tree_without_redundancy")

    def test_one_or_two_acquisitions_not_timeseries(self):
        a, b = granule("20250101T060000", "0001"), granule("20250107T060000", "0002")
        result = build_network({"pairs": [pair(a, b, (1, 7))]})
        self.assertEqual(result["networks"][0]["temporal_graph_status"], "insufficient_acquisitions_for_timeseries")

    def test_invalid_target_and_pair_cap_rejected(self):
        with self.assertRaises(ValueError):
            build_network({"pairs": []}, target_side_m=0)
        with self.assertRaises(ValueError):
            build_network({"pairs": []}, max_pairs=0)


if __name__ == "__main__":
    unittest.main()
