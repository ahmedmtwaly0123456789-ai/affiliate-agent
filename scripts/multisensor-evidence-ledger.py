#!/usr/bin/env python3
"""Validate and align multisensor evidence metadata without producing detection scores."""
import argparse
import datetime as dt
import json
import math
import sys

ROLE_BY_SENSOR = {
    "sentinel2_optical": ("surface_spectral_context", "optical_surface_reflectance", "sentinel-2"),
    "sentinel1_sar_backscatter": ("surface_backscatter_context", "sar_backscatter", "sentinel-1"),
    "sentinel1_insar": ("surface_displacement_coherence_context", "insar_surface_displacement_or_coherence", "sentinel-1"),
    "dem": ("surface_topography_context", "surface_elevation", "dem"),
    "prithvi_embedding": ("contextual_earth_observation_embedding", "pretrained_contextual_embedding", "prithvi"),
}
RESOLUTION_KEYS = ("x", "y")


def _positive_pair(value, field, optional=False):
    if value is None and optional:
        return None
    if not isinstance(value, dict) or any(k not in value for k in RESOLUTION_KEYS):
        raise ValueError(f"{field} must contain positive x and y values.")
    pair = {k: float(value[k]) for k in RESOLUTION_KEYS}
    if not all(math.isfinite(v) and v > 0 for v in pair.values()):
        raise ValueError(f"{field} values must be finite and positive.")
    return pair


def validate_bbox(value, field):
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise ValueError(f"{field} must be [west,south,east,north] in WGS84.")
    west, south, east, north = [float(v) for v in value]
    if not all(math.isfinite(v) for v in (west, south, east, north)):
        raise ValueError(f"{field} coordinates must be finite.")
    if west < -180 or east > 180 or south < -90 or north > 90 or west >= east or south >= north:
        raise ValueError(f"{field} is not a valid WGS84 bounding box.")
    return [west, south, east, north]


def intersects(a, b):
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def target_dimensions_m(bbox):
    west, south, east, north = bbox
    latitude = (south + north) / 2.0
    width = (east - west) * 111320.0 * math.cos(math.radians(latitude))
    height = (north - south) * 111320.0
    return {"x": width, "y": height}


