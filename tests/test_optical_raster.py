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


SCRIPT = os.path.join(os.path.dirname(__file__), "..", "scripts", "analyze-optical-raster.py")
SPEC = importlib.util.spec_from_file_location("optical_raster_analyzer", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class OpticalRasterTests(unittest.TestCase):
    def test_target_sampling_classification_boundaries(self):
        self.assertEqual(MODULE.classify_target_sampling(0), "not_observable")
        self.assertEqual(MODULE.classify_target_sampling(1), "single_native_pixel_context_only")
        self.assertEqual(MODULE.classify_target_sampling(2), "sparse_native_sampling_context_only")
        self.assertEqual(MODULE.classify_target_sampling(8), "sparse_native_sampling_context_only")
        self.assertEqual(MODULE.classify_target_sampling(9), "adequate_for_internal_summary_only")
        with self.assertRaises(ValueError):
            MODULE.classify_target_sampling(-1)

    def create_raster(self, path, width=21, height=21, pixel_size=10):
        transform = from_origin(31.0, 0.001887, pixel_size / 111320, pixel_size / 111320)
        data = np.zeros((5, height, width), dtype=np.float32)
        data[0] = 0.10  # B02 blue
        data[1] = 0.15  # B03 green
        data[2] = 0.20  # B04 red
        data[3] = 0.60  # B08 NIR
        data[4] = 0.30  # B11 SWIR
        with rasterio.open(path, "w", driver="GTiff", height=height, width=width,
                           count=5, dtype=data.dtype, crs="EPSG:4326",
                           transform=transform, nodata=-9999) as dst:
            dst.write(data)

    def run_script(self, path, bbox, target_bbox=None, min_pixels=9):
        command = [sys.executable, SCRIPT, "--input", path, "--bbox", bbox,
                   "--min-pixels", str(min_pixels)]
        if target_bbox:
            command.extend(["--target-bbox", target_bbox])
        return subprocess.run(command, capture_output=True, text=True, check=False)

    def test_context_indices_are_computed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "synthetic.tif")
            self.create_raster(path)
            result = self.run_script(path, "31,0,31.001887,0.001887")
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["context_sampling_status"], "adequate_for_summary")
            self.assertIn("NDVI", payload["context_indices"])
            self.assertGreater(payload["context_indices"]["NDVI"]["mean"], 0)

    def test_single_pixel_target_is_reported_but_not_overinterpreted(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "synthetic.tif")
            self.create_raster(path)
            result = self.run_script(path, "31,0,31.001887,0.001887",
                                     "31.00089831,0.00089886,31.00098814,0.00098869")
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["target_sampling_status"], "single_native_pixel_context_only")
            self.assertEqual(payload["interpretation_status"], "limited_context_only")
            self.assertEqual(payload["target_vs_context"], {})
            self.assertEqual(payload["valid_target_pixels"], 1)
            self.assertIn("Only 1 valid native raster sample", payload["target_interpretation"])

    def test_invalid_bbox_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "synthetic.tif")
            self.create_raster(path)
            result = self.run_script(path, "31,27,30,28")
            self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
