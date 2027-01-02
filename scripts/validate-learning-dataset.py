#!/usr/bin/env python3
"""Validate provenance, labels and split isolation in a learning JSONL manifest."""
import argparse, datetime as dt, json, math
import numpy as np
import zipfile
from pathlib import Path
from urllib.parse import urlparse


def _load_evidence_tier():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "evidence_tier", Path(__file__).resolve().parent / "evidence_tier.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


EVIDENCE_TIER = _load_evidence_tier()

SPLITS = {"train", "validation", "test"}
MODALITIES = {"sentinel1_slc", "sentinel1_grd", "sentinel2", "hls", "dem", "derived"}
LABEL_TYPES = {"none", "synthetic", "independent_observation", "expert_annotation"}





def target_footprint_pixel_mask(height, width, corners):
    """Return native-grid pixel centres geometrically inside the target polygon."""
    if not isinstance(corners, (list, tuple)) or len(corners) != 4:
        raise ValueError("target_footprint_polygon_invalid")
    points = [(float(point[0]), float(point[1])) for point in corners]
    if not all(math.isfinite(value) for point in points for value in point):
        raise ValueError("target_footprint_polygon_invalid")
    rows, cols = np.indices((int(height), int(width)), dtype=np.float64)
    px, py = cols + 0.5, rows + 0.5
    inside = np.zeros((int(height), int(width)), dtype=bool)
    for index in range(len(points)):
        x1, y1 = points[index]
        x2, y2 = points[(index + 1) % len(points)]
        if y1 == y2:
            continue
        inside ^= ((y1 > py) != (y2 > py)) & (
            px < (x2 - x1) * (py - y1) / (y2 - y1) + x1
        )
    return inside


def count_valid_pixels_inside_target(valid_mask, corners):
    mask = np.asarray(valid_mask, dtype=bool)
    if mask.ndim != 3:
        raise ValueError("target_footprint_valid_mask_shape_invalid")
    footprint = target_footprint_pixel_mask(mask.shape[1], mask.shape[2], corners)
    return [int(np.count_nonzero(scene_mask & footprint)) for scene_mask in mask]


def check_target_pixel_provenance(actual_counts, metadata):
    """Validate recorded target-pixel provenance against the recomputed counts.

    Samples without an evidence_tier field predate the tier policy and must
    still satisfy the original nine-native-pixel gate.
    """
    errors = []
    recorded_min = metadata.get("minimum_valid_native_pixels_inside_target_per_acquisition")
    recorded_counts = metadata.get("target_footprint_valid_native_pixel_count_by_date")
    if "evidence_tier" not in metadata:
        if any(count < 9 for count in actual_counts):
            errors.append("sentinel2_target_has_fewer_than_9_valid_native_pixels")
        if recorded_counts != actual_counts or recorded_min != 9:
            errors.append("sentinel2_target_pixel_count_provenance_mismatch")
        return errors
    allowed_minimums = EVIDENCE_TIER.TIER_MINIMUM_NATIVE_PIXELS.values()
    if recorded_min not in allowed_minimums or recorded_counts != actual_counts:
        errors.append("sentinel2_target_pixel_count_provenance_mismatch")
        return errors
    if any(count < recorded_min for count in actual_counts):
        errors.append("sentinel2_target_below_recorded_minimum_native_pixels")
    expected_tier = EVIDENCE_TIER.lowest_tier(actual_counts)
    if (metadata.get("evidence_tier") != expected_tier
            or metadata.get("training_eligible") is not EVIDENCE_TIER.is_training_eligible(expected_tier)):
        errors.append("sentinel2_evidence_tier_provenance_mismatch")
    return errors


