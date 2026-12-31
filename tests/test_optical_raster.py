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


class OpticalRasterTests(unittest.TestCase):
    def create_raster(self, path, width=5, height=5, pixel_size=2):
        transform = from_origin(31.0, 27.00009, pixel_size / 111320, pixel_size / 111320)
        data = np.zeros((11, height, width), dtype=np.uint16)
        data[1] = 1000   # blue
        data[2] = 1500   # green
        data[3] = 2000   # red
        data[7] = 6000   # NIR
        data[10] = 3000  # SWIR
        with rasterio.open(path, "w", driver="GTiff", height=height, width=width,
                           count=11, dtype=data.dtype, crs="EPSG:4326",
                           transform=transform, nodata=0) as dst:
            dst.write(data)

    def run_script(self, path, bbox, min_pixels=9):
        return subprocess.run(
            [sys.executable, SCRIPT, "--input", path, "--bbox", bbox,
             "--min-pixels", str(min_pixels), "--band-map", "B02=2,B03=3,B04=4,B08=8,B11=11"],
            capture_output=True, text=True, check=False
        )

    def test_small_area_with_enough_pixels_computes_indices(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "synthetic.tif")
            self.create_raster(path)
            result = self.run_script(path, "31,27,31.00009,27.00009")
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["spatial_sampling_status"], "adequate_for_summary")
            self.assertIn("NDVI", payload["indices"])
            self.assertGreater(payload["indices"]["NDVI"]["mean"], 0)

    def test_too_few_pixels_is_flagged_not_interpreted(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "synthetic.tif")
            self.create_raster(path)
            result = self.run_script(path, "31,27,31.000005,27.000005")
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["spatial_sampling_status"], "insufficient_spatial_sampling")
            self.assertEqual(payload["indices"], {})

    def test_invalid_bbox_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "synthetic.tif")
            self.create_raster(path)
            result = self.run_script(path, "31,27,30,28")
            self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
