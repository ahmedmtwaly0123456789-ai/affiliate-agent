import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "multisensor_evidence_ledger", ROOT / "scripts" / "multisensor-evidence-ledger.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def record(evidence_id, sensor, evidence_type, footprint=None, **extra):
    base = {
        "evidence_id": evidence_id,
        "sensor": sensor,
        "evidence_type": evidence_type,
        "source_uri": "https://example.org/source",
        "acquisition_time": "2026-06-01T10:00:00Z",
        "crs": "EPSG:32636",
        "processing_level": "L2",
        "footprint_bbox_wgs84": footprint or [31.0, 27.0, 31.1, 27.1],
        "native_resolution_m": {"x": 10, "y": 10},
        "effective_resolution_m": {"x": 20, "y": 20},
        "pixel_spacing_m": {"x": 10, "y": 10},
        "resampling_history": [],
        "quality_flags": ["cloud_mask_applied"],
    }
    base.update(extra)
    return base


def surface_confounder_assessment(evidence_id="opt-1", validation_evidence_id="validation-1"):
    factors = {
        name: {"status": "not_assessed", "evidence_ids": []}
        for name in MODULE.SURFACE_CONFOUNDER_FACTORS
    }
    factors["building_geometry"] = {
        "status": "possible", "evidence_ids": [evidence_id],
        "assessment_method": "Reviewed building footprint overlay",
    }
    factors["surface_moisture_or_water"] = {
        "status": "ruled_out_with_evidence", "evidence_ids": [evidence_id],
        "validation_evidence_ids": [validation_evidence_id],
        "independent_validation": "Independent date-matched water/moisture reference reviewed",
    }
    return {"assessment_id": "confounder-audit-001", "factors": factors}


