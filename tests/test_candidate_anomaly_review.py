import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "candidate_anomaly_review", ROOT / "scripts" / "candidate-anomaly-review.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def evidence(evidence_id, date):
    factors = {}
    names = {
        "building_geometry", "layover", "radar_shadow", "double_bounce",
        "vegetation_or_phenology", "surface_moisture_or_water",
        "construction_or_demolition", "road_or_traffic_activity",
        "atmospheric_or_radiometric_effect", "co_registration_error",
        "illumination_or_view_geometry", "topographic_effect",
    }
    for factor in names:
        factors[factor] = {
            "status": "ruled_out_with_evidence",
            "evidence_ids": ["primary-validation-" + evidence_id],
            "validation_evidence_ids": ["validation-" + evidence_id],
        }
    return {
        "evidence_id": evidence_id,
        "acquisition_time": date,
        "target_observability_screen": "geometric_support_only_not_detection",
        "surface_confounders": {"assessment_id": "audit-" + evidence_id, "factors": factors},
    }


def candidate():
    return {
        "candidate_id": "candidate-001",
        "evidence_ids": ["opt-1", "opt-2"],
        "supporting_evidence_ids": ["opt-1"],
        "contradicting_evidence_ids": ["opt-2"],
        "sampling_assessment": {
            "evidence_ids": ["opt-1"], "valid_target_pixel_count": 9,
            "method": "Documented native-grid valid-pixel count",
        },
        "temporal_assessment": {
            "evidence_ids": ["opt-1", "opt-2"],
            "method": "Chronological multi-date comparison",
        },
    }


class CandidateAnomalyReviewTests(unittest.TestCase):
    def ledger(self):
        return {"evidence": [evidence("opt-1", "2026-01-01T00:00:00Z"),
                             evidence("opt-2", "2026-04-01T00:00:00Z")]}

    def test_review_gate_never_calls_candidate_a_detection(self):
        result = MODULE.build_review(self.ledger(), [candidate()])
        item = result["candidates"][0]
        self.assertEqual(item["status"], "eligible_for_human_review_only")
        self.assertEqual(result["status"], "surface_anomaly_review_gate_only")
        self.assertIn("not a detection", item["interpretation"])
        self.assertIn("detection_probability", result["prohibited_outputs"])

    def test_below_effective_resolution_blocks_review(self):
        ledger = self.ledger()
        ledger["evidence"][0]["target_observability_screen"] = "below_effective_resolution"
        result = MODULE.build_review(ledger, [candidate()])
        self.assertEqual(result["blocked_count"], 1)
        self.assertTrue(any("effective-resolution" in x for x in result["candidates"][0]["blockers"]))

    def test_missing_or_insufficient_target_samples_blocks_review(self):
        item = candidate()
        item["sampling_assessment"]["valid_target_pixel_count"] = 8
        result = MODULE.build_review(self.ledger(), [item])
        self.assertTrue(any("minimum of 9" in x for x in result["candidates"][0]["blockers"]))

    def test_single_date_does_not_pass_temporal_gate(self):
        item = candidate()
        item["temporal_assessment"]["evidence_ids"] = ["opt-1"]
        result = MODULE.build_review(self.ledger(), [item])
        self.assertTrue(any("fewer than two distinct" in x for x in result["candidates"][0]["blockers"]))

    def test_unresolved_surface_confounder_blocks_review(self):
        ledger = self.ledger()
        ledger["evidence"][0]["surface_confounders"]["factors"]["building_geometry"]["status"] = "possible"
        result = MODULE.build_review(ledger, [candidate()])
        self.assertTrue(any("remains possible" in x for x in result["candidates"][0]["blockers"]))

    def test_missing_surface_audit_blocks_review(self):
        ledger = self.ledger()
        ledger["evidence"][0]["surface_confounders"] = None
        result = MODULE.build_review(ledger, [candidate()])
        self.assertTrue(any("no surface-confounder audit" in x for x in result["candidates"][0]["blockers"]))

    def test_supporting_and_contradicting_evidence_must_be_disjoint(self):
        item = candidate()
        item["contradicting_evidence_ids"] = ["opt-1"]
        with self.assertRaisesRegex(ValueError, "must be disjoint"):
            MODULE.build_review(self.ledger(), [item])

    def test_unlinked_candidate_evidence_is_rejected(self):
        item = candidate()
        item["evidence_ids"].append("missing")
        with self.assertRaisesRegex(ValueError, "Unknown candidate evidence"):
            MODULE.build_review(self.ledger(), [item])


if __name__ == "__main__":
    unittest.main()
