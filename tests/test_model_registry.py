import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("model_registry", ROOT / "scripts/model-registry.py")
registry = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(registry)


class ModelRegistryTests(unittest.TestCase):
    def fixture(self, root, task="masked_reconstruction_representation_only", kind="real_satellite"):
        (root / "model.pt").write_bytes(b"test-model-weights")
        (root / "calibration.json").write_text(json.dumps({"reviewed": True}))
        (root / "uncertainty.json").write_text(json.dumps({"reviewed": True}))
        spec = {
            "candidate_id": "candidate-v1",
            "task": task,
            "training_data_kind": kind,
            "synthetic_data": kind == "synthetic_only",
            "model_path": "model.pt",
            "train_groups": ["site-a"],
            "validation_groups": ["site-b"],
            "test_groups": ["site-c", "site-d", "site-e"],
            "metrics": {"validation_loss": 0.12, "test_loss": 0.15},
            "evidence": {
                "independent_real_labels": True,
                "label_provenance": "independent survey records",
                "geographic_holdout": True,
                "temporal_holdout": True,
                "sim_to_real_gap_assessed": True,
                "uncertainty_calibration_reviewed": True,
                "calibration_report_path": "calibration.json",
                "uncertainty_report_path": "uncertainty.json",
            },
        }
        path = root / "candidate.json"
        path.write_text(json.dumps(spec))
        return path, spec

    def test_representation_model_is_registered_without_detector_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, _ = self.fixture(root)
            result = registry.register(path, root / "registry")
            self.assertEqual(result["status"], "representation_only_not_a_detector")
            record = json.loads(Path(result["registry_record"]).read_text())
            self.assertFalse(record["automatic_promotion"])
            self.assertFalse(record["production_enabled"])
            self.assertEqual(len(record["model_artifact_sha256"]), 64)

    def test_synthetic_candidate_never_counts_as_real_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, _ = self.fixture(root, task="surface_classification", kind="synthetic_only")
            result = registry.register(path, root / "registry")
            self.assertEqual(result["status"], "synthetic_benchmark_only_not_real_world_evidence")

    def test_task_specific_candidate_requires_independent_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, spec = self.fixture(root, task="geological_target_research")
            spec["evidence"]["independent_real_labels"] = False
            path.write_text(json.dumps(spec))
            result = registry.register(path, root / "registry")
            self.assertEqual(result["status"], "blocked_missing_evidence")
            self.assertIn("missing_evidence:independent_real_labels", result["blocking_reasons"])

    def test_rejects_group_overlap(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, spec = self.fixture(root, task="geological_target_research")
            spec["test_groups"] = ["site-a", "site-d", "site-e"]
            path.write_text(json.dumps(spec))
            result = registry.register(path, root / "registry")
            self.assertEqual(result["status"], "blocked_missing_evidence")
            self.assertIn("train_test_group_overlap", result["blocking_reasons"])

    def test_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, spec = self.fixture(root)
            spec["model_path"] = "../outside.pt"
            path.write_text(json.dumps(spec))
            with self.assertRaisesRegex(ValueError, "escapes_candidate_directory"):
                registry.register(path, root / "registry")

    def test_candidate_id_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path, _ = self.fixture(root)
            registry.register(path, root / "registry")
            with self.assertRaisesRegex(ValueError, "already_registered"):
                registry.register(path, root / "registry")


if __name__ == "__main__":
    unittest.main()
