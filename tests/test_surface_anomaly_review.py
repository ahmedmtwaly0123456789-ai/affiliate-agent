import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "surface_anomaly_review", ROOT / "scripts" / "surface-anomaly-review.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def fixture(status="ruled_out_with_evidence", observable="geometric_support_only_not_detection"):
    factors = {
        name: {
            "status": status, "evidence_ids": ["primary"],
            "validation_evidence_ids": ["validation"],
            "independent_validation": "Separate date-matched reference and documented comparison."
        }
        for name in (
            "building_geometry", "layover", "radar_shadow", "double_bounce",
            "vegetation_or_phenology", "surface_moisture_or_water",
            "construction_or_demolition", "road_or_traffic_activity",
            "atmospheric_or_radiometric_effect", "co_registration_error",
            "illumination_or_view_geometry", "topographic_effect"
        )
    }
    evidence = [
        {"evidence_id": "primary", "sensor_family": "sentinel-2",
         "dependency_group": "sentinel2:2026-06-01",
         "target_observability_screen": observable,
         "surface_confounders": {"assessment_id": "audit-1", "factors": factors}},
        {"evidence_id": "validation", "sensor_family": "sentinel-2",
         "dependency_group": "reference:2026-06-01",
         "target_observability_screen": "geometric_support_only_not_detection"},
    ]
    temporal = {"status": "descriptive_multi_temporal_surface_screen",
                "indicator_assessments": [{
                    "sensor_family": "optical", "indicator": "NDVI",
                    "assessment_status": "assessable", "recurrent_surface_contrast": True
                }]}
    candidates = [{"candidate_id": "candidate-1", "sensor_family": "optical",
                   "indicator": "NDVI", "evidence_ids": ["primary"]}]
    return {"status": "multisensor_metadata_alignment_only", "evidence": evidence}, temporal, candidates


class SurfaceAnomalyReviewTests(unittest.TestCase):
    def test_reviewable_is_surface_only_and_never_a_detection(self):
        evidence, temporal, candidates = fixture()
        result = MODULE.review_candidates(evidence, temporal, candidates)
        self.assertEqual(result["results"][0]["status"], MODULE.REVIEWABLE)
        self.assertIn("not evidence of a cavity", result["results"][0]["interpretation"])
        self.assertNotIn("probability", result["results"][0])

    def test_unassessed_confounder_blocks_candidate(self):
        evidence, temporal, candidates = fixture(status="not_assessed")
        result = MODULE.review_candidates(evidence, temporal, candidates)
        self.assertEqual(result["results"][0]["status"], MODULE.BLOCKED)
        self.assertTrue(any("unresolved_surface_confounder" in x for x in result["results"][0]["blocking_reasons"]))

    def test_inadequate_effective_resolution_blocks_candidate(self):
        evidence, temporal, candidates = fixture(observable="below_effective_resolution")
        result = MODULE.review_candidates(evidence, temporal, candidates)
        self.assertEqual(result["results"][0]["status"], MODULE.BLOCKED)

    def test_nonrecurring_indicator_blocks_candidate(self):
        evidence, temporal, candidates = fixture()
        temporal["indicator_assessments"][0]["recurrent_surface_contrast"] = False
        result = MODULE.review_candidates(evidence, temporal, candidates)
        self.assertEqual(result["results"][0]["status"], MODULE.BLOCKED)

    def test_unknown_evidence_reference_blocks_candidate(self):
        evidence, temporal, candidates = fixture()
        candidates[0]["evidence_ids"] = ["missing"]
        result = MODULE.review_candidates(evidence, temporal, candidates)
        self.assertEqual(result["results"][0]["status"], MODULE.BLOCKED)
        self.assertIn("unknown_evidence_id:missing", result["results"][0]["blocking_reasons"])

    def test_incomplete_confounder_factor_set_blocks_candidate(self):
        evidence, temporal, candidates = fixture()
        del evidence["evidence"][0]["surface_confounders"]["factors"]["layover"]
        result = MODULE.review_candidates(evidence, temporal, candidates)
        self.assertEqual(result["results"][0]["status"], MODULE.BLOCKED)
        self.assertIn("surface_confounder_factor_set_incomplete_or_invalid:primary", result["results"][0]["blocking_reasons"])

    def test_candidate_sensor_family_must_match_linked_ledger_evidence(self):
        evidence, temporal, candidates = fixture()
        evidence["evidence"][0]["sensor_family"] = "sentinel-1"
        result = MODULE.review_candidates(evidence, temporal, candidates)
        self.assertEqual(result["results"][0]["status"], MODULE.BLOCKED)
        self.assertIn("candidate_sensor_family_mismatch:primary",
                      result["results"][0]["blocking_reasons"])

    def test_duplicate_candidate_ids_rejected(self):
        evidence, temporal, candidates = fixture()
        candidates.append(dict(candidates[0]))
        with self.assertRaisesRegex(ValueError, "unique"):
            MODULE.review_candidates(evidence, temporal, candidates)


if __name__ == "__main__":
    unittest.main()