def parse_acquisition_time(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Dynamic evidence requires acquisition_time in ISO-8601 format.")
    normalized = value.strip().replace("Z", "+00:00")
    try:
        parsed = dt.datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError("acquisition_time must be ISO-8601.") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("acquisition_time must include an explicit timezone.")
    return parsed.astimezone(dt.timezone.utc)



URBAN_CONTEXT_CLASSES = {"building", "road", "impervious", "vegetation", "water", "construction_change"}
URBAN_CONFOUNDER_FLAGS = {"building_scattering", "layover", "shadow", "road_traffic",
    "construction_change", "vegetation", "water", "surface_moisture", "thermal_material", "unknown"}


def validate_urban_context(value):
    """Validate descriptive surface-context metadata; never turn it into a target score."""
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("urban_context must be an object.")
    source_id = value.get("source_id")
    if not isinstance(source_id, str) or not source_id.strip():
        raise ValueError("urban_context.source_id is required for provenance.")
    status = value.get("classification_status")
    if status not in {"screening_only", "validation_documented", "unavailable"}:
        raise ValueError("urban_context.classification_status is unsupported.")
    validation_reference = value.get("validation_reference")
    if status == "validation_documented" and (not isinstance(validation_reference, str) or not validation_reference.strip()):
        raise ValueError("urban_context.validation_reference is required when validation is documented.")
    resolution = _positive_pair(value.get("native_resolution_m"), "urban_context.native_resolution_m")
    layers = value.get("layers", {})
    if not isinstance(layers, dict):
        raise ValueError("urban_context.layers must be an object.")
    normalized = {}
    for name, item in layers.items():
        if name not in URBAN_CONTEXT_CLASSES:
            raise ValueError(f"Unsupported urban context class: {name}")
        if not isinstance(item, dict):
            raise ValueError(f"urban_context.layers.{name} must be an object.")
        row = {}
        for key in ("target_fraction", "context_fraction", "target_valid_coverage", "context_valid_coverage"):
            number = item.get(key)
            if number is not None:
                number = float(number)
                if not math.isfinite(number) or not 0 <= number <= 1:
                    raise ValueError(f"urban_context.layers.{name}.{key} must be between 0 and 1.")
            row[key] = number
        normalized[name] = row
    flags = value.get("confounder_flags", [])
    if not isinstance(flags, list) or any(flag not in URBAN_CONFOUNDER_FLAGS for flag in flags):
        raise ValueError("urban_context.confounder_flags contains an unsupported flag.")
    return {
        "source_id": source_id.strip(),
        "classification_status": status,
        "native_resolution_m": resolution,
        "layers": normalized,
        "confounder_flags": sorted(set(flags)),
        "interpretation": "Surface-context metadata only; not evidence of a buried target or depth."
    }


SURFACE_CONFOUNDER_FACTORS = {
    "building_geometry", "layover", "radar_shadow", "double_bounce",
    "vegetation_or_phenology", "surface_moisture_or_water",
    "construction_or_demolition", "road_or_traffic_activity",
    "atmospheric_or_radiometric_effect", "co_registration_error",
    "illumination_or_view_geometry", "topographic_effect",
}


def validate_surface_confounders(value):
    """Validate an evidence-linked alternative-explanation audit, never a target score."""
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("surface_confounders must be an object.")
    assessment_id = value.get("assessment_id")
    if not isinstance(assessment_id, str) or not assessment_id.strip():
        raise ValueError("surface_confounders.assessment_id is required.")
    factors = value.get("factors")
    if not isinstance(factors, dict):
        raise ValueError("surface_confounders.factors must be an object.")
    missing = SURFACE_CONFOUNDER_FACTORS - set(factors)
    extra = set(factors) - SURFACE_CONFOUNDER_FACTORS
    if missing:
        raise ValueError("surface_confounders missing explicit factor statuses: " + ", ".join(sorted(missing)))
    if extra:
        raise ValueError("Unsupported surface confounder factors: " + ", ".join(sorted(extra)))
    normalized = {}
    allowed_statuses = {"not_assessed", "possible", "observed", "ruled_out_with_evidence"}
    for factor in sorted(SURFACE_CONFOUNDER_FACTORS):
        item = factors[factor]
        if not isinstance(item, dict):
            raise ValueError("surface_confounders." + factor + " must be an object.")
        status = item.get("status")
        if status not in allowed_statuses:
            raise ValueError("Unsupported status for surface confounder " + factor)
        evidence_ids = item.get("evidence_ids", [])
        if not isinstance(evidence_ids, list) or any(
            not isinstance(identifier, str) or not identifier.strip() for identifier in evidence_ids
        ):
            raise ValueError("surface_confounders." + factor + ".evidence_ids must be non-empty strings.")
        if len(set(evidence_ids)) != len(evidence_ids):
            raise ValueError("Duplicate evidence IDs for surface confounder " + factor)
        validation_evidence_ids = item.get("validation_evidence_ids", [])
        if not isinstance(validation_evidence_ids, list) or any(
            not isinstance(identifier, str) or not identifier.strip()
            for identifier in validation_evidence_ids
        ):
            raise ValueError("surface_confounders." + factor + ".validation_evidence_ids must be non-empty strings.")
        if len(set(validation_evidence_ids)) != len(validation_evidence_ids):
            raise ValueError("Duplicate validation evidence IDs for surface confounder " + factor)
        method = item.get("assessment_method")
        validation = item.get("independent_validation")
        notes = item.get("notes")
        if status in {"possible", "observed"}:
            if not evidence_ids:
                raise ValueError(f"{factor} status {status} requires evidence_ids.")
            if not isinstance(method, str) or not method.strip():
                raise ValueError(f"{factor} status {status} requires assessment_method.")
        if status == "ruled_out_with_evidence":
            if not evidence_ids:
                raise ValueError(f"{factor} cannot be ruled out without evidence_ids.")
            if not validation_evidence_ids:
                raise ValueError(f"{factor} ruled_out_with_evidence requires validation_evidence_ids.")
            if set(evidence_ids) & set(validation_evidence_ids):
                raise ValueError(f"{factor} validation_evidence_ids must be distinct from evidence_ids.")
            if not isinstance(validation, str) or not validation.strip():
                raise ValueError(f"{factor} ruled_out_with_evidence requires independent_validation.")
        if method is not None and (not isinstance(method, str) or not method.strip()):
            raise ValueError("assessment_method must be a non-empty string when supplied.")
        if validation is not None and (not isinstance(validation, str) or not validation.strip()):
            raise ValueError("independent_validation must be a non-empty string when supplied.")
        if notes is not None and not isinstance(notes, str):
            raise ValueError("notes must be a string when supplied.")
        normalized[factor] = {
            "status": status,
            "evidence_ids": evidence_ids,
            "validation_evidence_ids": validation_evidence_ids,
            "assessment_method": method.strip() if isinstance(method, str) else None,
            "independent_validation": validation.strip() if isinstance(validation, str) else None,
            "notes": notes,
        }
    return {"assessment_id": assessment_id.strip(), "factors": normalized,
            "interpretation": "Alternative surface explanations audit only; not a buried-target score or probability."}

def validate_record(record, target_bbox):
    if not isinstance(record, dict):
        raise ValueError("Each evidence record must be an object.")
    required = ("evidence_id", "sensor", "evidence_type", "source_uri", "crs",
                "processing_level", "quality_flags", "footprint_bbox_wgs84",
                "native_resolution_m", "pixel_spacing_m", "resampling_history")
    missing = [key for key in required if key not in record]
    if missing:
        raise ValueError("Missing required evidence metadata: " + ", ".join(missing))
    sensor = record["sensor"]
    if sensor not in ROLE_BY_SENSOR:
        raise ValueError(f"Unsupported sensor type: {sensor}")
    expected_role, expected_type, sensor_family = ROLE_BY_SENSOR[sensor]
    if record["evidence_type"] != expected_type:
        raise ValueError(f"{sensor} evidence_type must be {expected_type}.")
    if not all(isinstance(record[k], str) and record[k].strip() for k in
               ("evidence_id", "source_uri", "crs", "processing_level")):
        raise ValueError("evidence_id, source_uri, CRS and processing_level must be non-empty strings.")
    if not isinstance(record["quality_flags"], list) or not all(isinstance(x, str) for x in record["quality_flags"]):
        raise ValueError("quality_flags must be a list of strings.")
    if not isinstance(record["resampling_history"], list):
        raise ValueError("resampling_history must be a list.")
    footprint = validate_bbox(record["footprint_bbox_wgs84"], "footprint_bbox_wgs84")
    native = _positive_pair(record["native_resolution_m"], "native_resolution_m")
    spacing = _positive_pair(record["pixel_spacing_m"], "pixel_spacing_m")
    effective = _positive_pair(record.get("effective_resolution_m"), "effective_resolution_m", optional=True)

    temporal_role = record.get("temporal_role", "dynamic_observation")
    acquisition = None
    acquisition_times = []
    if temporal_role == "static_reference":
        if sensor != "dem":
            raise ValueError("Only DEM evidence may use temporal_role=static_reference.")
        if record.get("acquisition_time") not in (None, ""):
            acquisition = parse_acquisition_time(record["acquisition_time"])
    elif temporal_role == "dynamic_observation":
        acquisition = parse_acquisition_time(record.get("acquisition_time"))
    elif temporal_role == "multi_temporal_embedding":
        if sensor != "prithvi_embedding":
            raise ValueError("Only Prithvi embeddings may use temporal_role=multi_temporal_embedding.")
        dates = record.get("acquisition_times")
        if not isinstance(dates, list) or not dates:
            raise ValueError("Multi-temporal embeddings require a non-empty acquisition_times list.")
        acquisition_times = [parse_acquisition_time(value) for value in dates]
        if acquisition_times != sorted(acquisition_times):
            raise ValueError("Prithvi acquisition_times must be chronological.")
        if len(set(acquisition_times)) != len(acquisition_times):
            raise ValueError("Prithvi acquisition_times must be unique; duplicate dates are not independent acquisitions.")
    else:
        raise ValueError("Unsupported temporal_role.")

    covered = intersects(footprint, target_bbox)
    dimensions = target_dimensions_m(target_bbox)
    if not covered:
        observability = "outside_target_footprint"
    elif effective is None:
        observability = "unknown_effective_resolution"
    elif dimensions["x"] < effective["x"] or dimensions["y"] < effective["y"]:
        observability = "below_effective_resolution"
    else:
        observability = "geometric_support_only_not_detection"
    # Records sharing a sensor family and acquisition event are dependent evidence.
    # This is a lineage grouping, not a claim that different families are independent.
    if temporal_role == "multi_temporal_embedding":
        dependency_key = "|".join(value.isoformat() for value in acquisition_times)
    elif acquisition is not None:
        dependency_key = acquisition.isoformat()
    else:
        dependency_key = "static"
    dependency_group = record.get("dependency_group")
    if dependency_group is not None and (not isinstance(dependency_group, str) or not dependency_group.strip()):
        raise ValueError("dependency_group must be a non-empty string when supplied.")
    dependency_group = dependency_group or f"{sensor_family}:{dependency_key}"
    urban_context = validate_urban_context(record.get("urban_context"))
    surface_confounders = validate_surface_confounders(record.get("surface_confounders"))
    warnings = []
    if record["resampling_history"]:
        warnings.append("Resampling history is present; pixel spacing must not be interpreted as improved native or effective resolution.")
    if effective is None:
        warnings.append("Effective resolution is missing; native resolution and pixel spacing were not substituted.")
    return {
        "evidence_id": record["evidence_id"],
        "sensor": sensor,
        "evidence_type": record["evidence_type"],
        "evidence_role": expected_role,
        "sensor_family": sensor_family,
        "dependency_group": dependency_group,
        "independence_class": "dependent_within_dependency_group",
        "source_uri": record["source_uri"],
        "acquisition_time": acquisition.isoformat() if acquisition else None,
        "acquisition_times": [value.isoformat() for value in acquisition_times],
        "temporal_role": temporal_role,
        "crs": record["crs"],
        "processing_level": record["processing_level"],
        "footprint_bbox_wgs84": footprint,
        "footprint_intersects_target": covered,
        "native_resolution_m": native,
        "effective_resolution_m": effective,
        "pixel_spacing_m": spacing,
        "resampling_history": record["resampling_history"],
        "quality_flags": record["quality_flags"],
        "urban_context": urban_context,
        "surface_confounders": surface_confounders,
        "target_dimensions_approx_m": dimensions,
        "target_observability_screen": observability,
        "warnings": warnings,
    }


def build_report(target_bbox, records):
    target = validate_bbox(target_bbox, "target_bbox_wgs84")
    if not isinstance(records, list) or not records:
        raise ValueError("At least one evidence record is required.")
    ids = [r.get("evidence_id") for r in records if isinstance(r, dict)]
    if len(ids) != len(records) or len(set(ids)) != len(ids):
        raise ValueError("Evidence IDs must be present and unique.")
    normalized = [validate_record(record, target) for record in records]
    evidence_id_set = set(ids)
    assessment_ids = set()
    confounder_status_counts = {"not_assessed": 0, "possible": 0, "observed": 0, "ruled_out_with_evidence": 0}
    for item in normalized:
        assessment = item["surface_confounders"]
        if assessment is None:
            continue
        if assessment["assessment_id"] in assessment_ids:
            raise ValueError("surface_confounder assessment IDs must be unique.")
        assessment_ids.add(assessment["assessment_id"])
        for factor, detail in assessment["factors"].items():
            unknown_ids = set(detail["evidence_ids"]) - evidence_id_set
            if unknown_ids:
                raise ValueError(f"Unknown evidence IDs for surface confounder {factor}: " + ", ".join(sorted(unknown_ids)))
            unknown_validation_ids = set(detail["validation_evidence_ids"]) - evidence_id_set
            if unknown_validation_ids:
                raise ValueError(
                    f"Unknown validation evidence IDs for surface confounder {factor}: "
                    + ", ".join(sorted(unknown_validation_ids))
                )
            if set(detail["evidence_ids"]) & set(detail["validation_evidence_ids"]):
                raise ValueError(f"Validation evidence must be distinct for surface confounder {factor}.")
            confounder_status_counts[detail["status"]] += 1
    dynamic_times = [r["acquisition_time"] for r in normalized if r["acquisition_time"]]
    dynamic_times.extend(value for r in normalized for value in r["acquisition_times"])
    roles = sorted({r["evidence_role"] for r in normalized})
    dependency_groups = {}
    for item in normalized:
        group = dependency_groups.setdefault(item["dependency_group"], {
            "sensor_family": item["sensor_family"], "evidence_ids": [], "evidence_roles": []
        })
        group["evidence_ids"].append(item["evidence_id"])
        if item["evidence_role"] not in group["evidence_roles"]:
            group["evidence_roles"].append(item["evidence_role"])
    family_groups = {}
    for item in normalized:
        family_groups.setdefault(item["sensor_family"], []).append(item["evidence_id"])
    return {
        "status": "multisensor_metadata_alignment_only",
        "target_bbox_wgs84": target,
        "target_dimensions_approx_m": target_dimensions_m(target),
        "evidence_count": len(normalized),
        "urban_context_evidence_count": sum(item["urban_context"] is not None for item in normalized),
        "surface_confounder_assessment_count": sum(item["surface_confounders"] is not None for item in normalized),
        "surface_confounder_status_counts": confounder_status_counts,
        "surface_confounder_policy": "Not-assessed factors remain unknown; possible/observed factors require linked evidence; ruling out a confounder requires linked evidence and an independent validation statement. No score or target probability is computed.",
        "evidence_roles_present": roles,
        "dependency_groups": dependency_groups,
        "sensor_family_membership": family_groups,
        "independence_policy": {
            "within_dependency_group": "dependent; never count records in one group as independent confirmations",
            "within_sensor_family": "potentially correlated even across products or dates; independence requires separate validation",
            "across_sensor_families": "different measurement families do not by themselves prove statistical independence or a shared subsurface cause",
            "fusion": "not performed"
        },
        "dynamic_acquisition_time_range": {
            "earliest": min(dynamic_times) if dynamic_times else None,
            "latest": max(dynamic_times) if dynamic_times else None,
        },
        "evidence": normalized,
        "fusion_status": "not_performed",
        "detection_probability": None,
        "cavity_depth_estimate_m": None,
        "scientific_guardrails": [
            "Optical evidence describes surface spectral reflectance only.",
            "SAR backscatter describes surface scattering context only.",
            "InSAR describes line-of-sight surface displacement and coherence only.",
            "DEM describes surface topography only.",
            "Prithvi embeddings are contextual Earth-observation features, not cavity labels.",
            "No evidence role is converted into underground detection or depth.",
            "Native resolution, effective resolution and pixel spacing remain separate fields.",
            "This report checks metadata and footprint alignment; it does not combine sensor measurements or calculate a probability."
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="JSON with target_bbox_wgs84 and evidence array.")
    parser.add_argument("--output", default="-")
    args = parser.parse_args()
    try:
        payload = json.loads(open(args.input, encoding="utf-8").read())
        result = build_report(payload["target_bbox_wgs84"], payload["evidence"])
        rendered = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        if args.output == "-":
            print(rendered)
        else:
            with open(args.output, "w", encoding="utf-8") as handle:
                handle.write(rendered + "\n")
        return 0
    except Exception as exc:
        print(json.dumps({"status": "invalid_evidence_manifest", "error_type": type(exc).__name__,
                          "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
