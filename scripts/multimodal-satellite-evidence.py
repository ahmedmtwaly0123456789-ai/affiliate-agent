#!/usr/bin/env python3
"""Build a traceable multimodal satellite surface-evidence ledger.

Consumes normalized outputs from the existing optical, SAR, temporal and
foundation-model feature workflows. It does not process raw imagery, infer
subsurface geometry, or produce cavity probabilities/depths.
"""
import argparse
import json
import math
import sys
from collections import defaultdict
from datetime import datetime


ALLOWED_FAMILIES = {"optical", "sar_backscatter", "insar_deformation"}
REQUIRED_OBSERVATION_FIELDS = ("sensor", "indicator", "target_side_m", "effective_resolution_m")



def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_timestamp(value):
    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.tzinfo is not None
    except ValueError:
        return False


def validate_observation(item):
    missing = [key for key in REQUIRED_OBSERVATION_FIELDS if key not in item or item.get(key) is None]
    if missing:
        return False, "missing_core_fields:" + ",".join(missing)
    if not isinstance(item["sensor"], str) or not item["sensor"].strip():
        return False, "invalid_sensor"
    if not isinstance(item["indicator"], str) or not item["indicator"].strip():
        return False, "invalid_indicator"
    if not finite(item["target_side_m"]) or item["target_side_m"] <= 0:
        return False, "invalid_target_side_m"
    resolution = item["effective_resolution_m"]
    try:
        if finite(resolution):
            valid_resolution = resolution > 0
        elif isinstance(resolution, (list, tuple)) and len(resolution) == 2:
            valid_resolution = all(finite(x) and x > 0 for x in resolution)
        elif isinstance(resolution, dict):
            valid_resolution = all(finite(resolution.get(k)) and resolution[k] > 0 for k in ("axis_1_m", "axis_2_m"))
        else:
            valid_resolution = False
    except (TypeError, ValueError):
        valid_resolution = False
    if not valid_resolution:
        return False, "missing_or_invalid_native_effective_resolution"
    gaps = []
    if not validate_timestamp(item.get("acquired_at")):
        gaps.append("exact_acquisition_timestamp_unavailable")
    for key in ("registration_error_m", "registration_tolerance_m"):
        if not finite(item.get(key)) or item[key] < 0:
            gaps.append("missing_or_invalid_" + key)
    for key in ("processing_consistent", "radiometric_consistent"):
        if item.get(key) is not True:
            gaps.append(key + "_not_verified")
    if item.get("quality_status") != "adequate":
        gaps.append("data_quality_not_adequate")
    if item.get("uncertainty_bounded") is not True:
        gaps.append("uncertainty_not_bounded")
    return True, gaps

