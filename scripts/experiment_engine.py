"""Experiment registry, confidence threshold, promotion and rollback."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
EXPERIMENT_PATH = ROOT / "data" / "experiments.json"
RULES_PATH = ROOT / "data" / "learned_rules.json"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load_json(path: Path, default: dict) -> dict:
    if not path.exists():
        return default
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else default
    except json.JSONDecodeError:
        return default


def confidence_interval(successes: int, trials: int) -> float:
    if trials <= 0:
        return 0
    rate = successes / trials
    return max(0, rate - 1.96 * math.sqrt(rate * (1 - rate) / trials))


def evaluate_experiment(experiment: dict[str, Any], *, min_samples: int = 30, min_confidence: float = 0.95) -> str:
    control = experiment.get("control", {})
    variant = experiment.get("variant", {})
    control_trials = int(control.get("trials", 0))
    variant_trials = int(variant.get("trials", 0))
    if control_trials < min_samples or variant_trials < min_samples:
        return "collecting"
    control_rate = int(control.get("successes", 0)) / control_trials
    variant_rate = int(variant.get("successes", 0)) / variant_trials
    if variant_rate <= control_rate:
        return "rollback"
    lower_bound = confidence_interval(int(variant.get("successes", 0)), variant_trials)
    if lower_bound >= control_rate and min_confidence >= 0.95:
        return "promote"
    return "collecting"


def update_experiment(experiment_id: str, variant: str, successes: int, trials: int) -> dict[str, Any]:
    data = load_json(EXPERIMENT_PATH, {"version": 1, "experiments": []})
    experiment = next(
        (item for item in data.get("experiments", []) if item.get("id") == experiment_id),
        None,
    )
    if experiment is None:
        experiment = {
            "id": experiment_id,
            "hypothesis": "",
            "control": {"successes": 0, "trials": 0},
            "variant": {"successes": 0, "trials": 0},
            "status": "collecting",
            "created_at": utc_now(),
        }
        data.setdefault("experiments", []).append(experiment)
    bucket = experiment["variant"] if variant == "variant" else experiment["control"]
    bucket["successes"] = int(bucket.get("successes", 0)) + successes
    bucket["trials"] = int(bucket.get("trials", 0)) + trials
    experiment["status"] = evaluate_experiment(experiment)
    experiment["updated_at"] = utc_now()
    data["updated_at"] = utc_now()
    EXPERIMENT_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if experiment["status"] == "promote":
        rules = load_json(RULES_PATH, {"version": 1, "rules": []})
        rules.setdefault("rules", []).append({
            "experiment_id": experiment_id,
            "rule": "promote_variant",
            "created_at": utc_now(),
        })
        RULES_PATH.write_text(json.dumps(rules, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return experiment


def main() -> int:
    data = load_json(EXPERIMENT_PATH, {"version": 1, "experiments": []})
    print(json.dumps({"ok": True, "experiments": len(data.get("experiments", []))}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
