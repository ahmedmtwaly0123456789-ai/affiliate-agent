import importlib.util, json, tempfile, unittest
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("dataset_versioner", ROOT / "scripts/version-learning-dataset.py")
versioner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(versioner)


class DatasetVersioningTests(unittest.TestCase):
    def fixture(self, root):
        np.savez_compressed(root / "sample.npz", x=np.ones((2, 3, 8, 8), dtype=np.float32),
                            valid_mask=np.ones((2, 8, 8), dtype=bool))
        (root / "sample.metadata.json").write_text(json.dumps({"sample_id": "sample-1"}), encoding="utf-8")
        row = {"sample_id": "sample-1", "split_group": "site-1", "split": "train",
               "modality": "sentinel2", "acquisition_date": "2026-01-01",
               "asset_path": "sample.npz", "metadata_path": "sample.metadata.json",
               "source": "ESA:scene-1", "label": {"type": "none"}}
        manifest = root / "manifest.jsonl"
        manifest.write_text(json.dumps(row) + "\n", encoding="utf-8")
        return manifest, row

    def test_freezes_self_contained_assets_and_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest, _ = self.fixture(root)
            result = versioner.freeze(manifest, root / "releases", "v1")
            release = root / "releases" / "v1"
            frozen = json.loads((release / "dataset-manifest.jsonl").read_text())
            self.assertEqual(result["status"], "dataset_version_created")
            self.assertTrue((release / frozen["asset_path"]).is_file())
            self.assertTrue((release / frozen["metadata_path"]).is_file())
            self.assertEqual(versioner.sha256(release / frozen["asset_path"]), frozen["asset_sha256"])
            self.assertEqual(versioner.VALIDATOR.validate_manifest(release / "dataset-manifest.jsonl")["status"], "valid")
            summary = json.loads((release / "dataset-version.json").read_text())
            self.assertTrue(summary["release_is_self_contained"])
            self.assertEqual(summary["sample_count"], 1)
            self.assertEqual(frozen["tensor_metadata"]["tensor_shape"], [2, 3, 8, 8])

    def test_source_changes_do_not_change_frozen_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest, _ = self.fixture(root)
            versioner.freeze(manifest, root / "releases", "v1")
            np.savez_compressed(root / "sample.npz", x=np.zeros((2, 3, 8, 8), dtype=np.float32),
                                valid_mask=np.ones((2, 8, 8), dtype=bool))
            frozen = json.loads(((root / "releases" / "v1" / "dataset-manifest.jsonl").read_text()))
            with np.load(root / "releases" / "v1" / frozen["asset_path"]) as data:
                self.assertTrue(np.all(data["x"] == 1))

    def test_refuses_duplicate_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest, _ = self.fixture(root)
            versioner.freeze(manifest, root / "releases", "v1")
            with self.assertRaisesRegex(ValueError, "already_exists"):
                versioner.freeze(manifest, root / "releases", "v1")

    def test_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "dataset"
            root.mkdir()
            manifest, row = self.fixture(root)
            np.savez_compressed(Path(tmp) / "outside.npz", x=np.ones((2, 3, 8, 8)),
                                valid_mask=np.ones((2, 8, 8), dtype=bool))
            row["asset_path"] = "../outside.npz"
            manifest.write_text(json.dumps(row) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "escapes_manifest_directory"):
                versioner.freeze(manifest, root / "releases", "v1")

    def test_rejects_invalid_tensor_mask_shape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest, _ = self.fixture(root)
            np.savez_compressed(root / "sample.npz", x=np.ones((2, 3, 8, 8)),
                                valid_mask=np.ones((1, 8, 8), dtype=bool))
            with self.assertRaisesRegex(ValueError, "valid_mask_shape_mismatch"):
                versioner.freeze(manifest, root / "releases", "v1")

    def test_rejects_byte_budget_without_partial_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest, _ = self.fixture(root)
            with self.assertRaisesRegex(ValueError, "exceeds_max_total_bytes"):
                versioner.freeze(manifest, root / "releases", "v1", max_total_bytes=1)
            self.assertFalse((root / "releases" / "v1").exists())
            self.assertEqual(list((root / "releases").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
