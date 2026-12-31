import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

import numpy as np
import rasterio
from rasterio.transform import from_origin

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "scripts", "analyze-sar-raster.py")
SPEC = importlib.util.spec_from_file_location("sar_raster_analyzer", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class SarRasterTests(unittest.TestCase):
    def test_target_sampling_classification_boundaries(self):
        self.assertEqual(MODULE.classify_target_sampling(0), "not_observable")
        self.assertEqual(MODULE.classify_target_sampling(1), "single_native_pixel_context_only")
        self.assertEqual(MODULE.classify_target_sampling(2), "sparse_native_sampling_context_only")
        self.assertEqual(MODULE.classify_target_sampling(8), "sparse_native_sampling_context_only")
        self.assertEqual(MODULE.classify_target_sampling(9), "adequate_for_internal_summary_only")
        with self.assertRaises(ValueError):
            MODULE.classify_target_sampling(-1)

    def test_target_pixel_is_retained_as_limited_context(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "sar.tif")
            data = np.ones((2, 21, 21), dtype=np.float32)
            data[0] *= 0.2
            data[1] *= 0.05
            with rasterio.open(path, "w", driver="GTiff", height=21, width=21, count=2,
                               dtype="float32", crs="EPSG:4326",
                               transform=from_origin(31, 0.001887, 10/111320, 10/111320),
                               nodata=-9999) as dst:
                dst.write(data)
            result = subprocess.run([
                sys.executable, SCRIPT, "--input", path,
                "--context-bbox", "31,0,31.001887,0.001887",
                "--target-bbox", "31.00089831,0.00089886,31.00098814,0.00098869"
            ], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["valid_target_pixels"], 1)
            self.assertEqual(payload["target_sampling_status"], "single_native_pixel_context_only")
            self.assertIn("Only 1 valid target sample", payload["target_interpretation"])
            self.assertIn("VV_dB", payload["context_stats"])
            self.assertEqual(payload["target_vs_context"], {})


if __name__ == "__main__":
    unittest.main()
