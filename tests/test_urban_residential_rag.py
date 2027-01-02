import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "data/research/satellite_literature_registry.json"
CHUNKS = ROOT / "data/research/scientific_knowledge_chunks.jsonl"

class UrbanResidentialRAGTests(unittest.TestCase):
    def test_urban_residential_literature_tranche_is_registered(self):
        data = json.loads(REGISTRY.read_text(encoding="utf-8"))
        records = {r["id"]: r for r in data["records"]}
        expected = {
            "guzder-williams-2023-global-intraurban-residential-landuse",
            "phiri-2020-sentinel2-landcover-review-urban",
            "wentz-2014-urban-remote-sensing-global-change-review",
            "patino-duque-2013-urban-regional-satellite-review",
        }
        self.assertTrue(expected.issubset(records))
        for key in expected:
            r = records[key]
            self.assertTrue(r.get("doi") or r.get("url"))
            self.assertTrue(r["limitations"])
            self.assertTrue(r["integration_tags"])
            self.assertEqual(r["training_use"], "retrieval_only_no_direct_subsurface_supervised_labels")

    def test_chunk_index_matches_registry_and_preserves_citations(self):
        data = json.loads(REGISTRY.read_text(encoding="utf-8"))
        rows = [json.loads(line) for line in CHUNKS.read_text(encoding="utf-8").splitlines()]
        self.assertEqual({x["document_id"] for x in rows}, {x["id"] for x in data["records"]})
        self.assertTrue(all(x["citation_required"] and x["citation_url"] for x in rows))
        self.assertEqual(len(rows), 664)

    def test_new_residential_records_are_retrievable_in_chunks(self):
        data = json.loads(REGISTRY.read_text(encoding="utf-8"))
        rows = [json.loads(line) for line in CHUNKS.read_text(encoding="utf-8").splitlines()]
        docs = {x["document_id"] for x in rows}
        self.assertIn("guzder-williams-2023-global-intraurban-residential-landuse", docs)
        residential = next(x for x in rows if x["document_id"] == "guzder-williams-2023-global-intraurban-residential-landuse" and x["section"] == "overview")
        self.assertIn("residential", residential["text"].lower())
        self.assertIn("Sentinel-2", residential["text"])
        global_ids = {
            "fan-2026-global-informal-settlement-remote-sensing-review",
            "kraff-2026-global-poverty-area-building-footprints",
            "zhu-2025-globalbuildingatlas",
            "ma-2024-global-urban-building-height-gedi",
            "glamour-2024-global-building-morphology",
            "zhong-2023-global-urban-landuse-227-cities",
            "diem-2024-global-urban-heat-remote-sensing-review",
            "zhou-2019-global-surface-urban-heat-review",
            "wang-2026-global-urban-subsidence-465-cities",
            "liu-2024-global-urban-rural-settlement-gurs",
            "chakraborty-2024-global-urban-land-product-disagreement",
            "li-2025-multisource-multitemporal-urban-rural-settlements-qinghai-tibet",
            "oostwegel-2025-openbuildingmap-global-semantic-footprints",
            "pesaresi-2024-ghsl-earth-observation-population-survey",
            "dlr-2026-world-settlement-footprint-tracker-global",
            "chen-2024-multicity-urban-remote-sensing-review",
            "buttner-2025-sub-saharan-africa-slum-mapping-529-cities",
            "kakooei-2026-africa-high-resolution-urban-rural-settlement-map",
            "he-2026-global-south-label-efficient-informal-settlement-mapping",
            "papini-2025-evolving-cityscape-china-building-volume-panel",
        }
        self.assertTrue(global_ids.issubset(docs))
        self.assertEqual(len(data["records"]), 131)

if __name__ == "__main__":
    unittest.main()
