import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "synthetic_earth", ROOT / "scripts/generate-synthetic-earth.py"
)
synthetic = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(synthetic)


class SyntheticEarthTests(unittest.TestCase):
    def test_generation_is_reproducible_and_labels_are_surface_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / "first"
            second = root / "second"
            synthetic.generate(first, seed=17, scenes=6, height=24, width=24)
            synthetic.generate(second, seed=17, scenes=6, height=24, width=24)
            rows_a = [json.loads(line) for line in (first / "synthetic-manifest.jsonl").read_text().splitlines()]
            rows_b = [json.loads(line) for line in (second / "synthetic-manifest.jsonl").read_text().splitlines()]
            self.assertEqual(rows_a, rows_b)
            self.assertTrue(all(row["synthetic"] is True for row in rows_a))
            self.assertEqual({row["split"] for row in rows_a}, {"train", "validation", "test"})
            self.assertTrue(all(row["ground_truth_type"] == "surface_class_only" for row in rows_a))
            with np.load(first / rows_a[0]["asset_path"], allow_pickle=False) as data:
                self.assertEqual(data["x"].shape, (3, 6, 24, 24))
                self.assertEqual(data["valid_mask"].shape, (3, 24, 24))
                self.assertEqual(data["surface_class"].shape, (24, 24))
                self.assertEqual(data["surface_class"].dtype, np.uint8)
                self.assertEqual(data["confounder_masks"].shape, (3, 7, 24, 24))
                self.assertEqual(data["confounder_masks"].dtype, np.bool_)
            metadata = json.loads((first / rows_a[0]["metadata_path"]).read_text())
            self.assertTrue(metadata["synthetic"])
            self.assertFalse(metadata["subsurface_labels"])
            self.assertEqual(len(metadata["confounder_names"]), 7)
            self.assertIn("abstract_stress_masks", metadata["confounder_semantics"])

    def test_requires_three_independent_scenes(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "three_scenes"):
                synthetic.generate(Path(tmp) / "out", scenes=2)

    def test_rejects_tiny_scene_dimensions(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "at_least_16"):
                synthetic.generate(Path(tmp) / "out", scenes=3, height=8, width=16)


if __name__ == "__main__":
    unittest.main()
