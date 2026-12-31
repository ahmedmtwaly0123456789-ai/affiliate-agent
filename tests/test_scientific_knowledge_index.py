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
