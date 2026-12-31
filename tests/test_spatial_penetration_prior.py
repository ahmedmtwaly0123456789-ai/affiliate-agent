import importlib.util
import math
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "spatial_penetration_prior", ROOT / "scripts" / "spatial-penetration-prior.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

class SpatialPenetrationPriorTests(unittest.TestCase):
    def base_row(self):
        return {
            "cell_id": "cell-001",
            "frequency_hz": "1257500000",
            "path_depth_m": "25",
            "epsilon_real_min": "2.0",
            "epsilon_real_max": "2.2",
            "loss_tangent_min": "0.003",
            "loss_tangent_max": "0.006",
            "conductivity_s_m_min": "0",
            "conductivity_s_m_max": "0.00001",
            "property_status": "literature_analogue",
            "property_source": "published dry-sand analogue",
            "backscatter_db": "-15.2",
            "ndvi": "0.04",
            "hematite_proxy": "0.3",
        }

    def test_emits_material_envelope_but_not_detection_claim(self):
        result = MODULE.evaluate_cell(self.base_row())
        self.assertEqual(result["status"], "provisional_material_screen_only")
        self.assertIsNotNone(result["material_path_loss"])
        self.assertIn("round_trip_material_loss_db_range", result["material_path_loss"])
        self.assertNotIn("detection_probability", result)

    def test_missing_dielectric_values_never_invents_penetration(self):
        row = {"cell_id": "cell-002", "backscatter_db": "-12", "ndvi": "0.1"}
        result = MODULE.evaluate_cell(row)
        self.assertEqual(result["status"], "insufficient_dielectric_evidence")
        self.assertIsNone(result["material_path_loss"])

    def test_partial_dielectric_bounds_rejected(self):
        row = self.base_row()
        row["conductivity_s_m_max"] = ""
        with self.assertRaises(ValueError):
            MODULE.evaluate_cell(row)

    def test_invalid_interval_rejected(self):
        row = self.base_row()
        row["epsilon_real_max"] = "1.0"
        with self.assertRaises(ValueError):
            MODULE.evaluate_cell(row)

    def test_remote_sensing_covariates_are_not_used_as_dielectric_substitutes(self):
        row = {"cell_id": "cell-003", "backscatter_db": "-20", "hematite_proxy": "0.9"}
        result = MODULE.evaluate_cell(row)
        self.assertIsNone(result["material_path_loss"])

    def test_local_calibration_status_is_still_not_detection(self):
        row = self.base_row()
        row["property_status"] = "measured_local"
        result = MODULE.evaluate_cell(row)
        self.assertEqual(result["status"], "locally_parameterized_material_screen_only")
        self.assertIn("not a satellite echo", result["interpretation"])

    def test_interior_permittivity_minimum_is_included_in_loss_envelope(self):
        row = self.base_row()
        row.update({
            "epsilon_real_min": "2",
            "epsilon_real_max": "6",
            "loss_tangent_min": "0.004",
            "loss_tangent_max": "0.008",
            "conductivity_s_m_min": "0.001",
            "conductivity_s_m_max": "0.002",
            "frequency_hz": "1257500000",
            "path_depth_m": "25",
        })
        result = MODULE.evaluate_cell(row)
        reported_min = result["material_path_loss"]["one_way_attenuation_db_m_range"][0]
        interior = MODULE.attenuation_db_m(1257500000, 3.57, 0.004, 0.001)
        self.assertLessEqual(reported_min, interior + 1e-9)

    def test_numeric_envelope_requires_nonblank_provenance(self):
        row = self.base_row()
        row["property_source"] = ""
        with self.assertRaises(ValueError):
            MODULE.evaluate_cell(row)

    def test_non_finite_context_rejected(self):
        row = self.base_row()
        row["ndvi"] = str(math.inf)
        with self.assertRaises(ValueError):
            MODULE.evaluate_cell(row)

if __name__ == "__main__":
    unittest.main()
