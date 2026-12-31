import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


planner = load("plan_hyp3_insar_jobs", "plan-hyp3-insar-jobs.py")
submitter = load("submit_hyp3_insar_jobs", "submit-hyp3-insar-jobs.py")


def sample_plan():
    pair = {
        "master_id": "S1A_IW_SLC__1SDV_20250101T100000_20250101T100025_012345_012345_ABCD",
        "slave_id": "S1A_IW_SLC__1SDV_20250113T100000_20250113T100025_012520_012678_BCDE",
        "master_datetime": "2025-01-01T10:00:00Z",
        "slave_datetime": "2025-01-13T10:00:00Z",
        "relative_orbit": 42,
        "orbit_state": "ascending",
        "polarizations": ["VH", "VV"]
    }
    return planner.plan({"pairs": [pair]}, target_side_m=10, max_jobs=1)


class FakeJob:
    job_id = "test-job-123"
    status_code = "PENDING"
    name = "satellite-research-test"


class FakeBatch:
    jobs = [FakeJob()]


class FakeClient:
    def __init__(self):
        self.calls = []

    def find_jobs(self, **kwargs):
        return type("Found", (), {"jobs": []})()

    def submit_prepared_jobs(self, prepared):
        self.calls.append(prepared)
        return FakeBatch()


class Hyp3SubmissionTests(unittest.TestCase):
    def test_requires_explicit_public_submission_confirmation(self):
        called = []
        with self.assertRaisesRegex(ValueError, "Explicit public-job"):
            submitter.submit(sample_plan(), "token", client_factory=lambda token: called.append(token))
        self.assertEqual(called, [])

    def test_requires_earthdata_token(self):
        with self.assertRaisesRegex(ValueError, "EARTHDATA_TOKEN"):
            submitter.submit(sample_plan(), None, confirm_public_submission=True)

    def test_requires_context_only_acknowledgement_for_small_target(self):
        client = FakeClient()
        with self.assertRaisesRegex(ValueError, "context-only acknowledgement"):
            submitter.submit(sample_plan(), "token", confirm_public_submission=True,
                             client_factory=lambda token: client)
        self.assertEqual(client.calls, [])

    def test_submits_exactly_one_prepared_job_after_both_acknowledgements(self):
        client = FakeClient()
        result = submitter.submit(
            sample_plan(), "token",
            confirm_public_submission=True,
            acknowledge_context_only=True,
            client_factory=lambda token: client
        )
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(result["status"], "submitted")
        self.assertEqual(result["jobs"][0]["job_id"], "test-job-123")
        self.assertTrue(result["public_visibility_acknowledged"])
        self.assertTrue(result["context_only_acknowledged"])
        self.assertEqual(result["credits_spent"], "not reported by submission response; verify in HyP3 account")
        self.assertNotIn("token", str(result).lower())

    def test_existing_matching_job_prevents_duplicate_submission(self):
        class ExistingClient(FakeClient):
            def find_jobs(self, **kwargs):
                return type("Found", (), {"jobs": [FakeJob()]})()
        client = ExistingClient()
        result = submitter.submit(
            sample_plan(), "token",
            confirm_public_submission=True,
            acknowledge_context_only=True,
            client_factory=lambda token: client
        )
        self.assertEqual(result["status"], "existing_job_already_found")
        self.assertFalse(result["submission_performed"])
        self.assertEqual(result["credits_spent"], 0)
        self.assertEqual(client.calls, [])

    def test_refuses_multi_job_batch(self):
        plan = sample_plan()
        plan["jobs"].append(plan["jobs"][0])
        client = FakeClient()
        with self.assertRaisesRegex(ValueError, "exactly one"):
            submitter.submit(plan, "token", confirm_public_submission=True,
                             acknowledge_context_only=True,
                             client_factory=lambda token: client)
        self.assertEqual(client.calls, [])


if __name__ == "__main__":
    unittest.main()
