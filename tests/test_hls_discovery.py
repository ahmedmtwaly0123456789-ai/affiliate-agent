import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("discover_hls", ROOT / "scripts" / "discover-hls-aoi.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

class HLSDiscoveryTests(unittest.TestCase):
    def test_context_covers_prithvi_native_patch(self):
        bbox = MODULE.context_bbox(27.0, 31.0, 6720)
        self.assertLess(bbox[0], 31.0)
        self.assertGreater(bbox[2], 31.0)
        self.assertLess(bbox[1], 27.0)
        self.assertGreater(bbox[3], 27.0)

    def test_rejects_context_smaller_than_model_patch(self):
        with self.assertRaises(ValueError):
            MODULE.context_bbox(27.0, 31.0, 6000)

    def test_requires_six_hls_bands_and_same_tile(self):
        def item(name, dt, bands, tile="T36RUV", cloud=10):
            return {"id": f"HLS.S30.{tile}.{dt}.v2.0", "datetime": dt,
                    "tile": tile, "cloud_cover": cloud,
                    "band_assets": {b: f"https://example.invalid/{b}.tif" for b in bands}}
        items = [item(str(i), f"2024-0{i}-01T00:00:00Z", MODULE.BANDS) for i in range(1,5)]
        items.append(item("5", "2024-05-01T00:00:00Z", MODULE.BANDS[:5]))
        stacks = MODULE.select_candidate_stack(items)
        self.assertEqual(len(stacks), 1)
        self.assertEqual(len(stacks[0]["scenes"]), 4)
        self.assertEqual(stacks[0]["tile"], "T36RUV")

if __name__ == "__main__":
    unittest.main()
