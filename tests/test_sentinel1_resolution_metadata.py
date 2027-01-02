import importlib.util
import os
import unittest

MODULE_PATH = os.path.join(os.path.dirname(__file__), "..", "scripts", "fetch-sentinel1-aoi.py")
SPEC = importlib.util.spec_from_file_location("sentinel1_aoi", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class Sentinel1ResolutionMetadataTests(unittest.TestCase):
    def test_900_square_metre_target_limit_matches_the_optical_pipeline(self):
        self.assertEqual(MODULE.validate_target_and_buffer(30, 0), (30, 0))
        self.assertEqual(MODULE.validate_target_and_buffer(1, 1000), (1, 1000))
        with self.assertRaises(ValueError):
            MODULE.validate_target_and_buffer(30.01, 100)
        with self.assertRaises(ValueError):
            MODULE.validate_target_and_buffer(10, 1000.1)

    def test_iw_grd_effective_resolution_is_distinguished_from_pixel_spacing(self):
        resolution = MODULE.IW_GRD_HR_NATIVE_RESOLUTION_RANGE_AZIMUTH_M
        self.assertEqual(resolution["range"], [20.3, 20.5])
        self.assertEqual(resolution["azimuth"], [22.5, 22.6])


if __name__ == "__main__":
    unittest.main()
