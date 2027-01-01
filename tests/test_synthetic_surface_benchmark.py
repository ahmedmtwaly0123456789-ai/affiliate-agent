import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

generator = load("synthetic_generator", "scripts/generate-synthetic-earth.py")
benchmark = load("synthetic_benchmark", "scripts/evaluate-synthetic-surface.py")


class SyntheticSurfaceBenchmarkTests(unittest.TestCase):
    def test_benchmark_uses_scene_holdout_and_reports_surface_only_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generator.generate(root, seed=41, scenes=12, height=24, width=24)
            manifest = root / "synthetic-manifest.jsonl"
            output = root / "report.json"
            report = benchmark.evaluate(manifest, output)
            self.assertEqual(report["status"], "synthetic_surface_benchmark_completed")
            self.assertEqual(report["split_unit"], "independent_scene_group")
            self.assertEqual(report["base_scene_counts"], {"train": 4, "validation": 4, "test": 4})\n            self.assertEqual(report["scene_counts"], {"train": 4 * len(generator.SCENARIOS), "validation": 4 * len(generator.SCENARIOS), "test": 4 * len(generator.SCENARIOS)})
            self.assertGreater(report["test_pixel_count"], 0)
            self.assertIn("macro_f1", report)
            self.assertIn("confounder_slice_metrics", report)
            self.assertIn("vegetation_phenology", report["confounder_slice_metrics"])
            self.assertIn("no_recorded_confounder", report["confounder_slice_metrics"])\n            self.assertIn("baseline", report["scenario_metrics"])\n            self.assertIn("combined", report["scenario_metrics"])\n            self.assertEqual(report["split_unit"], "independent_base_scene_group_all_scenario_variants_kept_together")
            self.assertTrue(output.is_file())
            self.assertEqual(json.loads(output.read_text())["benchmark_scope"], "surface_classification_only")
            self.assertFalse(any("depth" in key or "cavity" in key for key in report))

    def test_rejects_group_leakage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generator.generate(root, scenes=6, height=16, width=16)
            manifest = root / "synthetic-manifest.jsonl"
            rows = [json.loads(line) for line in manifest.read_text().splitlines()]
            rows[1]["split_group"] = rows[0]["split_group"]\n            rows[1]["split"] = "test"
            manifest.write_text("".join(json.dumps(row) + "\n" for row in rows))
            with self.assertRaisesRegex(ValueError, "group_leakage"):
                benchmark.evaluate(manifest)

    def test_rejects_non_synthetic_or_subsurface_claims(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generator.generate(root, scenes=6, height=16, width=16)
            manifest = root / "synthetic-manifest.jsonl"
            rows = [json.loads(line) for line in manifest.read_text().splitlines()]
            rows[0]["ground_truth_type"] = "cavity_depth"
            manifest.write_text("".join(json.dumps(row) + "\n" for row in rows))
            with self.assertRaisesRegex(ValueError, "surface_labels_only"):
                benchmark.evaluate(manifest)


if __name__ == "__main__":
    unittest.main()
