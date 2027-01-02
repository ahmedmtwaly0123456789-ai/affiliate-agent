import importlib.util
from pathlib import Path
import unittest

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "validate-aoi-workflow-inputs.py"
SPEC = importlib.util.spec_from_file_location("validate_aoi_workflow_inputs", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
validate_aoi_inputs = MODULE.validate_aoi_inputs


class AoiWorkflowInputValidationTests(unittest.TestCase):
    def valid(self, **overrides):
        values = {
            "center_lat": "27.2", "center_lon": "31.1",
            "side_meters": "30", "buffer_meters": "100",
            "start_date": "2025-01-01", "end_date": "2025-12-31",
            "country_code": "eg",
        }
        values.update(overrides)
        return validate_aoi_inputs(**values)

    def test_valid_inputs_are_normalized(self):
        result = self.valid()
        self.assertEqual(result["country_code"], "EG")
        self.assertEqual(result["target_area_m2"], 900)
        self.assertEqual(result["validation"], "passed")

    def test_minimum_and_maximum_target_and_zero_buffer_are_valid(self):
        self.assertEqual(self.valid(side_meters="1", buffer_meters="0")["target_area_m2"], 1)
        self.assertEqual(self.valid(side_meters="30", buffer_meters="0")["target_area_m2"], 900)

    def test_rejects_out_of_range_coordinates(self):
        for key, value in (("center_lat", "90"), ("center_lon", "181")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.valid(**{key: value})

    def test_rejects_non_finite_and_malformed_numbers(self):
        for value in ("NaN", "Infinity", "", "1;print(1)"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.valid(center_lat=value)

    def test_rejects_invalid_target_and_buffer(self):
        for key, value in (("side_meters", "0"), ("side_meters", "30.01"),
                           ("buffer_meters", "-1"), ("buffer_meters", "1000.1")):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.valid(**{key: value})

    def test_rejects_bad_dates_and_reversed_window(self):
        for overrides in ({"start_date": "2025-02-30"},
                          {"start_date": "2026-01-01", "end_date": "2025-12-31"},
                          {"start_date": "2025-1-1"}):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                self.valid(**overrides)

    def test_rejects_invalid_country_code(self):
        for value in ("EGY", "1G", "E;", ""):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.valid(country_code=value)

    def test_rejects_buffered_bbox_crossing_longitude_boundary(self):
        with self.assertRaises(ValueError):
            self.valid(center_lon="179.999", buffer_meters="1000")

    def test_rejects_injection_like_input(self):
        with self.assertRaises(ValueError):
            self.valid(center_lat='0"; echo compromised; #')


if __name__ == "__main__":
    unittest.main()
