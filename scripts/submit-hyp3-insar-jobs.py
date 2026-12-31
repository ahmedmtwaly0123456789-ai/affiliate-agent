#!/usr/bin/env python3
"""Submit at most one prepared HyP3 InSAR job after explicit public-job acknowledgement."""
import argparse
import json
import os
import sys


def submit(plan, token, confirm_public_submission=False,
           acknowledge_context_only=False, client_factory=None):
    if confirm_public_submission is not True:
        raise ValueError("Explicit public-job submission confirmation is required.")
    if not isinstance(token, str) or not token.strip():
        raise ValueError("EARTHDATA_TOKEN is required.")
    if not isinstance(plan, dict) or plan.get("status") != "dry_run_plan_ready":
        raise ValueError("A valid dry-run HyP3 job plan is required.")
    if plan.get("submission_performed") is not False:
        raise ValueError("Input plan must be a non-submitting dry-run plan.")
    if plan.get("target_observability", {}).get("status") == "not_observable_at_target_scale":
        if acknowledge_context_only is not True:
            raise ValueError("The target is below HyP3 resolution; explicit context-only acknowledgement is required.")
    jobs = plan.get("jobs")
    if not isinstance(jobs, list) or len(jobs) != 1:
        raise ValueError("This initial submission path permits exactly one prepared job.")
    prepared = jobs[0].get("job")
    if not isinstance(prepared, dict) or prepared.get("job_type") != "INSAR_GAMMA":
        raise ValueError("Prepared job must be an ASF HyP3 INSAR_GAMMA request.")
    params = prepared.get("job_parameters")
    if not isinstance(params, dict) or not params.get("granule1") or not params.get("granule2"):
        raise ValueError("Prepared job is missing its two SLC granule identifiers.")
    if not prepared.get("name") or any(ch in prepared["name"] for ch in ("/", "\\", "\n", "\r")):
        raise ValueError("Job name must be a simple non-location-bearing identifier.")
    if client_factory is None:
        from hyp3_sdk import HyP3
        client_factory = lambda token: HyP3(token=token)
    client = client_factory(token)
    existing = client.find_jobs(name=prepared["name"], job_type="INSAR_GAMMA")
    existing_jobs = getattr(existing, "jobs", [])
    if existing_jobs:
        return {
            "method_version": "hyp3-insar-submit-v1",
            "status": "existing_job_already_found",
            "provider": "ASF HyP3 Basic",
            "submission_performed": False,
            "authentication_performed": True,
            "submitted_job_count": 0,
            "existing_jobs": [{
                "job_id": getattr(job, "job_id", None),
                "status_code": getattr(job, "status_code", None),
                "name": getattr(job, "name", prepared["name"])
            } for job in existing_jobs],
            "credits_spent": 0,
            "scientific_scope": "No new job was submitted; existing job status only."
        }
    batch = client.submit_prepared_jobs(prepared)
    submitted = []
    for job in getattr(batch, "jobs", []):
        submitted.append({
            "job_id": getattr(job, "job_id", None),
            "status_code": getattr(job, "status_code", None),
            "name": getattr(job, "name", prepared["name"])
        })
    if not submitted:
        raise RuntimeError("HyP3 accepted no job identifiers; inspect the service response.")
    return {
        "method_version": "hyp3-insar-submit-v1",
        "status": "submitted",
        "provider": "ASF HyP3 Basic",
        "submission_performed": True,
        "authentication_performed": True,
        "submitted_job_count": len(submitted),
        "jobs": submitted,
        "public_visibility_acknowledged": True,
        "context_only_acknowledged": acknowledge_context_only is True,
        "credits_spent": "not reported by submission response; verify in HyP3 account",
        "product_retention_note": "Download/archive products promptly; most HyP3 Basic products expire after 14 days.",
        "scientific_scope": "LOS surface-deformation context only. No underground cavity detection or depth estimate."
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--output", default="hyp3-insar-submission.json")
    parser.add_argument("--confirm-public-submission", action="store_true")
    parser.add_argument("--acknowledge-context-only", action="store_true")
    args = parser.parse_args()
    try:
        with open(args.plan, encoding="utf-8") as handle:
            plan_payload = json.load(handle)
        token = os.environ.get("EARTHDATA_TOKEN")
        result = submit(
            plan_payload,
            token,
            confirm_public_submission=args.confirm_public_submission,
            acknowledge_context_only=args.acknowledge_context_only
        )
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
        print(json.dumps({
            "status": result["status"],
            "submitted_job_count": result["submitted_job_count"],
            "output": args.output
        }, ensure_ascii=False))
        return 0
    except Exception as exc:
        message = str(exc)
        secret = os.environ.get("EARTHDATA_TOKEN")
        if secret:
            message = message.replace(secret, "[REDACTED]")
        print(json.dumps({"status": "not_submitted", "error": message}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
