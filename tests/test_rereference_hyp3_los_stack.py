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
    "rereference_hyp3_los_stack", ROOT / "scripts" / "rereference-hyp3-los-stack.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def make_pair(root, index, ref, sec, coherence=0.8, origin_x=500000):
    los_name = f"pair{index}_los_disp.tif"
    coh_name = f"pair{index}_corr.tif"
    for name, values in (
        (los_name, np.array([[2.0 + index, 5.0], [6.0, 7.0]], dtype=np.float32)),
        (coh_name, np.full((2, 2), coherence, dtype=np.float32))
    ):
        with rasterio.open(root / name, "w", driver="GTiff", height=2, width=2, count=1,
                           dtype="float32", crs="EPSG:32636",
                           transform=from_origin(origin_x, 1000, 40, 40), nodata=-9999) as dst:
            dst.write(values, 1)
    result = {
        "method_version": "hyp3-insar-results-v1", "status": "downloaded_and_summarized",
        "job_id": f"job-{index}", "download_performed": True,
        "product_summary": {
            "effective_resolution_m": 40, "target_side_m": 10,
            "pair_metadata": {
                "reference_acquisition_timestamps_utc": [ref],
                "secondary_acquisition_timestamps_utc": [sec],
                "orbit_metadata": {"reference_pass_direction": "ASCENDING",
                                   "secondary_pass_direction": "ASCENDING"}
            },
            "rasters": [
                {"file": los_name, "product_role": "line_of_sight_displacement"},
                {"file": coh_name, "product_role": "normalized_coherence"}
            ]
        }
    }
    result_path = root / f"pair{index}.json"
    result_path.write_text(json.dumps(result), encoding="utf-8")
    return {"result_json": str(result_path), "product_root": str(root)}


class CommonReferenceTests(unittest.TestCase):
    def setUp(self):
        self.reference = {
            "longitude_wgs84": 33.0002, "latitude_wgs84": 0.009,
            "status": "independently_verified_stable",
            "evidence_reference": "survey-or-reference-study-001",
            "verification_method": "independent long-term stable-area assessment"
        }

    def test_references_each_pair_to_same_point_and_writes_relative_los_rasters(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            pairs = [
                make_pair(root, 1, "2020-01-01T00:00:00Z", "2020-01-13T00:00:00Z"),
                make_pair(root, 2, "2020-01-13T00:00:00Z", "2020-01-25T00:00:00Z")
            ]
            report = module.apply_common_reference(
                {"stable_reference_point": self.reference, "pairs": pairs}, root / "out"
            )
            self.assertEqual(report["status"], "common_reference_applied")
            self.assertEqual(report["pair_count"], 2)
            for pair in report["pairs"]:
                with rasterio.open(pair["output_raster"]) as ds:
                    values = ds.read(1)
                    self.assertAlmostEqual(float(values[0, 0]), 0.0)
                    self.assertEqual(ds.tags()["method_version"], "hyp3-los-common-reference-v1")
        self.assertTrue(any("not absolute ground motion" in item.lower() for item in report["scientific_guardrails"]))

    def test_rejects_low_coherence_at_common_reference(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            pairs = [
                make_pair(root, 1, "2020-01-01T00:00:00Z", "2020-01-13T00:00:00Z", coherence=0.05),
                make_pair(root, 2, "2020-01-13T00:00:00Z", "2020-01-25T00:00:00Z")
            ]
            report = module.apply_common_reference(
                {"stable_reference_point": self.reference, "pairs": pairs}, root / "out"
            )
        self.assertEqual(report["status"], "partial_or_failed_common_reference")
        self.assertIn("coherence_below", report["rejected_pairs"][0]["reason"])

    def test_requires_operator_attestation_and_evidence_reference(self):
        with self.assertRaisesRegex(ValueError, "independently verified stable"):
            module.validate_reference({"longitude_wgs84": 33.0, "latitude_wgs84": 0.009})
        invalid = dict(self.reference)
        invalid["evidence_reference"] = ""
        with self.assertRaisesRegex(ValueError, "evidence_reference"):
            module.validate_reference(invalid)

    def test_rejects_native_grid_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            pairs = [
                make_pair(root, 1, "2020-01-01T00:00:00Z", "2020-01-13T00:00:00Z"),
                make_pair(root, 2, "2020-01-13T00:00:00Z", "2020-01-25T00:00:00Z", origin_x=500001)
            ]
            report = module.apply_common_reference(
                {"stable_reference_point": self.reference, "pairs": pairs}, root / "out"
            )
        self.assertEqual(report["pair_count"], 1)
        self.assertIn("native_grid_mismatch", report["rejected_pairs"][0]["reason"])


if __name__ == "__main__":
    unittest.main()
