#!/usr/bin/env python3
"""Assess recurrence and data quality in multi-temporal surface indicators.

This is a conservative descriptive screen. It does not estimate cavity probability,
subsurface depth, or a causal relationship between surface changes and cavities.
"""
import argparse
import datetime as dt
import json
import math
import sys
from collections import Counter

OPTICAL_KEYS = ("NDVI", "NDWI", "NDBI", "BSI")
RADAR_KEYS = ("VV_dB", "VH_dB", "VH_VV_ratio")
MIN_VALID_TARGET_PIXELS = 9
UPSTREAM_ADEQUATE_TARGET_STATUS = "adequate_for_internal_summary_only"


def finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def metric_value(period, sensor, key):
    section = period.get("optical" if sensor == "optical" else "radar", {})
    status_key = "target_sampling_status"
    status = section.get(status_key)
    if status != UPSTREAM_ADEQUATE_TARGET_STATUS:
        return None, "insufficient_target_sampling"
    valid_pixels = section.get("valid_target_pixels")
    if (not isinstance(valid_pixels, int) or isinstance(valid_pixels, bool)
            or valid_pixels < MIN_VALID_TARGET_PIXELS):
        return None, "insufficient_target_sampling"
    value = section.get("target_vs_context", {}).get(key, {}).get("robust_z")
    if not finite_number(value):
        return None, "missing_or_undefined_robust_z"
    return float(value), None


def validate_period_independence(periods):
    seen_ids, seen_ranges = set(), set()
    normalized = []
    for index, item in enumerate(periods):
        if not isinstance(item, dict):
            raise ValueError("Each period result must be an object.")
        period_id = item.get("period_id")
        if not isinstance(period_id, str) or not period_id.strip():
            raise ValueError("Every period requires a non-empty period_id.")
        if period_id in seen_ids:
            raise ValueError("Duplicate period_id values are not independent temporal observations.")
        seen_ids.add(period_id)
        interval = item.get("period")
        if not isinstance(interval, dict):
            raise ValueError("Every period requires a start/end interval.")
        try:
            start = dt.date.fromisoformat(interval.get("start", ""))
            end = dt.date.fromisoformat(interval.get("end", ""))
        except (TypeError, ValueError) as exc:
            raise ValueError("Period start/end must be ISO-8601 calendar dates.") from exc
        if start > end:
            raise ValueError("Period start must not be after period end.")
        key = (start, end)
        if key in seen_ranges:
            raise ValueError("Duplicate date ranges cannot be counted as independent periods.")
        seen_ranges.add(key)
        normalized.append((start, end, index))
    ordered = sorted(normalized, key=lambda value: value[0])
    for previous, current in zip(ordered, ordered[1:]):
        if current[0] <= previous[1]:
            raise ValueError("Temporal periods must not overlap.")
    if normalized != ordered:
        raise ValueError("Period results must be supplied in chronological order.")
    return True


