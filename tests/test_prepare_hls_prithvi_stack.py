import importlib.util
import json
import pathlib
import tempfile
import unittest

import numpy as np
import rasterio
from rasterio.transform import from_origin
from rasterio.warp import transform

path = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "prepare-hls-prithvi-stack.py"
spec = importlib.util.spec_from_file_location("prepare_hls_prithvi_stack", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

BANDS = ["B02", "B03", "B04", "B05", "B06", "B07"]


class PrepareHlsPrithviStackTests(unittest.TestCase):
    def make_manifest(self, root, alter=None):
        transform_grid = from_origin(500000, 2000000, 30, 30)
        crs = "EPSG:32636"
        x = 500000 + 112 * 30 + 15
        y = 2000000 - 112 * 30 - 15
        lon, lat = transform(crs, "EPSG:4326", [x], [y])
        scenes = []
        dates = ("2025-01-01", "2025-01-13", "2025-01-25", "2025-02-06")
        for index, date_text in enumerate(dates):
            day = __import__("datetime").date.fromisoformat(date_text).timetuple().tm_yday
            token = f"2025{day:03d}"
            scene_dir = root / f"scene-{index}"
            scene_dir.mkdir()
            bands = {}
            for band_index, band in enumerate(BANDS):
                prefix = "HLS.S30.T36SAB."
                if alter == "l30" and index == 0:
                    prefix = "HLS.L30.T36SAB."
                filename = f"{prefix}{token}T080000.v2.0.{band}.tif"
                file_path = scene_dir / filename
                profile = {
                    "driver": "GTiff", "height": 224, "width": 224, "count": 1,
                    "dtype": "int16", "crs": crs, "transform": transform_grid,
                    "nodata": -9999
                }
                with rasterio.open(file_path, "w", **profile) as dst:
                    dst.write(np.full((224, 224), 1000 + band_index, dtype=np.int16), 1)
                bands[band] = str(file_path)
            qa_path = scene_dir / f"HLS.S30.T36SAB.{token}T080000.v2.0.Fmask.tif"
            qa_transform = transform_grid
            if alter == "qa_grid" and index == 0:
                qa_transform = from_origin(500030, 2000000, 30, 30)
            qa_profile = {
                "driver": "GTiff", "height": 224, "width": 224, "count": 1,
                "dtype": "uint8", "crs": crs, "transform": qa_transform, "nodata": 255
            }
            with rasterio.open(qa_path, "w", **qa_profile) as dst:
                dst.write(np.zeros((224, 224), dtype=np.uint8), 1)
            scenes.append({"date": date_text, "bands": bands, "fmask": str(qa_path)})
        manifest_path = root / "manifest.json"
        manifest_path.write_text(json.dumps({"scenes": scenes}), encoding="utf-8")
        return str(manifest_path), lat[0], lon[0]

    def test_resolves_official_lp_daac_urls_and_rejects_untrusted_hosts(self):
        base = pathlib.Path("/tmp/hls-manifest")
        url = "https://data.lpdaac.earthdatacloud.nasa.gov/lp-prod-protected/example.tif"
        self.assertEqual(module.resolve_asset_path(url, base), url)
        with self.assertRaises(ValueError):
            module.resolve_asset_path("https://example.com/fake.tif", base)
        self.assertEqual(module.resolve_asset_path("scene/B02.tif", base),
                         str((base / "scene/B02.tif").resolve()))

    def test_builds_four_aligned_stacks_and_matching_fmask_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            manifest, lat, lon = self.make_manifest(root)
            output = module.prepare(manifest, lat, lon, root / "out")
            self.assertEqual(output["status"], "hls_s30_prithvi_inputs_prepared")
            self.assertEqual(len(output["data_files"]), 4)
            self.assertEqual(len(output["qa_files"]), 4)
            for stack_path, qa_path in zip(output["data_files"], output["qa_files"]):
                with rasterio.open(stack_path) as stack, rasterio.open(qa_path) as qa:
                    self.assertEqual((stack.width, stack.height, stack.count), (224, 224, 6))
                    self.assertEqual((qa.width, qa.height, qa.count), (224, 224, 1))
                    self.assertEqual(list(stack.descriptions), BANDS)
                    self.assertEqual(tuple(stack.transform), tuple(qa.transform))
                    self.assertEqual(stack.transform.c, 500000)
                    self.assertEqual(stack.transform.f, 2000000)
            self.assertTrue((root / "out" / "prithvi-input-manifest.json").exists())

    def test_rejects_l30_band_files_for_s30_pretraining_channel_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            manifest, lat, lon = self.make_manifest(root, alter="l30")
            with self.assertRaises(ValueError):
                module.prepare(manifest, lat, lon, root / "out")

    def test_rejects_fmask_on_a_different_grid(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            manifest, lat, lon = self.make_manifest(root, alter="qa_grid")
            with self.assertRaises(ValueError):
                module.prepare(manifest, lat, lon, root / "out")

    def test_rejects_missing_or_duplicate_bands(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            manifest, lat, lon = self.make_manifest(root)
            payload = json.loads(pathlib.Path(manifest).read_text())
            del payload["scenes"][0]["bands"]["B07"]
            pathlib.Path(manifest).write_text(json.dumps(payload))
            with self.assertRaises(ValueError):
                module.prepare(manifest, lat, lon, root / "out")


if __name__ == "__main__":
    unittest.main()
