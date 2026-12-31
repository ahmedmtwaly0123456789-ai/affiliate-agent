import ast
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "extract-prithvi-features.py"
REGISTRY = ROOT / "satellite" / "models" / "registry.json"

class PrithviPipelineContractTests(unittest.TestCase):
    def test_extractor_is_valid_python_without_optional_ml_imports(self):
        ast.parse(SCRIPT.read_text(encoding="utf-8"))

    def test_registry_has_one_prithvi_entry_and_explicit_context_only_status(self):
        registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
        models = [m for m in registry["models"] if m["id"] == "prithvi-eo-2.0-tiny-tl"]
        self.assertEqual(len(models), 1)
        self.assertEqual(models[0]["status"], "pretrained_loader_and_temporal_coordinates_fixed_smoke_test_pending")
        self.assertIn("scripts/extract-prithvi-features.py", models[0]["inference_script"])

    def test_smoke_test_requires_explicit_model_download_and_pretrained_weights(self):
        smoke = (ROOT / "scripts" / "smoke-test-prithvi-model.py").read_text(encoding="utf-8")
        self.assertIn("pretrained=True", smoke)
        self.assertIn("--confirm-model-download", smoke)
        self.assertIn("synthetic", smoke.lower())

    def test_pipeline_requires_hls_not_sentinel2_and_native_context(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn('BANDS = ["B02", "B03", "B04", "B05", "B06", "B07"]', source)
        self.assertIn("PATCH = 224", source)
        self.assertIn("Exactly four HLS S30 reflectance stacks", source)
        self.assertIn("Fmask QA rasters", source)
        self.assertIn("hls_s30_prithvi_inputs_prepared", source)
        self.assertIn("native 30 m", source.lower())
        self.assertIn("not a cavity probability", source)
        self.assertIn("pretrained=True", source)
        self.assertIn('coords_encoding=["time", "location"]', source)
        self.assertIn("zero-based day-of-year", (ROOT / "scripts" / "prithvi_feature_pooling.py").read_text(encoding="utf-8"))

if __name__ == "__main__":
    unittest.main()
