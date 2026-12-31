import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "scripts" / "temporal-evidence-quality.py"
spec = importlib.util.spec_from_file_location("temporal_evidence_quality", PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def period(pid, optical_z=2.5, radar_z=-2.4, adequate=True):
    status = "adequate_for_within_target_summary" if adequate else "insufficient_spatial_sampling"
    return {
        "period_id": pid,
        "period": {"start": "2024-01-01", "end": "2024-03-31"},
        "optical": {
            "target_sampling_status": status,
            "target_vs_context": {k: {"robust_z": optical_z} for k in module.OPTICAL_KEYS},
        },
        "radar": {
            "target_sampling_status": status,
            "target_vs_context": {k: {"robust_z": radar_z} for k in module.RADAR_KEYS},
        },
    }


class TemporalEvidenceQualityTests(unittest.TestCase):
    def test_recurrent_same_direction_surface_contrast(self):
        result = module.assess({"period_results": [period(str(i)) for i in range(4)]})
        self.assertEqual(result["recurring_surface_contrasts_count"], 7)
        self.assertTrue(all(x["recurrent_surface_contrast"] for x in result["indicator_assessments"]))

    def test_opposing_signs_do_not_count_as_recurrence(self):
        values = [period("a", 2.5), period("b", -2.5), period("c", 2.5), period("d", -2.5)]
        result = module.assess({"period_results": values})
        self.assertFalse(result["indicator_assessments"][0]["recurrent_surface_contrast"])

    def test_insufficient_sampling_is_excluded(self):
        values = [period("a", adequate=False), period("b", adequate=False),
                  period("c", adequate=False), period("d", adequate=False)]
        result = module.assess({"period_results": values})
        self.assertEqual(result["indicator_assessments"][0]["valid_periods"], 0)
        self.assertIsNone(result["indicator_assessments"][0]["recurrent_surface_contrast"])
        self.assertEqual(result["indicator_assessments"][0]["assessment_status"], "not_observable")
        self.assertEqual(result["assessable_indicator_count"], 0)
        self.assertEqual(result["not_observable_indicator_count"], 7)

    def test_below_recurrence_sampling_minimum_is_not_observable(self):
        values = [period("a"), period("b"), period("c", adequate=False), period("d", adequate=False)]
        result = module.assess({"period_results": values})
        first = result["indicator_assessments"][0]
        self.assertEqual(first["valid_periods"], 2)
        self.assertEqual(first["assessment_status"], "not_observable")
        self.assertIsNone(first["recurrent_surface_contrast"])
        self.assertEqual(result["status"], "not_observable")

    def test_requires_minimum_period_count(self):
        with self.assertRaises(ValueError):
            module.assess({"period_results": [period("a"), period("b"), period("c")]})

    def test_nan_is_not_accepted(self):
        values = [period(str(i), float("nan")) for i in range(4)]
        result = module.assess({"period_results": values})
        self.assertEqual(result["indicator_assessments"][0]["valid_periods"], 0)

    def test_exclusions_retain_period_identity_and_reason(self):
        values = [
            period("jan-mar", adequate=False),
            period("apr-jun", optical_z=float("nan"), radar_z=-2.5),
            period("jul-sep", optical_z=2.5, radar_z=-2.5),
            period("oct-dec", optical_z=2.5, radar_z=-2.5),
        ]
        result = module.assess({"period_results": values})
        optical = result["indicator_assessments"][0]
        self.assertEqual(
            optical["excluded_periods"],
            [
                {"period_id": "jan-mar", "period": values[0]["period"], "reason": "insufficient_target_sampling"},
                {"period_id": "apr-jun", "period": values[1]["period"], "reason": "missing_or_undefined_robust_z"},
            ],
        )

    def test_recurrence_period_count_matches_supporting_direction(self):
        values = [period("a", 2.5), period("b", 2.5), period("c", 2.5), period("d", 0)]
        result = module.assess({"period_results": values})
        self.assertEqual(result["recurring_surface_contrasts"][0]["periods"], 3)

    def test_cli_output_is_parseable_json_with_trailing_newline(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input.json"
            output = Path(directory) / "output.json"
            source.write_text(json.dumps({"period_results": [period(str(i)) for i in range(4)]}), encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, str(PATH), "--input", str(source), "--output", str(output)],
                check=False, capture_output=True, text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            raw = output.read_text(encoding="utf-8")
            self.assertTrue(raw.endswith("\n"))
            parsed = json.loads(raw)
            self.assertEqual(parsed["period_count"], 4)

    def test_threshold_must_be_positive(self):
        with self.assertRaises(ValueError):
            module.assess({"period_results": [period(str(i)) for i in range(4)]}, threshold=0)


if __name__ == "__main__":
    unittest.main()
