import importlib.util
import pathlib
import unittest

path = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "plan-hyp3-insar-jobs.py"
spec = importlib.util.spec_from_file_location("plan_hyp3_insar_jobs", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def pair(first="S1A_IW_SLC__1SDV_20250101T100000_20250101T100025_012345_012345_ABCD",
         second="S1A_IW_SLC__1SDV_20250113T100000_20250113T100025_012520_012678_BCDE"):
    return {
        "master_id": first,
        "slave_id": second,
        "master_datetime": "2025-01-01T10:00:00Z",
        "slave_datetime": "2025-01-13T10:00:00Z",
        "relative_orbit": 42,
        "orbit_state": "ascending",
        "polarizations": ["VH", "VV"]
    }


class Hyp3InSARPlannerTests(unittest.TestCase):
    def test_creates_dry_run_job_and_never_submits(self):
        result = module.plan({"pairs": [pair()]}, target_side_m=10)
        self.assertEqual(result["status"], "dry_run_plan_ready")
        self.assertEqual(result["selected_job_count"], 1)
        self.assertFalse(result["submission_performed"])
        self.assertFalse(result["authentication_performed"])
        self.assertEqual(result["credits_spent"], 0)
        self.assertEqual(result["jobs"][0]["job"]["job_type"], "INSAR_GAMMA")
        self.assertEqual(result["jobs"][0]["job"]["job_parameters"]["looks"], "10x2")
        self.assertTrue(result["jobs"][0]["job"]["job_parameters"]["include_displacement_maps"])

    def test_ten_metre_target_is_not_observable_in_hyp3_full_scene_insar(self):
        result = module.plan({"pairs": [pair()]}, target_side_m=10)
        self.assertEqual(result["target_observability"]["status"], "not_observable_at_target_scale")
        self.assertEqual(result["jobs"][0]["target_observability"], "not_observable_at_target_scale")
        self.assertEqual(result["target_observability"]["hyP3_full_scene_effective_resolution_m"], 80)

    def test_rejects_mismatched_product_polarization_code(self):
        other = "S1A_IW_SLC__1SSH_20250113T100000_20250113T100025_012520_012678_BCDE"
        result = module.plan({"pairs": [pair(second=other)]}, target_side_m=10)
        self.assertEqual(result["selected_job_count"], 0)
        self.assertEqual(result["rejected_pairs"][0]["reason"], "product_mode_or_polarization_code_mismatch")

    def test_rejects_reverse_time_order_and_missing_orbit(self):
        reverse = pair()
        reverse["master_datetime"], reverse["slave_datetime"] = reverse["slave_datetime"], reverse["master_datetime"]
        missing = pair()
        missing["relative_orbit"] = None
        result = module.plan({"pairs": [reverse, missing]})
        self.assertEqual(result["selected_job_count"], 0)
        self.assertEqual(result["rejected_count"], 2)

    def test_applies_job_limit_without_submitting(self):
        result = module.plan({"pairs": [pair(), pair(
            first="S1B_IW_SLC__1SDV_20250201T100000_20250201T100025_013000_013000_CDEF",
            second="S1B_IW_SLC__1SDV_20250213T100000_20250213T100025_013175_013175_DEFA"
        )]}, max_jobs=1)
        self.assertEqual(result["selected_job_count"], 1)
        self.assertEqual(result["rejected_pairs"][-1]["reason"], "max_jobs_limit")

    def test_rejects_nan_target_side(self):
        with self.assertRaises(ValueError):
            module.plan({"pairs": [pair()]}, target_side_m=float("nan"))


if __name__ == "__main__":
    unittest.main()
