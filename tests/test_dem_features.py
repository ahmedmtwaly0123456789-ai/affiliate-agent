import importlib.util
import tempfile
import unittest
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

P = Path(__file__).resolve().parents[1] / "scripts" / "analyze-dem-raster.py"
S = importlib.util.spec_from_file_location("dem_analyzer", P)
M = importlib.util.module_from_spec(S)
S.loader.exec_module(M)


class DemFeatureTests(unittest.TestCase):
    def test_summary_statistics(self):
        result = M.summarize(np.array([1.0, 2.0, 3.0]))
        self.assertEqual(result["valid_pixels"], 3)
        self.assertEqual(result["median_m"], 2.0)

    def test_empty_summary(self):
        self.assertEqual(M.summarize(np.array([np.nan]))["valid_pixels"], 0)

    def test_target_sampling_classes(self):
        self.assertEqual(M.classify_target_sampling(0), "not_observable")
        self.assertEqual(M.classify_target_sampling(1), "single_native_pixel_context_only")
        self.assertEqual(M.classify_target_sampling(8), "sparse_native_sampling_context_only")
        self.assertEqual(M.classify_target_sampling(9), "adequate_for_internal_summary_only")

    def test_negative_target_sampling_rejected(self):
        with self.assertRaises(ValueError):
            M.classify_target_sampling(-1)

    def test_dem_analyzer_reads_target_bbox_separately(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "dem.tif")
            data = np.arange(441, dtype=np.float32).reshape(21, 21)
            with rasterio.open(
                path, "w", driver="GTiff", height=21, width=21, count=1,
                dtype="float32", crs="EPSG:4326",
                transform=from_origin(31.0, 0.001887, 10 / 111320, 10 / 111320),
                nodata=-9999,
            ) as dst:
                dst.write(data, 1)
            result = M.analyze(
                path,
                [31, 0, 31.001887, 0.001887],
                [31.00089831, 0.00089886, 31.00098814, 0.00098869],
            )
            self.assertEqual(result["target_valid_pixels"], 1)
            self.assertEqual(result["target_sampling_status"], "single_native_pixel_context_only")
            self.assertEqual(result["target_elevation_summary"]["valid_pixels"], 1)
            self.assertEqual(result["context_terrain"]["status"], "regional_terrain_context")


if __name__ == "__main__":
    unittest.main()
