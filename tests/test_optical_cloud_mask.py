import importlib.util
import unittest
from pathlib import Path
import numpy as np

P = Path(__file__).resolve().parents[1] / "scripts" / "analyze-optical-raster.py"
S = importlib.util.spec_from_file_location("optical_analyzer", P)
M = importlib.util.module_from_spec(S)
S.loader.exec_module(M)

class OpticalCloudMaskTests(unittest.TestCase):
    def test_scl_cloud_and_shadow_classes_are_removed(self):
        common = np.ones((1, 8), dtype=bool)
        scl = np.array([[2, 4, 5, 6, 3, 7, 8, 9]], dtype=np.float32)
        masked, stats = M.apply_scl_mask(common, scl)
        self.assertEqual(masked.tolist(), [[True, True, True, True, False, False, False, False]])
        self.assertEqual(stats["rejected_pixels"], 4)
        self.assertEqual(stats["excluded_classes"], [0, 1, 3, 7, 8, 9, 10, 11])
        self.assertTrue(stats["applied"])

    def test_legacy_input_is_explicitly_unmasked(self):
        common = np.ones((2, 2), dtype=bool)
        masked, stats = M.apply_scl_mask(common, None)
        self.assertTrue(np.array_equal(masked, common))
        self.assertFalse(stats["applied"])

if __name__ == "__main__":
    unittest.main()