def validate_sentinel2_metadata(row, base_dir):
    errors = []
    relative = row.get("metadata_path")
    if not isinstance(relative, str) or not relative.strip():
        return ["sentinel2_metadata_path_required"]
    candidate = Path(relative)
    if candidate.is_absolute():
        return ["sentinel2_metadata_path_must_be_relative"]
    metadata_path = (base_dir / candidate).resolve()
    try:
        metadata_path.relative_to(base_dir.resolve())
    except ValueError:
        return ["sentinel2_metadata_path_escapes_manifest_directory"]
    if not metadata_path.is_file():
        return ["sentinel2_metadata_file_missing"]
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ["sentinel2_metadata_invalid_json"]
    if not isinstance(metadata, dict) or metadata.get("sample_id") != row.get("sample_id"):
        return ["sentinel2_metadata_sample_id_mismatch"]
    quality = metadata.get("reflectance_quality_control")
    if not isinstance(quality, dict) or quality.get("status") != "passed":
        errors.append("sentinel2_reflectance_quality_not_passed")
        return errors
    bounds = quality.get("reflectance_bounds")
    if not isinstance(bounds, list) or len(bounds) != 2:
        errors.append("sentinel2_quality_reflectance_bounds_missing")
        return errors
    try:
        lower, upper = float(bounds[0]), float(bounds[1])
        max_bad = float(quality["maximum_out_of_range_fraction_per_band"])
        min_valid = float(quality["minimum_valid_pixel_fraction_per_acquisition"])
    except (KeyError, TypeError, ValueError, OverflowError):
        errors.append("sentinel2_quality_thresholds_invalid")
        return errors
    if not all(math.isfinite(x) for x in (lower, upper, max_bad, min_valid)) or lower >= upper or not 0 <= max_bad <= 1 or not 0 < min_valid <= 1:
        errors.append("sentinel2_quality_thresholds_invalid")
        return errors
    scenes = metadata.get("scenes")
    reports = quality.get("scene_reports")
    if not isinstance(scenes, list) or not scenes or not isinstance(reports, list) or len(scenes) != len(reports):
        errors.append("sentinel2_quality_scene_count_mismatch")
        return errors
    spatial = metadata.get("spatial_design")
    if not isinstance(spatial, dict) or spatial.get("target_and_context_are_distinct") is not True:
        errors.append("sentinel2_target_context_geometry_missing")
    else:
        target, context = spatial.get("target_footprint"), spatial.get("context_window")
        try:
            if not isinstance(target, dict) or not isinstance(context, dict):
                raise ValueError
            target_w, target_h = float(target["target_width_m"]), float(target["target_height_m"])
            meters_per_unit = float(target["meters_per_projected_crs_unit"])
            bounds = [float(x) for x in target["pixel_bounds_relative_to_context"]]
            span = [float(x) for x in target["nominal_target_pixel_span"]]
            cw, ch = int(context["width_pixels"]), int(context["height_pixels"])
            shape = metadata.get("patch_shape_pixels")
            if target.get("geometry_type") != "axis_aligned_metric_rectangle_in_projected_crs": raise ValueError
            if context.get("role") != "surrounding spatial context; not the target footprint": raise ValueError
            if len(bounds) != 4 or len(span) != 2: raise ValueError
            if not all(math.isfinite(x) for x in [target_w, target_h, meters_per_unit] + bounds + span): raise ValueError
            if min(target_w, target_h, meters_per_unit, cw, ch, *span) <= 0: raise ValueError
            if bounds[0] < -1e-6 or bounds[1] < -1e-6 or bounds[2] > cw + 1e-6 or bounds[3] > ch + 1e-6: raise ValueError
            if abs(bounds[2] - bounds[0] - span[0]) > 1e-6 or abs(bounds[3] - bounds[1] - span[1]) > 1e-6: raise ValueError
            if not isinstance(shape, list) or len(shape) != 2 or int(shape[1]) != cw or int(shape[0]) != ch: raise ValueError
            corners = target.get("corner_pixel_coordinates_relative_to_context")
            native_size = context.get("native_pixel_size_crs_units")
            if not isinstance(corners, list) or len(corners) != 4: raise ValueError
            if any(not isinstance(point, list) or len(point) != 2 for point in corners): raise ValueError
            corner_values = [float(value) for point in corners for value in point]
            if not all(math.isfinite(value) for value in corner_values): raise ValueError
            if not isinstance(native_size, list) or len(native_size) != 2: raise ValueError
            native_values = [float(value) for value in native_size]
            if not all(math.isfinite(value) and value > 0 for value in native_values): raise ValueError
            calculated_bounds = [min(point[0] for point in corners), min(point[1] for point in corners),
                                 max(point[0] for point in corners), max(point[1] for point in corners)]
            if any(abs(a-b) > 1e-6 for a,b in zip(bounds, calculated_bounds)): raise ValueError
            if abs(span[0] - target_w / (meters_per_unit * native_values[0])) > 1e-4: raise ValueError
            if abs(span[1] - target_h / (meters_per_unit * native_values[1])) > 1e-4: raise ValueError
            asset_candidate = Path(row.get("asset_path", ""))
            if not asset_candidate.is_absolute():
                asset_candidate = base_dir / asset_candidate
            asset_path = asset_candidate.resolve()
            asset_path.relative_to(base_dir.resolve())
            with np.load(asset_path, allow_pickle=False) as sample_asset:
                actual_counts = count_valid_pixels_inside_target(
                    sample_asset["valid_mask"], corners
                )
            if len(actual_counts) != len(scenes):
                errors.append("sentinel2_target_pixel_count_provenance_mismatch")
            errors.extend(check_target_pixel_provenance(actual_counts, metadata))
        except (KeyError, TypeError, ValueError, OverflowError, OSError, EOFError, zipfile.BadZipFile):
            errors.append("sentinel2_target_context_geometry_invalid")
    expected_bands = ("B02", "B03", "B04", "B08")
    for index, (scene, report) in enumerate(zip(scenes, reports)):
        if not isinstance(scene, dict) or not isinstance(report, dict):
            errors.append("sentinel2_quality_scene_record_invalid")
            continue
        calibration = scene.get("reflectance_calibration_by_band")
        if not isinstance(calibration, dict):
            errors.append("sentinel2_band_calibration_missing")
        else:
            for band in expected_bands:
                item = calibration.get(band)
                if not isinstance(item, dict):
                    errors.append("sentinel2_calibration_missing_" + band)
                    continue
                for field in ("scale", "offset"):
                    try:
                        value = float(item[field])
                    except (KeyError, TypeError, ValueError, OverflowError):
                        errors.append("sentinel2_calibration_invalid_" + band + "_" + field)
                        continue
                    if not math.isfinite(value):
                        errors.append("sentinel2_calibration_non_finite_" + band + "_" + field)
                    elif (field == "scale" and not 0 < value <= 1) or (field == "offset" and not -1 <= value <= 1):
                        errors.append("sentinel2_calibration_outside_plausible_range_" + band + "_" + field)
                allowed_sources = {
                    "scale_source": {
                        "stac_raster_bands",
                        "product_metadata_boa_quantification",
                        "explicit_config_fallback",
                    },
                    "offset_source": {
                        "stac_raster_bands",
                        "product_metadata_boa_add_offset",
                        "explicit_config_fallback",
                    },
                }
                for source_key, allowed in allowed_sources.items():
                    if item.get(source_key) not in allowed:
                        errors.append("sentinel2_calibration_provenance_missing_" + band)
        try:
            valid_fraction = float(report["valid_pixel_fraction_of_patch"])
        except (KeyError, TypeError, ValueError, OverflowError):
            errors.append("sentinel2_valid_pixel_fraction_missing")
            continue
        if not math.isfinite(valid_fraction) or not min_valid <= valid_fraction <= 1:
            errors.append("sentinel2_valid_pixel_fraction_outside_accepted_range")
        band_stats = report.get("bands")
        if not isinstance(band_stats, dict):
            errors.append("sentinel2_band_quality_statistics_missing")
            continue
        for band in expected_bands:
            stats = band_stats.get(band)
            if not isinstance(stats, dict) or not isinstance(stats.get("percentiles"), dict):
                errors.append("sentinel2_quality_percentiles_missing_" + band)
                continue
            try:
                values = [float(stats["percentiles"][key]) for key in ("p02", "p50", "p98")]
                minimum, maximum = float(stats["minimum"]), float(stats["maximum"])
                bad_fraction = float(stats["out_of_range_fraction_of_pre_quality_valid_pixels"])
            except (KeyError, TypeError, ValueError, OverflowError):
                errors.append("sentinel2_quality_statistics_invalid_" + band)
                continue
            if not all(math.isfinite(x) for x in values + [minimum, maximum, bad_fraction]):
                errors.append("sentinel2_quality_statistics_non_finite_" + band)
            elif minimum > values[0] or values[0] > values[1] or values[1] > values[2] or values[2] > maximum or minimum < lower or maximum > upper or bad_fraction > max_bad:
                errors.append("sentinel2_quality_statistics_outside_accepted_range_" + band)
    row_quality = row.get("quality")
    if not isinstance(row_quality, dict) or row_quality.get("reflectance_quality_status") != "passed":
        errors.append("sentinel2_manifest_quality_status_missing_or_failed")
    elif not isinstance(row_quality.get("valid_pixel_fraction"), (int, float)) or not math.isfinite(row_quality["valid_pixel_fraction"]) or row_quality["valid_pixel_fraction"] < min_valid:
        errors.append("sentinel2_manifest_valid_pixel_fraction_invalid")
    return errors