def assess(report, min_periods=4, min_recurrent_periods=3, threshold=2.0):
    periods = report.get("period_results")
    if not isinstance(periods, list) or len(periods) < min_periods:
        raise ValueError(f"At least {min_periods} period results are required.")
    validate_period_independence(periods)
    if min_recurrent_periods < 2 or min_recurrent_periods > len(periods):
        raise ValueError("min_recurrent_periods must be between 2 and the period count.")
    if not finite_number(threshold) or threshold <= 0:
        raise ValueError("threshold must be positive and finite.")

    assessments = []
    for sensor, keys in (("optical", OPTICAL_KEYS), ("radar", RADAR_KEYS)):
        for key in keys:
            observations, rejected = [], Counter()
            excluded_periods = []
            for period in periods:
                value, reason = metric_value(period, sensor, key)
                if reason:
                    rejected[reason] += 1
                    excluded_periods.append({
                        "period_id": period.get("period_id"),
                        "period": period.get("period"),
                        "reason": reason,
                    })
                else:
                    observations.append({
                        "period_id": period.get("period_id"),
                        "period": period.get("period"),
                        "robust_z": value,
                        "direction": "higher_than_context" if value > 0 else "lower_than_context" if value < 0 else "no_contrast",
                    })
            positive = sum(x["robust_z"] >= threshold for x in observations)
            negative = sum(x["robust_z"] <= -threshold for x in observations)
            assessable = len(observations) >= min_recurrent_periods
            recurrent = (max(positive, negative) >= min_recurrent_periods) if assessable else None
            direction = "higher_than_context" if positive >= min_recurrent_periods and positive >= negative else (
                "lower_than_context" if negative >= min_recurrent_periods else None
            )
            assessments.append({
                "sensor_family": sensor,
                "indicator": key,
                "valid_periods": len(observations),
                "assessment_status": "assessable" if assessable else "not_observable",
                "required_recurrent_periods": min_recurrent_periods,
                "robust_z_threshold": float(threshold),
                "positive_contrast_periods": positive,
                "negative_contrast_periods": negative,
                "recurrent_surface_contrast": recurrent,
                "recurrence_direction": direction,
                "period_observations": observations,
                "excluded_period_reasons": dict(rejected),
                "excluded_periods": excluded_periods,
                "interpretation": "Descriptive recurrence of a target-versus-context surface contrast only; not a cavity indicator validated for subsurface detection."
            })

    status_counts = Counter(
        p.get("optical", {}).get("target_sampling_status", "missing")
        for p in periods
    )
    radar_status_counts = Counter(
        p.get("radar", {}).get("target_sampling_status", "missing")
        for p in periods
    )
    recurring = [x for x in assessments if x["recurrent_surface_contrast"]]
    return {
        "method_version": "temporal-recurrence-quality-screen-v1",
        "status": "descriptive_multi_temporal_surface_screen" if any(x["assessment_status"] == "assessable" for x in assessments) else "not_observable",
        "status_reason": None if any(x["assessment_status"] == "assessable" for x in assessments) else "No indicator has enough valid periods for recurrence assessment; this is not evidence of absence or presence of a subsurface feature.",
        "period_count": len(periods),
        "minimum_periods_required": min_periods,
        "minimum_recurrent_periods": min_recurrent_periods,
        "robust_z_threshold": float(threshold),
        "optical_target_sampling_status_counts": dict(status_counts),
        "radar_target_sampling_status_counts": dict(radar_status_counts),
        "indicator_assessments": assessments,
        "assessable_indicator_count": sum(x["assessment_status"] == "assessable" for x in assessments),
        "not_observable_indicator_count": sum(x["assessment_status"] == "not_observable" for x in assessments),
        "recurring_surface_contrasts_count": len(recurring),
        "recurring_surface_contrasts": [
            {"sensor_family": x["sensor_family"], "indicator": x["indicator"],
             "direction": x["recurrence_direction"],
             "periods": x["positive_contrast_periods"] if x["recurrence_direction"] == "higher_than_context" else x["negative_contrast_periods"]}
            for x in recurring
        ],
        "scientific_guardrails": [
            "A recurring surface contrast is not evidence that a cavity exists.",
            "No cavity probability, depth, size, or subsurface geometry is estimated.",
            "Cloud, moisture, rainfall, vegetation seasonality, cultivation, construction, orbit geometry, speckle and processing can produce surface contrasts.",
            "A small AOI may be sub-pixel or inadequately sampled even when output pixel spacing appears finer.",
            "Synthetic data and repeated composites are not ground truth or independent validation."
        ],
        "required_next_validation": "Evaluate on independently labelled positive and negative sites with geographic holdouts and sensor/product-specific sampling checks; retain a not-observable outcome when evidence is inadequate."
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="temporal-report.json")
    parser.add_argument("--output", default="temporal-evidence-quality.json")
    parser.add_argument("--min-periods", type=int, default=4)
    parser.add_argument("--min-recurrent-periods", type=int, default=3)
    parser.add_argument("--robust-z-threshold", type=float, default=2.0)
    args = parser.parse_args()
    try:
        if args.min_periods < 2:
            raise ValueError("min-periods must be at least 2.")
        with open(args.input, encoding="utf-8") as handle:
            report = json.load(handle)
        result = assess(report, args.min_periods, args.min_recurrent_periods, args.robust_z_threshold)
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
        print(json.dumps({"ok": True, "period_count": result["period_count"],
                          "recurring_surface_contrasts_count": result["recurring_surface_contrasts_count"],
                          "assessable_indicator_count": result["assessable_indicator_count"],
                          "output": args.output, "status": result["status"]}))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
