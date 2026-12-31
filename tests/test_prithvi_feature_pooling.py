import importlib.util
import pathlib
import unittest
import numpy as np

path = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "prithvi_feature_pooling.py"
spec = importlib.util.spec_from_file_location("prithvi_feature_pooling", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class PrithviFeaturePoolingTests(unittest.TestCase):
    def test_temporal_coordinates_use_zero_based_day_of_year(self):
        result = module.build_temporal_coordinates(["2025-01-01", "2025-12-31"])
        self.assertEqual(result, [[2025, 0], [2025, 364]])
        leap = module.build_temporal_coordinates(["2024-12-31"])
        self.assertEqual(leap, [[2024, 365]])

    def test_pool_batch_tokens_embedding(self):
        x = np.ones((1, 197, 192), dtype=np.float32)
        pooled = module.pool_feature_array(x)
        self.assertEqual(pooled.shape, (192,))
        self.assertTrue(np.allclose(pooled, 1))

    def test_pool_channel_first_spatiotemporal_features(self):
        x = np.ones((1, 192, 4, 14, 14), dtype=np.float32) * 3
        pooled = module.pool_feature_array(x)
        self.assertEqual(pooled.shape, (192,))
        self.assertTrue(np.allclose(pooled, 3))

    def test_pool_time_channel_height_width_features(self):
        x = np.ones((1, 4, 192, 14, 14), dtype=np.float32) * 5
        pooled = module.pool_feature_array(x)
        self.assertEqual(pooled.shape, (192,))
        self.assertTrue(np.allclose(pooled, 5))

    def test_pool_channel_last_features(self):
        x = np.ones((1, 4, 14, 14, 192), dtype=np.float32) * 7
        pooled = module.pool_feature_array(x)
        self.assertEqual(pooled.shape, (192,))
        self.assertTrue(np.allclose(pooled, 7))

    def test_rejects_unknown_feature_shape(self):
        with self.assertRaises(ValueError):
            module.pool_feature_array(np.ones((1, 10, 10), dtype=np.float32))

    def test_rejects_non_finite_embedding(self):
        x = np.ones((1, 10, 192), dtype=np.float32)
        x[0, 0, 0] = np.nan
        with self.assertRaises(ValueError):
            module.pool_feature_array(x)


if __name__ == "__main__":
    unittest.main()
