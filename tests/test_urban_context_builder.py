import importlib.util
import unittest
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("urban_context_builder", ROOT / "scripts/urban_context_builder.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def calibration():
    return {
        "source_product": "Sentinel-2 L2A test product",
        "processing_baseline": "04.00",
        "quantification_value": 10000,
        "bands": {
            band: {"scale": 0.0001, "offset": -0.1,
                   "scale_source": "STAC raster:bands scale",
                   "offset_source": "BOA_ADD_OFFSET / QUANTIFICATION_VALUE"}
            for band in MODULE.REQUIRED_BANDS
        },
    }


class UrbanContextReflectanceCalibrationTests(unittest.TestCase):
    def test_dn_values_use_per_band_scale_and_offset(self):
        arrays = {band: np.array([[1000, 2000], [0, 5000]], dtype=np.float32)
                  for band in MODULE.REQUIRED_BANDS}
        output, report = MODULE.prepare_surface_reflectance(arrays, "dn", calibration())
        np.testing.assert_allclose(output["B02"][0, :], [0.0, 0.1], atol=1e-7)
        self.assertTrue(np.isnan(output["B02"][1, 0]))
        self.assertAlmostEqual(float(output["B02"][1, 1]), 0.4)
        self.assertTrue(report["calibration_applied"])
        self.assertEqual(report["processing_baseline"], "04.00")

    def test_dn_requires_complete_calibration_manifest(self):
        with self.assertRaisesRegex(ValueError, "calibration_manifest_must_be_object"):
            MODULE.prepare_surface_reflectance(
                {band: np.ones((1, 1)) for band in MODULE.REQUIRED_BANDS}, "dn", None)

    def test_each_band_requires_coefficient_provenance(self):
        manifest = calibration()
        del manifest["bands"]["B11"]["offset_source"]
        with self.assertRaisesRegex(ValueError, "calibration_B11_missing_offset_source"):
            MODULE.validate_calibration(manifest)

    def test_nonfinite_coefficients_are_rejected(self):
        manifest = calibration()
        manifest["bands"]["B08"]["scale"] = float("nan")
        with self.assertRaisesRegex(ValueError, "calibration_B08_scale_invalid"):
            MODULE.validate_calibration(manifest)

    def test_already_calibrated_reflectance_is_not_scaled_twice(self):
        arrays = {band: np.array([[0.25]], dtype=np.float32) for band in MODULE.REQUIRED_BANDS}
        output, report = MODULE.prepare_surface_reflectance(
            arrays, "reflectance", reflectance_provenance="Verified STAC COG surface reflectance")
        self.assertEqual(float(output["B02"][0, 0]), 0.25)
        self.assertFalse(report["calibration_applied"])

    def test_reflectance_requires_provenance(self):
        arrays = {band: np.ones((1, 1), dtype=np.float32) for band in MODULE.REQUIRED_BANDS}
        with self.assertRaisesRegex(ValueError, "reflectance_provenance_required"):
            MODULE.prepare_surface_reflectance(arrays, "reflectance")

    def test_invalid_units_are_rejected(self):
        arrays = {band: np.ones((1, 1), dtype=np.float32) for band in MODULE.REQUIRED_BANDS}
        with self.assertRaisesRegex(ValueError, "input_units_must_be_dn_or_reflectance"):
            MODULE.prepare_surface_reflectance(arrays, "unknown")


if __name__ == "__main__":
    unittest.main()