def validate_record(row, base_dir):
    errors = []
    if not isinstance(row, dict):
        return ["record_not_object"]
    for key in ("sample_id", "split_group", "modality", "acquisition_date", "asset_path", "source"):
        if not isinstance(row.get(key), str) or not row[key].strip():
            errors.append("missing_or_invalid_" + key)
    if row.get("modality") not in MODALITIES:
        errors.append("unsupported_modality")
    try:
        dt.date.fromisoformat(row.get("acquisition_date", ""))
    except (TypeError, ValueError):
        errors.append("invalid_acquisition_date")
    source = row.get("source")
    if isinstance(source, str) and source:
        parsed = urlparse(source)
        if parsed.scheme not in {"https", "http"} and not source.startswith(("NASA:", "ESA:", "ASF:", "USGS:", "LOCAL:")):
            errors.append("source_must_be_url_or_declared_provider")
    label = row.get("label", {})
    if not isinstance(label, dict):
        errors.append("label_must_be_object")
        label = {}
    kind = label.get("type", "none")
    if kind not in LABEL_TYPES:
        errors.append("invalid_label_type")
    if kind in {"independent_observation", "expert_annotation", "synthetic"} and not str(label.get("provenance", "")).strip():
        errors.append("label_provenance_required")
    if kind == "synthetic" and label.get("real_world_ground_truth") is True:
        errors.append("synthetic_data_cannot_claim_real_world_ground_truth")
    if kind == "independent_observation" and label.get("independent_validation") is not True:
        errors.append("independent_label_requires_independent_validation_flag")
    if row.get("split") is not None and row["split"] not in SPLITS:
        errors.append("invalid_split")
    if row.get("asset_path"):
        asset = Path(row["asset_path"])
        if not asset.is_absolute():
            asset = base_dir / asset
        if not asset.exists():
            errors.append("asset_file_missing")
    if row.get("modality") == "sentinel2":
        errors.extend(validate_sentinel2_metadata(row, base_dir))
    quality = row.get("quality")
    if quality is not None:
        if not isinstance(quality, dict):
            errors.append("quality_must_be_object")
        else:
            for key, value in quality.items():
                if isinstance(value, (int, float)) and not math.isfinite(value):
                    errors.append("non_finite_quality_" + key)
    return errors


