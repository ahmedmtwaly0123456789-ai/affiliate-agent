import importlib.util
import pathlib
import unittest

path = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "compute-hls-context-bbox.py"
spec = importlib.util.spec_from_file_location("compute_hls_context_bbox", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class HlsContextBboxTests(unittest.TestCase):
    def test_default_bbox_is_for_224_by_30m_patch(self):
        bbox = module.context_bbox(0, 0)
        self.assertEqual(len(bbox), 4)
        self.assertAlmostEqual(bbox[0], -bbox[2], places=8)
        self.assertAlmostEqual(bbox[1], -bbox[3], places=8)
        self.assertLess(bbox[2] - bbox[0], 0.07)
        self.assertLess(bbox[3] - bbox[1], 0.07)

    def test_bbox_scales_with_patch_size(self):
        small = module.context_bbox(35, -100, 1000)
        large = module.context_bbox(35, -100, 6720)
        self.assertLess(small[2] - small[0], large[2] - large[0])
        self.assertLess(small[3] - small[1], large[3] - large[1])

    def test_rejects_invalid_coordinates_and_polar_longitude(self):
        with self.assertRaises(ValueError):
            module.context_bbox(91, 0)
        with self.assertRaises(ValueError):
            module.context_bbox(0, 181)
        with self.assertRaises(ValueError):
            module.context_bbox(90, 0)

    def test_rejects_bbox_crossing_world_boundary(self):
        with self.assertRaises(ValueError):
            module.context_bbox(0, 179.99)


if __name__ == "__main__":
    unittest.main()
