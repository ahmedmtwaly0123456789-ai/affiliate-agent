import importlib.util
import json
import pathlib
import tempfile
import unittest

import numpy as np
import rasterio
from rasterio.transform import from_origin

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "validate_hyp3_los_stack", ROOT / "scripts" / "validate-hyp3-los-stack.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def make_pair(root, index, ref, sec, ref_x=500000):
    filename = f"pair{index}_los_disp.tif"
    raster = root / filename
    with rasterio.open(
        raster, "w", driver="GTiff", height=3, width=3, count=1,
        dtype="float32", crs="EPSG:32636",
        transform=from_origin(500000, 1000, 40, 40), nodata=-9999
    ) as dst:
        dst.write(np.ones((3, 3), dtype=np.float32) * index, 1)
    result = {
        "method_version": "hyp3-insar-results-v1", "status": "downloaded_and_summarized",
        "job_id": f"job-{index}", "download_performed": True,
        "product_summary": {
            "effective_resolution_m": 40, "target_side_m": 10,
            "target_observability": "not_observable_at_target_scale",
            "pair_metadata": {
                "reference_acquisition_timestamps_utc": [ref],
                "secondary_acquisition_timestamps_utc": [sec],
                "reference_point": {"x_projected_m": ref_x, "y_projected_m": 900},
                "orbit_metadata": {"reference_pass_direction": "ASCENDING",
                                   "secondary_pass_direction": "ASCENDING"}
            },
            "rasters": [{"file": filename, "product_role": "line_of_sight_displacement"}]
        }
    }
    result_path = root / f"pair{index}.json"
    result_path.write_text(json.dumps(result), encoding="utf-8")
    return {"result_json": str(result_path), "product_root": str(root)}


class Hyp3LosStackValidationTests(unittest.TestCase):
    def test_connected_common_reference_stack_is_context_only_for_10m_target(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            pairs = [
                make_pair(root, 1, "2020-01-01T00:00:00Z", "2020-01-13T00:00:00Z"),
                make_pair(root, 2, "2020-01-13T00:00:00Z", "2020-01-25T00:00:00Z"),
            ]
            result = module.validate({"pairs": pairs})
        self.assertEqual(result["status"], "eligible_for_context_time_series_only")
        self.assertEqual(result["pair_count"], 2)
        self.assertEqual(result["unique_acquisition_count"], 3)
        self.assertTrue(result["network_connected"])
        self.assertFalse(result["target_scale_observable"])
        self.assertFalse(result["time_series_inversion_performed"])

    def test_different_reference_points_reject_stack(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            pairs = [
                make_pair(root, 1, "2020-01-01T00:00:00Z", "2020-01-13T00:00:00Z"),
                make_pair(root, 2, "2020-01-13T00:00:00Z", "2020-01-25T00:00:00Z", ref_x=500010),
            ]
            result = module.validate({"pairs": pairs})
        self.assertEqual(result["status"], "not_eligible_for_time_series_inversion")
        self.assertEqual(result["rejected_pairs"][0]["reason"],
                         "pair_reference_points_differ_by_more_than_one_metre")

    def test_unwrapped_phase_cannot_be_substituted_for_los_displacement(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            first = make_pair(root, 1, "2020-01-01T00:00:00Z", "2020-01-13T00:00:00Z")
            data = json.loads(pathlib.Path(first["result_json"]).read_text())
            data["product_summary"]["rasters"][0]["product_role"] = "unwrapped_interferometric_phase"
            pathlib.Path(first["result_json"]).write_text(json.dumps(data))
            second = make_pair(root, 2, "2020-01-13T00:00:00Z", "2020-01-25T00:00:00Z")
            result = module.validate({"pairs": [first, second]})
        self.assertEqual(result["pair_count"], 1)
        self.assertEqual(result["rejected_pairs"][0]["reason"],
                         "exactly_one_los_displacement_raster_required")

    def test_native_grid_mismatch_is_rejected_without_resampling(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            first = make_pair(root, 1, "2020-01-01T00:00:00Z", "2020-01-13T00:00:00Z")
            second = make_pair(root, 2, "2020-01-13T00:00:00Z", "2020-01-25T00:00:00Z")
            raster = root / "pair2_los_disp.tif"
            with rasterio.open(raster, "w", driver="GTiff", height=3, width=3, count=1,
                               dtype="float32", crs="EPSG:32636",
                               transform=from_origin(500001, 1000, 40, 40)) as dst:
                dst.write(np.ones((3, 3), dtype=np.float32), 1)
            result = module.validate({"pairs": [first, second]})
        self.assertEqual(result["pair_count"], 1)
        self.assertEqual(result["rejected_pairs"][0]["reason"],
                         "native_raster_grid_mismatch_no_resampling_allowed")


if __name__ == "__main__":
    unittest.main()
