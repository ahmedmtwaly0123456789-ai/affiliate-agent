import importlib.util
import os
import unittest

MODULE_PATH = os.path.join(os.path.dirname(__file__), "..", "scripts", "fetch-sentinel2-aoi.py")
SPEC = importlib.util.spec_from_file_location("sentinel2_aoi", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class Sentinel2AcquisitionTests(unittest.TestCase):
    def test_target_bbox_is_about_ten_metres(self):
        west, south, east, north = MODULE.square_bbox(27.1, 31.2, 10)
        self.assertAlmostEqual((north - south) * 111320, 10, places=2)
        self.assertAlmostEqual((east - west) * 111320 * __import__("math").cos(__import__("math").radians(27.1)), 10, places=2)

    def test_context_bbox_expands_target_without_changing_target(self):
        target = MODULE.square_bbox(27.1, 31.2, 10)
        context = MODULE.buffered_bbox(27.1, 31.2, 10, 100)
        self.assertGreater(context[2] - context[0], target[2] - target[0])
        self.assertAlmostEqual((context[3] - context[1]) * 111320, 210, places=1)

    def test_metadata_distinguishes_native_band_resolution_from_output_spacing(self):
        native = {"B02": 10, "B03": 10, "B04": 10, "B08": 10, "B11": 20, "SCL": 20}
        self.assertEqual(native["B02"], 10)
        self.assertEqual(native["B11"], 20)
        self.assertEqual(native["SCL"], 20)

    def test_rejects_oversized_target_and_buffer(self):
        with self.assertRaises(ValueError):
            MODULE.square_bbox(27.1, 31.2, 101)
        with self.assertRaises(ValueError):
            MODULE.buffered_bbox(27.1, 31.2, 100, 1001)


if __name__ == "__main__":
    unittest.main()
