import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts" / "build-scientific-knowledge-index.py"
SPEC = importlib.util.spec_from_file_location("build_scientific_knowledge_index", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

class ScientificKnowledgeIndexTests(unittest.TestCase):
    def test_builds_citation_preserving_chunks(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "chunks.jsonl"
            result = MODULE.build(output_path=output)
            rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
            self.assertGreaterEqual(result["records"], 37)
            self.assertGreaterEqual(result["chunks"], 90)
            self.assertTrue(all(row["citation_required"] for row in rows))
            self.assertTrue(all(row["citation_url"] for row in rows))
            self.assertTrue(any(row["document_id"] == "mansour-2024-farafra" for row in rows))
            self.assertTrue(any(row["document_id"] == "zhu-2023-kufra-ml" and row["section"] == "limitations" for row in rows))

    def test_checked_in_index_covers_every_registry_record(self):
        registry = json.loads((ROOT / "data/research/satellite_literature_registry.json").read_text(encoding="utf-8"))
        index_path = ROOT / "data/research/scientific_knowledge_chunks.jsonl"
        rows = [json.loads(line) for line in index_path.read_text(encoding="utf-8").splitlines()]
        expected_ids = {record["id"] for record in registry["records"]}
        indexed_ids = {row["document_id"] for row in rows}
        expected_chunks = sum(len(MODULE.chunks_for(record)) for record in registry["records"])
        self.assertEqual(indexed_ids, expected_ids)
        self.assertEqual(len(rows), expected_chunks)
        self.assertEqual(len(registry["records"]), 107)
        self.assertEqual(len(rows), 520)

    def test_urban_confuser_references_are_included_with_retrieval_only_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "chunks.jsonl"
            result = MODULE.build(output_path=output)
            rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
            docs = {row["document_id"] for row in rows}
            self.assertIn("delgado-blasco-2020-greater-cairo-urban-pol-sar-double-bounce", docs)
            self.assertIn("olteanu-raimond-2020-urban-landuse-change-validation-vgi", docs)
            self.assertIn("washaya-2018-sentinel1-urban-coherence-change-confounders", docs)
            cairo = next(row for row in rows if row["document_id"] == "delgado-blasco-2020-greater-cairo-urban-pol-sar-double-bounce")
            self.assertEqual(cairo["training_use"], "retrieval_only_no_direct_supervised_labels")
            self.assertTrue(cairo["citation_required"])
            self.assertIn("Greater Cairo", cairo["text"])

    def test_recent_urban_multisensor_references_are_retrieval_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "chunks.jsonl"
            MODULE.build(output_path=output)
            rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
            docs = {row["document_id"] for row in rows}
            self.assertIn("hafner-2023-semisupervised-s1-s2-urban-change", docs)
            self.assertIn("gruenhagen-2022-multitemporal-sentinel1-urban-change", docs)
            for document_id in ("hafner-2023-semisupervised-s1-s2-urban-change", "gruenhagen-2022-multitemporal-sentinel1-urban-change"):
                row = next(row for row in rows if row["document_id"] == document_id)
                self.assertEqual(row["training_use"], "retrieval_only_no_direct_subsurface_supervised_labels")
                self.assertTrue(row["citation_required"])
                self.assertTrue(row["citation_url"])

    def test_non_satellite_studies_remain_context_not_ground_truth(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "chunks.jsonl"
            MODULE.build(output_path=output)
            rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
            lab = next(row for row in rows if row["document_id"] == "liu-2026-controlled-ls-penetration")
            self.assertEqual(lab["training_use"], "physics_context_only_not_satellite_training_labels")
            self.assertEqual(lab["operational_satellite_evidence"], False)

if __name__ == "__main__":
    unittest.main()
