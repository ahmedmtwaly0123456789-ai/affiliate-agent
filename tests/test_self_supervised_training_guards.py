import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "self_supervised_training", ROOT / "scripts/train-self-supervised-encoder.py"
)
training = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(training)


class SelfSupervisedTrainingGuardTests(unittest.TestCase):
    def make_manifest(self, root, rows):
        for row in rows:
            asset = root / row["asset_path"]
            asset.parent.mkdir(parents=True, exist_ok=True)
            asset.touch()
        manifest = root / "manifest.jsonl"
        manifest.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        return manifest

    def rows(self):
        return [
            {"sample_id": "a", "split_group": "site-a", "split": "train",
             "asset_path": "a.npz", "label": {"type": "none"}},
            {"sample_id": "b", "split_group": "site-b", "split": "validation",
             "asset_path": "b.npz", "label": {"type": "none"}},
            {"sample_id": "c", "split_group": "site-c", "split": "test",
             "asset_path": "c.npz", "label": {"type": "none"}},
        ]

    def test_accepts_three_disjoint_real_unlabelled_groups(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = training.prepare_rows(self.make_manifest(Path(tmp), self.rows()))
            self.assertEqual({key: len(value) for key, value in rows.items()},
                             {"train": 1, "validation": 1, "test": 1})

    def test_rejects_synthetic_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = self.rows()
            rows[0]["synthetic"] = True
            with self.assertRaisesRegex(ValueError, "synthetic_samples_forbidden"):
                training.prepare_rows(self.make_manifest(Path(tmp), rows))

    def test_rejects_synthetic_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = self.rows()
            rows[0]["metadata_path"] = "a.json"
            (root / "a.json").write_text(json.dumps({"synthetic": True}))
            with self.assertRaisesRegex(ValueError, "synthetic_metadata_forbidden"):
                training.prepare_rows(self.make_manifest(root, rows))

    def test_rejects_group_leakage(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = self.rows()
            rows[1]["split_group"] = "site-a"
            with self.assertRaisesRegex(ValueError, "split_group_leakage"):
                training.prepare_rows(self.make_manifest(Path(tmp), rows))

    def test_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = self.rows()
            rows[0]["asset_path"] = "../outside.npz"
            with self.assertRaisesRegex(ValueError, "escapes_manifest_directory"):
                training.prepare_rows(self.make_manifest(Path(tmp), rows))


if __name__ == "__main__":
    unittest.main()