class MultisensorEvidenceLedgerTests(unittest.TestCase):
    def test_roles_remain_distinct_and_no_detection_score_is_created(self):
        records = [
            record("opt-1", "sentinel2_optical", "optical_surface_reflectance"),
            record("sar-1", "sentinel1_sar_backscatter", "sar_backscatter"),
            record("insar-1", "sentinel1_insar", "insar_surface_displacement_or_coherence"),
        ]
        report = MODULE.build_report([31.0000, 27.0000, 31.0001, 27.0001], records)
        self.assertEqual(report["fusion_status"], "not_performed")
        self.assertIsNone(report["detection_probability"])
        self.assertEqual(len(report["evidence_roles_present"]), 3)
        self.assertTrue(all(x["target_observability_screen"] == "below_effective_resolution"
                            for x in report["evidence"]))

    def test_missing_effective_resolution_is_not_replaced_by_native_or_spacing(self):
        item = record("sar-2", "sentinel1_sar_backscatter", "sar_backscatter",
                      effective_resolution_m=None)
        result = MODULE.validate_record(item, [31.0, 27.0, 31.0001, 27.0001])
        self.assertEqual(result["target_observability_screen"], "unknown_effective_resolution")
        self.assertTrue(any("not substituted" in warning for warning in result["warnings"]))

    def test_footprint_outside_target_is_flagged(self):
        item = record("opt-2", "sentinel2_optical", "optical_surface_reflectance",
                      footprint=[32.0, 27.0, 32.1, 27.1])
        result = MODULE.validate_record(item, [31.0, 27.0, 31.0001, 27.0001])
        self.assertFalse(result["footprint_intersects_target"])
        self.assertEqual(result["target_observability_screen"], "outside_target_footprint")

    def test_dem_can_be_static_reference_without_fabricated_date(self):
        item = record("dem-1", "dem", "surface_elevation",
                      temporal_role="static_reference", acquisition_time=None,
                      effective_resolution_m={"x": 90, "y": 90})
        result = MODULE.validate_record(item, [31.0, 27.0, 31.0001, 27.0001])
        self.assertIsNone(result["acquisition_time"])
        self.assertEqual(result["temporal_role"], "static_reference")

    def test_resampling_does_not_improve_effective_resolution(self):
        item = record("opt-3", "sentinel2_optical", "optical_surface_reflectance",
                      resampling_history=["bilinear to 1 m grid"])
        result = MODULE.validate_record(item, [31.0, 27.0, 31.0001, 27.0001])
        self.assertEqual(result["effective_resolution_m"], {"x": 20, "y": 20})
        self.assertTrue(result["warnings"])

    def test_prithvi_embedding_preserves_multiple_acquisition_dates(self):
        item = record(
            "prithvi-1", "prithvi_embedding", "pretrained_contextual_embedding",
            temporal_role="multi_temporal_embedding",
            acquisition_time=None,
            acquisition_times=["2025-01-01T00:00:00Z", "2025-04-01T00:00:00Z",
                               "2025-07-01T00:00:00Z", "2025-10-01T00:00:00Z"]
        )
        result = MODULE.validate_record(item, [31.0, 27.0, 31.0001, 27.0001])
        self.assertEqual(len(result["acquisition_times"]), 4)
        self.assertEqual(result["temporal_role"], "multi_temporal_embedding")

    def test_same_acquisition_indicators_share_dependency_group(self):
        records = [
            record("ndvi", "sentinel2_optical", "optical_surface_reflectance"),
            record("ndwi", "sentinel2_optical", "optical_surface_reflectance"),
        ]
        report = MODULE.build_report([31.0, 27.0, 31.0001, 27.0001], records)
        self.assertEqual(report["evidence"][0]["dependency_group"], report["evidence"][1]["dependency_group"])
        self.assertEqual(len(report["dependency_groups"]), 1)
        self.assertEqual(report["independence_policy"]["within_dependency_group"].split(";")[0], "dependent")

    def test_sentinel1_grd_and_insar_share_sensor_family(self):
        records = [
            record("grd", "sentinel1_sar_backscatter", "sar_backscatter"),
            record("insar", "sentinel1_insar", "insar_surface_displacement_or_coherence"),
        ]
        report = MODULE.build_report([31.0, 27.0, 31.0001, 27.0001], records)
        self.assertEqual(report["evidence"][0]["sensor_family"], "sentinel-1")
        self.assertEqual(report["evidence"][1]["sensor_family"], "sentinel-1")
        self.assertEqual(report["sensor_family_membership"]["sentinel-1"], ["grd", "insar"])

    def test_prithvi_rejects_duplicate_acquisition_times(self):
        item = record(
            "prithvi-duplicate", "prithvi_embedding", "pretrained_contextual_embedding",
            temporal_role="multi_temporal_embedding", acquisition_time=None,
            acquisition_times=["2025-01-01T00:00:00Z", "2025-01-01T00:00:00Z"]
        )
        with self.assertRaisesRegex(ValueError, "must be unique"):
            MODULE.validate_record(item, [31.0, 27.0, 31.0001, 27.0001])

    def test_dynamic_acquisition_time_requires_timezone(self):
        item = record("opt-time", "sentinel2_optical", "optical_surface_reflectance",
                      acquisition_time="2026-06-01T10:00:00")
        with self.assertRaisesRegex(ValueError, "explicit timezone"):
            MODULE.validate_record(item, [31.0, 27.0, 31.0001, 27.0001])

    def test_rejects_duplicate_evidence_ids(self):
        item = record("same", "sentinel2_optical", "optical_surface_reflectance")
        with self.assertRaisesRegex(ValueError, "unique"):
            MODULE.build_report([31.0, 27.0, 31.0001, 27.0001], [item, item])


    def test_urban_context_metadata_is_preserved_without_detection_score(self):
        item = record("urban-1", "sentinel2_optical", "optical_surface_reflectance",
            urban_context={
                "source_id": "urban-mask-set-2026-01",
                "classification_status": "screening_only",
                "native_resolution_m": {"x": 10, "y": 10},
                "layers": {
                    "building": {"target_fraction": 0.4, "context_fraction": 0.2,
                                 "target_valid_coverage": 1.0, "context_valid_coverage": 0.9}
                },
                "confounder_flags": ["building_scattering", "construction_change"]
            })
        report = MODULE.build_report([31.0, 27.0, 31.0001, 27.0001], [item])
        context = report["evidence"][0]["urban_context"]
        self.assertEqual(report["urban_context_evidence_count"], 1)
        self.assertEqual(context["layers"]["building"]["target_fraction"], 0.4)
        self.assertIn("building_scattering", context["confounder_flags"])
        self.assertIsNone(report["detection_probability"])
        self.assertEqual(report["fusion_status"], "not_performed")

    def test_urban_context_rejects_fraction_outside_unit_interval(self):
        item = record("urban-bad", "sentinel2_optical", "optical_surface_reflectance",
            urban_context={"source_id": "mask", "classification_status": "screening_only",
                "native_resolution_m": {"x": 10, "y": 10},
                "layers": {"building": {"target_fraction": 1.2}}})
        with self.assertRaisesRegex(ValueError, "between 0 and 1"):
            MODULE.validate_record(item, [31.0, 27.0, 31.0001, 27.0001])


    def test_validation_claim_requires_reference(self):
        item = record("urban-validation", "sentinel2_optical", "optical_surface_reflectance",
            urban_context={"source_id": "mask", "classification_status": "validation_documented",
                "native_resolution_m": {"x": 10, "y": 10}, "layers": {}})
        with self.assertRaisesRegex(ValueError, "validation_reference"):
            MODULE.validate_record(item, [31.0, 27.0, 31.0001, 27.0001])

    def test_urban_context_requires_source_provenance(self):
        item = record("urban-no-source", "sentinel2_optical", "optical_surface_reflectance",
            urban_context={"classification_status": "screening_only",
                "native_resolution_m": {"x": 10, "y": 10}, "layers": {}})
        with self.assertRaisesRegex(ValueError, "source_id"):
            MODULE.validate_record(item, [31.0, 27.0, 31.0001, 27.0001])

    def test_surface_confounder_audit_requires_explicit_status_for_each_factor(self):
        item = record("opt-1", "sentinel2_optical", "optical_surface_reflectance",
                      surface_confounders=surface_confounder_assessment())
        validation = record("validation-1", "dem", "surface_elevation",
                            temporal_role="static_reference", acquisition_time=None,
                            source_uri="https://example.org/independent-water-reference")
        report = MODULE.build_report([31.0, 27.0, 31.0001, 27.0001], [item, validation])
        audit = report["evidence"][0]["surface_confounders"]
        self.assertEqual(report["surface_confounder_assessment_count"], 1)
        self.assertEqual(report["surface_confounder_status_counts"]["possible"], 1)
        self.assertEqual(report["surface_confounder_status_counts"]["ruled_out_with_evidence"], 1)
        self.assertEqual(report["surface_confounder_status_counts"]["not_assessed"], len(MODULE.SURFACE_CONFOUNDER_FACTORS)-2)
        self.assertIn("not a buried-target score", audit["interpretation"])
        self.assertEqual(report["fusion_status"], "not_performed")
        self.assertIsNone(report["detection_probability"])

    def test_surface_confounder_cannot_be_ruled_out_without_independent_validation(self):
        assessment = surface_confounder_assessment()
        assessment["factors"]["surface_moisture_or_water"]["independent_validation"] = ""
        with self.assertRaisesRegex(ValueError, "requires independent_validation"):
            MODULE.validate_surface_confounders(assessment)

    def test_surface_confounder_cannot_be_ruled_out_without_validation_evidence_ids(self):
        assessment = surface_confounder_assessment()
        assessment["factors"]["surface_moisture_or_water"]["validation_evidence_ids"] = []
        with self.assertRaisesRegex(ValueError, "requires validation_evidence_ids"):
            MODULE.validate_surface_confounders(assessment)

    def test_surface_confounder_validation_evidence_must_not_overlap_primary_evidence(self):
        assessment = surface_confounder_assessment()
        assessment["factors"]["surface_moisture_or_water"]["validation_evidence_ids"] = ["opt-1"]
        with self.assertRaisesRegex(ValueError, "must be distinct"):
            MODULE.validate_surface_confounders(assessment)

    def test_surface_confounder_validation_evidence_must_resolve_in_ledger(self):
        item = record("opt-1", "sentinel2_optical", "optical_surface_reflectance",
                      surface_confounders=surface_confounder_assessment(
                          validation_evidence_id="missing-validation"))
        with self.assertRaisesRegex(ValueError, "Unknown validation evidence IDs"):
            MODULE.build_report([31.0, 27.0, 31.0001, 27.0001], [item])

    def test_surface_confounder_possible_requires_linked_evidence_and_method(self):
        assessment = surface_confounder_assessment()
        assessment["factors"]["building_geometry"]["evidence_ids"] = []
        with self.assertRaisesRegex(ValueError, "requires evidence_ids"):
            MODULE.validate_surface_confounders(assessment)

    def test_surface_confounder_audit_rejects_missing_factor_status(self):
        assessment = surface_confounder_assessment()
        del assessment["factors"]["radar_shadow"]
        with self.assertRaisesRegex(ValueError, "missing explicit factor statuses"):
            MODULE.validate_surface_confounders(assessment)

    def test_surface_confounder_audit_rejects_unlinked_evidence_id(self):
        item = record("opt-1", "sentinel2_optical", "optical_surface_reflectance",
                      surface_confounders=surface_confounder_assessment("missing-source"))
        with self.assertRaisesRegex(ValueError, "Unknown evidence IDs"):
            MODULE.build_report([31.0, 27.0, 31.0001, 27.0001], [item])

    def test_rejects_wrong_sensor_evidence_type(self):
        item = record("bad", "sentinel1_insar", "sar_backscatter")
        with self.assertRaisesRegex(ValueError, "evidence_type"):
            MODULE.validate_record(item, [31.0, 27.0, 31.0001, 27.0001])


if __name__ == "__main__":
    unittest.main()
