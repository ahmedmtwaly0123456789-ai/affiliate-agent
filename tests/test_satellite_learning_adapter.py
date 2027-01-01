import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin
from rasterio.warp import transform

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("satellite_learning_adapter", ROOT / "scripts/build-satellite-learning-sample.py")
adapter = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(adapter)


class SatelliteLearningAdapterTests(unittest.TestCase):
    def make_raster(self, path, data, descriptions=("B02", "B03"), transform=None):
        profile = {"driver": "GTiff", "height": data.shape[1], "width": data.shape[2],
                   "count": data.shape[0], "dtype": "float32", "crs": "EPSG:32636",
                   "transform": transform or from_origin(300000, 3100000, 10, 10), "nodata": -9999}
        with rasterio.open(path, "w", **profile) as dst:
            dst.write(data)
            for i, name in enumerate(descriptions, 1):
                dst.set_band_description(i, name)

    def config(self, root, paths, **extra):
        scenes = [{"acquisition_date": f"2026-01-{10+i:02d}", "asset_path": p.name,
                   "source": f"ESA:scene-{i}", "scale_factor": 0.001} for i, p in enumerate(paths)]
        value = {"sample_id": "test-sample", "split_group": "site-1", "modality": "sentinel2",
                 "center_wgs84": {"latitude": float(transform("EPSG:32636", "EPSG:4326", [300100], [3099900])[1][0]), "longitude": float(transform("EPSG:32636", "EPSG:4326", [300100], [3099900])[0][0])},
                 "patch_width_pixels": 4, "patch_height_pixels": 4,
                 "band_names": ["B02", "B03"], "scenes": scenes}
        value.update(extra)
        config = root / "config.json"
        config.write_text(json.dumps(value), encoding="utf-8")
        return config

    def test_builds_tensor_and_lineage_without_resampling(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Center in the middle of the UTM raster.
            paths = [root / f"scene-{i}.tif" for i in range(2)]
            for i, path in enumerate(paths):
                self.make_raster(path, np.full((2, 20, 20), i + 1, dtype=np.float32))
            config = self.config(root, paths)
            result = adapter.build(config, root / "out")
            self.assertEqual(result["status"], "sample_prepared")
            with np.load(root / "out" / "test-sample.npz") as sample:
                self.assertEqual(sample["x"].shape, (2, 2, 4, 4))
                self.assertTrue(sample["valid_mask"].all())
                self.assertAlmostEqual(float(sample["x"][0, 0, 0, 0]), 0.001)
            row = json.loads((root / "out" / "dataset-manifest.jsonl").read_text().splitlines()[0])
            self.assertEqual(row["label"]["type"], "none")
            self.assertEqual(row["split_group"], "site-1")

    def test_rejects_grid_mismatch_instead_of_resampling(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a, b = root / "a.tif", root / "b.tif"
            self.make_raster(a, np.ones((2, 20, 20), dtype=np.float32))
            self.make_raster(b, np.ones((2, 20, 20), dtype=np.float32),
                             transform=from_origin(300001, 3100000, 10, 10))
            with self.assertRaisesRegex(ValueError, "resampling is prohibited"):
                adapter.build(self.config(root, [a, b]), root / "out")

    def test_rejects_missing_source_asset(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            missing = root / "missing.tif"
            with self.assertRaisesRegex(ValueError, "Raster asset missing"):
                adapter.build(self.config(root, [missing]), root / "out")


if __name__ == "__main__":
    unittest.main()
