import importlib.util
import pathlib
import unittest
import numpy as np

path = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "hls_quality_mask.py"
spec = importlib.util.spec_from_file_location("hls_quality_mask", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class HlsQualityMaskTests(unittest.TestCase):
    def test_cloud_shadow_adjacency_snow_and_water_are_masked(self):
        values = np.array([[0, 2, 4, 8, 16, 32]], dtype=np.uint8)
        clear, aerosol = module.decode_fmask(values)
        self.assertEqual(clear.tolist(), [[True, False, False, False, False, False]])
        self.assertEqual(aerosol.shape, values.shape)

    def test_aerosol_levels_are_reported_but_not_hard_masked(self):
        values = np.array([[0, 64, 128, 192]], dtype=np.uint8)
        clear, aerosol = module.decode_fmask(values)
        self.assertTrue(clear.all())
        self.assertEqual(aerosol.tolist(), [[0, 1, 2, 3]])
        self.assertEqual(module.aerosol_histogram(values), {
            "climatology": 1, "low": 1, "medium": 1, "high": 1
        })

    def test_invalid_qa_bits_combine_with_aerosol_bits(self):
        values = np.array([[64 + 2, 192 + 32]], dtype=np.uint8)
        clear, _ = module.decode_fmask(values)
        self.assertFalse(clear.any())

    def test_rejects_out_of_range_or_non_integral_values(self):
        with self.assertRaises(ValueError):
            module.decode_fmask(np.array([256], dtype=np.int16))
        with self.assertRaises(ValueError):
            module.decode_fmask(np.array([1.5], dtype=np.float32))

    def test_aerosol_histogram_valid_mask_shape_is_checked(self):
        with self.assertRaises(ValueError):
            module.aerosol_histogram(np.zeros((2, 2), dtype=np.uint8),
                                     valid_mask=np.ones((2, 1), dtype=bool))


if __name__ == "__main__":
    unittest.main()
