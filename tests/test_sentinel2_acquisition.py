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

    def test_output_grid_spacing_uses_cli_target_and_buffer_dimensions(self):
        width, spacing = MODULE.output_grid_dimensions(10, 101.5)
        self.assertEqual(width, 22)
        self.assertAlmostEqual(spacing, 213 / 22, places=6)

    def test_output_grid_spacing_accepts_thirty_metre_target(self):
        width, spacing = MODULE.output_grid_dimensions(30, 0)
        self.assertEqual(width, 3)
        self.assertAlmostEqual(spacing, 10, places=6)

    def test_output_grid_spacing_handles_one_metre_target_without_buffer(self):
        width, spacing = MODULE.output_grid_dimensions(1, 0)
        self.assertEqual(width, 1)
        self.assertEqual(spacing, 1)

    def test_output_grid_spacing_uses_large_cli_buffer_not_environment_defaults(self):
        width, spacing = MODULE.output_grid_dimensions(10, 1000)
        self.assertEqual(width, 201)
        self.assertAlmostEqual(spacing, 2010 / 201, places=6)

    def test_metadata_distinguishes_native_band_resolution_from_output_spacing(self):
        self.assertEqual(MODULE.NATIVE_BAND_RESOLUTION_M["B02"], 10)
        self.assertEqual(MODULE.NATIVE_BAND_RESOLUTION_M["B11"], 20)
        self.assertEqual(MODULE.NATIVE_BAND_RESOLUTION_M["SCL"], 20)

    def test_accepts_maximum_thirty_metre_target(self):
        west, south, east, north = MODULE.square_bbox(27.1, 31.2, 30)
        self.assertAlmostEqual((north - south) * 111320, 30, places=2)

    def test_rejects_targets_above_nine_hundred_square_metres(self):
        with self.assertRaises(ValueError):
            MODULE.square_bbox(27.1, 31.2, 30.01)
        with self.assertRaises(ValueError):
            MODULE.buffered_bbox(27.1, 31.2, 100, 1001)


if __name__ == "__main__":
    unittest.main()
