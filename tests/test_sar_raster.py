import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

import numpy as np
import rasterio
from rasterio.transform import from_origin

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "scripts", "analyze-sar-raster.py")
SPEC = importlib.util.spec_from_file_location("sar_raster_analyzer", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class SarRasterTests(unittest.TestCase):
    def test_target_sampling_classification_boundaries(self):
        self.assertEqual(MODULE.classify_target_sampling(0), "not_observable")
        self.assertEqual(MODULE.classify_target_sampling(1), "single_native_pixel_context_only")
        self.assertEqual(MODULE.classify_target_sampling(2), "sparse_native_sampling_context_only")
        self.assertEqual(MODULE.classify_target_sampling(8), "sparse_native_sampling_context_only")
        self.assertEqual(MODULE.classify_target_sampling(9), "adequate_for_internal_summary_only")
        with self.assertRaises(ValueError):
            MODULE.classify_target_sampling(-1)

    def test_target_pixel_is_retained_as_limited_context(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "sar.tif")
            data = np.ones((2, 21, 21), dtype=np.float32)
            data[0] *= 0.2
            data[1] *= 0.05
            with rasterio.open(path, "w", driver="GTiff", height=21, width=21, count=2,
                               dtype="float32", crs="EPSG:4326",
                               transform=from_origin(31, 0.001887, 10/111320, 10/111320),
                               nodata=-9999) as dst:
                dst.write(data)
            result = subprocess.run([
                sys.executable, SCRIPT, "--input", path,
                "--context-bbox", "31,0,31.001887,0.001887",
                "--target-bbox", "31.00089831,0.00089886,31.00098814,0.00098869"
            ], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["valid_target_pixels"], 1)
            self.assertEqual(payload["target_sampling_status"], "single_native_pixel_context_only")
            self.assertIn("Only 1 valid target sample", payload["target_interpretation"])
            self.assertIn("VV_dB", payload["context_stats"])
            self.assertEqual(payload["target_vs_context"], {})


    def test_grid_spacing_does_not_call_geographic_degrees_metres(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "geo.tif")
            with rasterio.open(path, "w", driver="GTiff", height=2, width=2, count=2,
                               dtype="float32", crs="EPSG:4326",
                               transform=from_origin(31, 1, 0.0001, 0.0001)) as dst:
                dst.write(np.ones((2, 2, 2), dtype=np.float32))
            with rasterio.open(path) as src:
                spacing = MODULE.raster_grid_spacing(src)
            self.assertEqual(spacing["units"], "degrees")
            self.assertFalse(spacing["metres_reported"])

    def test_projected_grid_spacing_is_reported_separately_from_native_resolution(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "sar.tif")
            sidecar = path + ".json"
            with rasterio.open(path, "w", driver="GTiff", height=20, width=20, count=2,
                               dtype="float32", crs="EPSG:32636",
                               transform=from_origin(500000, 1000000, 10, 10)) as dst:
                dst.write(np.ones((2, 20, 20), dtype=np.float32))
            metadata = {
                "sensor": "Sentinel-1 IW GRD",
                "polarizations": ["VV", "VH"],
                "backscatter": "Gamma0 ellipsoid, linear power",
                "orbit_direction": "DESCENDING",
                "acquisition_window": ["2026-01-01", "2026-01-31"],
                "requested_output_spacing_m": 10,
                "native_resolution_range_azimuth_m": {
                    "range": [20.3, 20.5], "azimuth": [22.5, 22.6], "beam_dependent": True
                },
                "raster": {"width": 20, "height": 20}
            }
            with open(sidecar, "w", encoding="utf-8") as handle:
                json.dump(metadata, handle)
            result = MODULE.analyze(path, [15.0, 0.0, 15.0018, 0.0018],
                                    [15.0008, 0.0008, 15.0009, 0.0009], metadata_path=sidecar)
            self.assertEqual(result["raster_grid_spacing"]["units"], "metres")
            self.assertAlmostEqual(result["raster_grid_spacing"]["x"], 10.0)
            self.assertEqual(result["acquisition_provenance"]["status"], "validated_sidecar")
            self.assertEqual(result["acquisition_provenance"]["effective_native_resolution_range_azimuth_m"]["range"], [20.3, 20.5])
            self.assertIn("not necessarily independent", result["sample_count_caveat"])

    def test_invalid_polarization_sidecar_is_rejected(self):
        class Dummy:
            width = 10
            height = 10
        with tempfile.TemporaryDirectory() as directory:
            sidecar = os.path.join(directory, "bad.json")
            with open(sidecar, "w", encoding="utf-8") as handle:
                json.dump({"sensor": "Sentinel-1 IW GRD", "polarizations": ["VV"],
                           "backscatter": "Gamma0 ellipsoid, linear power"}, handle)
            with self.assertRaisesRegex(ValueError, "both VV and VH"):
                MODULE.load_provenance(sidecar, Dummy())


if __name__ == "__main__":
    unittest.main()
