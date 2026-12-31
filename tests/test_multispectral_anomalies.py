import importlib.util
import pathlib
import unittest
import numpy as np

path = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "analyze-multispectral-anomalies.py"
spec = importlib.util.spec_from_file_location("multispectral_anomalies", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class MultispectralAnomalyTests(unittest.TestCase):
    def test_invalid_target_bbox_is_rejected(self):
        with self.assertRaises(ValueError):
            module.validate_bbox([10, 20, 9, 21])

    def test_target_sampling_preserves_single_native_pixel_as_limited_context(self):
        self.assertEqual(module.classify_target_sampling(0), "not_observable")
        self.assertEqual(module.classify_target_sampling(1), "single_native_pixel_context_only")

    def test_target_sampling_distinguishes_sparse_from_multi_pixel_summary(self):
        self.assertEqual(module.classify_target_sampling(2), "sparse_native_sampling_context_only")
        self.assertEqual(module.classify_target_sampling(8), "sparse_native_sampling_context_only")
        self.assertEqual(module.classify_target_sampling(9), "adequate_for_internal_summary_only")

    def test_negative_target_pixel_count_is_rejected(self):
        with self.assertRaises(ValueError):
            module.classify_target_sampling(-1)

    def test_robust_scale_handles_constant_band(self):
        x = np.array([[1, 2, 4], [2, 2, 5], [3, 2, 6], [4, 2, 7]], dtype=float)
        z, center, scale = module.robust_scale(x)
        self.assertTrue(np.isfinite(z).all())
        self.assertGreater(scale[1], 0)

    def test_lisa_has_no_edge_wraparound(self):
        score = np.zeros((3, 3), dtype=float)
        score[0, 0] = 10
        valid = np.ones((3, 3), dtype=bool)
        result = module.lisa_local_moran(score, valid)
        self.assertTrue(np.isfinite(result[0, 0]))
        self.assertTrue(np.isfinite(result[2, 2]))

    def test_low_sample_count_returns_not_observable(self):
        z = np.random.default_rng(4).normal(size=(12, 5))
        result = module.fit_models(z, z, 4, 3, np.arange(12))
        self.assertEqual(result["status"], "not_observable")
        self.assertIn("insufficient_valid_background_samples", result["reason"])

    def test_all_unsupervised_methods_return_separate_maps(self):
        rng = np.random.default_rng(42)
        z = rng.normal(size=(120, 5))
        result = module.fit_models(z, z, 12, 10, np.arange(120))
        self.assertEqual(result["status"], "context_surface_anomaly_screened")
        expected = {"pca_residual", "rx_global", "isolation_forest", "lof",
                    "one_class_svm", "kmeans_cluster", "dbscan_cluster",
                    "lisa_local_moran_rx"}
        self.assertEqual(set(result["maps"]), expected)
        self.assertNotIn("cavity_probability", result)


if __name__ == "__main__":
    unittest.main()
