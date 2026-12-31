import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "data" / "research" / "satellite_literature_registry.json"

class SatelliteLiteratureRegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(REGISTRY.read_text(encoding="utf-8"))

    def test_registry_declares_satellite_only_policy(self):
        policy = self.data["policy"]
        self.assertTrue(policy["satellite_only_operational_inputs"])
        self.assertTrue(policy["airborne_ground_laboratory_studies_are_context_only"])
        self.assertTrue(policy["synthetic_data_is_not_ground_truth"])
        self.assertTrue(policy["no_depth_or_cavity_probability_from_surface_proxies"])
        self.assertIn("review", policy["evidence_classes"])
        self.assertIn("methodological", policy["evidence_classes"])
        self.assertIn("Software", policy["evidence_class_guidance"]["methodological"])

    def test_each_record_has_traceable_identity_and_limits(self):
        self.assertGreaterEqual(len(self.data["records"]), 15)
        seen = set()
        for record in self.data["records"]:
            self.assertTrue(record["id"])
            self.assertNotIn(record["id"], seen)
            seen.add(record["id"])
            self.assertTrue(record["title"])
            self.assertIsInstance(record["year"], int)
            self.assertTrue(record["platform"])
            self.assertTrue(record["sensor"])
            self.assertTrue(record["region"])
            self.assertTrue(record["target"])
            self.assertIn(record["evidence_class"], self.data["policy"]["evidence_classes"])
            self.assertTrue(record["limitations"])
            self.assertTrue(record["integration_tags"])
            self.assertTrue(record.get("doi") or record.get("url"))

    def test_mixed_platform_review_is_not_operational_satellite_evidence(self):
        review = next(r for r in self.data["records"] if r["id"] == "karim-2026-systematic-karst-remote-sensing-review")
        self.assertFalse(review["operational_satellite_evidence"])

    def test_urban_residential_evidence_is_registered_with_explicit_limits(self):
        ids = {r["id"] for r in self.data["records"]}
        expected = {
            "elfadaly-2024-giza-urban-satellite-change",
            "parcak-2017-egypt-delta-open-satellite-urban-context",
            "karunathilake-2024-tokyo-residential-tunnel-insar",
            "ramirez-2022-dangjin-tunnel-psinsar",
            "rateb-2020-nile-delta-subsidence",
            "galve-2015-ebro-dinsar-sinkhole-monitoring",
        }
        self.assertTrue(expected.issubset(ids))
        for record in self.data["records"]:
            if record["id"] in expected:
                self.assertEqual(record["training_use"], "retrieval_only_no_direct_supervised_labels")
                self.assertTrue(record["limitations"])
                self.assertTrue(record.get("doi"))

    def test_registry_is_not_a_training_label_set(self):
        self.assertIn("not a labelled cavity dataset", self.data["purpose"])

if __name__ == "__main__":
    unittest.main()