def validate_manifest(path):
    path = Path(path)
    if not path.exists():
        return {"status": "manifest_missing", "record_count": 0, "issues": [{"line": 0, "errors": ["manifest_file_missing"]}]}
    records, issues, split_records = [], [], []
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        try:
            row = json.loads(raw)
        except json.JSONDecodeError as exc:
            issues.append({"line": number, "errors": ["invalid_json:" + exc.msg]})
            continue
        if isinstance(row, dict) and isinstance(row.get("split_group"), str) and row["split_group"].strip() and row.get("split") in SPLITS:
            split_records.append(row)
        errors = validate_record(row, path.parent)
        if errors:
            issues.append({"line": number, "errors": errors})
        else:
            records.append(row)
    # Leakage is a manifest-level integrity issue and must still be detected
    # when a row has an unrelated asset/metadata validation failure.
    groups = {}
    for row in split_records:
        if row.get("split"):
            groups.setdefault(row["split_group"], set()).add(row["split"])
    for group, splits in groups.items():
        if len(splits) > 1:
            issues.append({"line": 0, "errors": ["group_leakage:" + group]})
    kinds = sorted(LABEL_TYPES)
    return {"status": "valid" if not issues else "invalid", "record_count": len(records),
            "independent_group_count": len({r["split_group"] for r in records}),
            "label_type_counts": {k: sum(r.get("label", {}).get("type", "none") == k for r in records) for k in kinds},
            "issues": issues}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--manifest", required=True)
    p.add_argument("--output", default="learning-dataset-validation.json")
    a = p.parse_args()
    result = validate_manifest(a.manifest)
    Path(a.output).write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "record_count": result["record_count"], "issue_count": len(result["issues"])}))
    return 0 if result["status"] == "valid" else 2


if __name__ == "__main__":
    raise SystemExit(main())
