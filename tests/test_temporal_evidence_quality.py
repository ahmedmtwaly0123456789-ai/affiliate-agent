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
    status = "adequate_for_internal_summary_only" if adequate else "sparse_native_sampling_context_only"
    labels = {"jan-mar": 0, "apr-jun": 1, "jul-sep": 2, "oct-dec": 3}
    try:
        index = int(pid)
    except (TypeError, ValueError):
        index = labels.get(pid, ord(str(pid)[0].lower()) - ord("a"))
    start_month = (index % 4) * 3 + 1
    year = 2024 + index // 4
    start = f"{year}-{start_month:02d}-01"
    end_month = start_month + 2
    end_day = 31 if end_month in (3, 12) else 30
    return {
        "period_id": pid,
        "period": {"start": start, "end": f"{year}-{end_month:02d}-{end_day:02d}"},
        "optical": {
            "target_sampling_status": status,
            "valid_target_pixels": 9 if adequate else 8,
            "target_vs_context": {k: {"robust_z": optical_z} for k in module.OPTICAL_KEYS},
        },
        "radar": {
            "target_sampling_status": status,
            "valid_target_pixels": 9 if adequate else 8,
            "target_vs_context": {k: {"robust_z": radar_z} for k in module.RADAR_KEYS},
        },
    }


class TemporalEvidenceQualityTests(unittest.TestCase):

    def test_accepts_exact_upstream_analyzer_status_with_nine_valid_pixels(self):
        values = [period(str(i)) for i in range(4)]
        result = module.assess({"period_results": values})
        self.assertEqual(result["assessable_indicator_count"], 7)
        self.assertEqual(result["indicator_assessments"][0]["valid_periods"], 4)

    def test_status_without_nine_valid_pixels_is_rejected(self):
        values = [period(str(i)) for i in range(4)]
        for item in values:
            item["optical"]["valid_target_pixels"] = 8
            item["radar"]["valid_target_pixels"] = 8
        result = module.assess({"period_results": values})
        self.assertEqual(result["assessable_indicator_count"], 0)
        self.assertEqual(result["indicator_assessments"][0]["excluded_period_reasons"],
                         {"insufficient_target_sampling": 4})

    def test_legacy_non_upstream_status_is_not_treated_as_adequate(self):
        values = [period(str(i)) for i in range(4)]
        for item in values:
            item["optical"]["target_sampling_status"] = "adequate_for_within_target_summary"
            item["radar"]["target_sampling_status"] = "adequate_for_within_target_summary"
        result = module.assess({"period_results": values})
        self.assertEqual(result["assessable_indicator_count"], 0)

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

    def test_duplicate_period_ids_are_rejected(self):
        values = [period("same"), period("same"), period("c"), period("d")]
        with self.assertRaisesRegex(ValueError, "Duplicate period_id"):
            module.assess({"period_results": values})

    def test_duplicate_date_ranges_are_rejected(self):
        values = [period("a"), period("b"), period("c"), period("d")]
        values[1]["period"] = dict(values[0]["period"])
        with self.assertRaisesRegex(ValueError, "Duplicate date ranges"):
            module.assess({"period_results": values})

    def test_overlapping_periods_are_rejected(self):
        values = [period("a"), period("b"), period("c"), period("d")]
        values[1]["period"]["start"] = "2024-03-15"
        with self.assertRaisesRegex(ValueError, "must not overlap"):
            module.assess({"period_results": values})

    def test_non_chronological_periods_are_rejected(self):
        values = [period("b"), period("a"), period("c"), period("d")]
        with self.assertRaisesRegex(ValueError, "chronological order"):
            module.assess({"period_results": values})

    def test_invalid_period_dates_are_rejected(self):
        values = [period(str(i)) for i in range(4)]
        values[0]["period"]["start"] = "not-a-date"
        with self.assertRaisesRegex(ValueError, "ISO-8601"):
            module.assess({"period_results": values})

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
