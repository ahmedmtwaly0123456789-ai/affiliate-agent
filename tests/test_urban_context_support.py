import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "urban_context_support.py"
spec = importlib.util.spec_from_file_location("urban_context_support", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class UrbanContextSupportTests(unittest.TestCase):
    def test_reports_target_and_context_surface_fractions(self):
        target = np.array([[1, 1, 0], [0, 0, 0]], dtype=bool)
        context = np.array([[0, 0, 1], [1, 1, 1]], dtype=bool)
        building = np.array([[1, 0, 1], [0, 0, 1]], dtype=bool)
        result = module.summarize(target, context, {"building": building}, {"crs": "EPSG:32636"})
        self.assertEqual(result["target_pixels"], 2)
        self.assertEqual(result["context_pixels"], 4)
        self.assertEqual(result["layers"]["building"]["target"]["fraction"], 0.5)
        self.assertEqual(result["layers"]["building"]["context"]["fraction"], 0.5)
        self.assertIn("not evidence", result["layers"]["building"]["interpretation"])

    def test_nodata_is_excluded_from_denominator_and_coverage_reported(self):
        target = np.array([[1, 1, 0]], dtype=bool)
        context = np.array([[0, 0, 1]], dtype=bool)
        building = np.array([[1, 0, 0]], dtype=bool)
        valid = np.array([[1, 0, 1]], dtype=bool)
        result = module.summarize(target, context, {"building": building}, {}, {"building": valid})
        self.assertEqual(result["layers"]["building"]["target"]["fraction"], 1.0)
        self.assertEqual(result["layers"]["building"]["target"]["coverage_fraction"], 0.5)
        self.assertIsNone(result["layers"]["building"]["context"]["fraction"])
        self.assertIsNone(result["layers"]["building"]["target_minus_context_fraction"])

    def test_rejects_overlapping_target_and_context(self):
        with self.assertRaisesRegex(ValueError, "must not overlap"):
            module.summarize(np.array([[1, 0]], bool), np.array([[1, 1]], bool), {}, {})

    def test_rejects_grid_mismatch_without_resampling(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "a.tif", Path(d) / "b.tif"
            for path, transform in ((a, from_origin(0, 2, 1, 1)), (b, from_origin(1, 2, 1, 1))):
                with rasterio.open(path, "w", driver="GTiff", height=2, width=2, count=1,
                                   dtype="uint8", crs="EPSG:32636", transform=transform) as dst:
                    dst.write(np.ones((2, 2), dtype="uint8"), 1)
            _, _, ma = module._read_mask(a)
            _, _, mb = module._read_mask(b)
            with self.assertRaisesRegex(ValueError, "exactly match"):
                module._assert_same_grid(ma, mb, "Building")

    def test_rejects_crs_tagged_raster_without_affine_georeferencing(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "unlocated.tif"
            with rasterio.open(path, "w", driver="GTiff", height=2, width=2, count=1,
                               dtype="uint8", crs="EPSG:32636") as dst:
                dst.write(np.ones((2, 2), dtype="uint8"), 1)
            with self.assertRaisesRegex(ValueError, "no explicit affine georeferencing"):
                module._read_mask(path)

    def test_rejects_empty_target(self):
        with self.assertRaisesRegex(ValueError, "no pixels"):
            module.summarize(np.zeros((1, 2), bool), np.ones((1, 2), bool), {}, {})

    def test_cli_refuses_to_overwrite_input_through_alias(self):
        with tempfile.TemporaryDirectory() as d:
            target, context = Path(d) / "target.tif", Path(d) / "context.tif"
            for path, transform, values in (
                (target, from_origin(0, 2, 1, 1), np.array([[1, 0], [0, 0]], dtype="uint8")),
                (context, from_origin(0, 2, 1, 1), np.array([[0, 1], [1, 1]], dtype="uint8")),
            ):
                with rasterio.open(path, "w", driver="GTiff", height=2, width=2, count=1,
                                   dtype="uint8", crs="EPSG:32636", transform=transform) as dst:
                    dst.write(values, 1)
            alias = Path(d) / "target-alias.tif"
            alias.symlink_to(target)
            before = target.read_bytes()
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), "--target-mask", str(target),
                 "--context-mask", str(context), "--output", str(alias)],
                capture_output=True, text=True
            )
            self.assertEqual(proc.returncode, 2)
            self.assertIn("must not identify or alias", proc.stderr)
            self.assertEqual(target.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
