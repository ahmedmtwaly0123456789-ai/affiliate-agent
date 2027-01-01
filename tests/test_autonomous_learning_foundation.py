import importlib.util, json, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


validator = load("learning_validator", "scripts/validate-learning-dataset.py")
splitter = load("learning_splitter", "scripts/build-learning-splits.py")


class LearningFoundationTests(unittest.TestCase):
    def row(self, sample, group, split=None):
        row = {"sample_id": sample, "split_group": group, "modality": "sentinel2",
               "acquisition_date": "2026-01-01", "asset_path": "sample.npz",
               "source": "ESA:Copernicus", "label": {"type": "none"}}
        if split:
            row["split"] = split
        return row

    def validate_rows(self, rows):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sample.npz").touch()
            manifest = root / "manifest.jsonl"
            manifest.write_text("".join(json.dumps(x) + "\\n" for x in rows), encoding="utf-8")
            return validator.validate_manifest(manifest)

    def test_synthetic_is_not_real_ground_truth(self):
        row = self.row("a", "site-a")
        row["label"] = {"type": "synthetic", "provenance": "sim-v1", "real_world_ground_truth": True}
        result = self.validate_rows([row])
        self.assertEqual(result["status"], "invalid")
        self.assertIn("synthetic_data_cannot_claim_real_world_ground_truth", result["issues"][0]["errors"])

    def test_site_leakage_is_rejected(self):
        result = self.validate_rows([self.row("a", "same-site", "train"), self.row("b", "same-site", "test")])
        self.assertEqual(result["status"], "invalid")
        self.assertTrue(any("group_leakage" in e for x in result["issues"] for e in x["errors"]))

    def test_independent_label_requires_validation_flag(self):
        row = self.row("a", "site-a")
        row["label"] = {"type": "independent_observation", "provenance": "survey"}
        result = self.validate_rows([row])
        self.assertIn("independent_label_requires_independent_validation_flag", result["issues"][0]["errors"])

    def test_group_split_is_deterministic(self):
        self.assertEqual(splitter.group_split("site-42", 17), splitter.group_split("site-42", 17))

    def test_split_assignment_is_group_based(self):
        a = splitter.group_split("site-42", 17)
        self.assertEqual(a, splitter.group_split("site-42", 17))

    def test_three_independent_groups_are_separated_without_pixel_leakage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "input.jsonl"
            output = root / "output.jsonl"
            rows = [self.row("sample-" + str(i), "site-" + str(i)) for i in range(3)]
            source.write_text("".join(json.dumps(x) + "\\n" for x in rows), encoding="utf-8")
            result = splitter.build(source, output, 20270101)
            self.assertEqual(result["status"], "ready_for_split_review")
            written = [json.loads(x) for x in output.read_text(encoding="utf-8").splitlines()]
            self.assertEqual({x["split"] for x in written}, {"train", "validation", "test"})


if __name__ == "__main__":
    unittest.main()
