#!/usr/bin/env python3
"""Run bounded Sentinel-2 discovery and COG ingestion for independent AOIs and patch centers.

The JSON configuration is read from SATELLITE_AOI_CONFIG_JSON, allowing GitHub Actions
to receive AOIs through a repository secret rather than committing coordinates to Git.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import os
import re
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


DISCOVERY = load_module("sentinel2_discovery", "discover-sentinel2-scenes.py")
INGESTION = load_module("sentinel2_ingestion", "ingest-sentinel2-cog-windows.py")
EVIDENCE_TIER = load_module("evidence_tier", "evidence_tier.py")
GROUP_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SENTINEL2_NATIVE_10M_PIXEL_SIZE_M = 10.0
MINIMUM_VALID_NATIVE_PIXELS_INSIDE_TARGET = 9


def safe_discovery_error_code(exc):
    """Expose bounded diagnostics without leaking request URLs or private configuration."""
    requests_json_error = getattr(DISCOVERY.requests.exceptions, "JSONDecodeError", ())
    json_error_types = tuple(t for t in (json.JSONDecodeError, requests_json_error) if isinstance(t, type))
    if isinstance(exc, json_error_types):
        return "catalogue_json_response_invalid"
    if isinstance(exc, DISCOVERY.requests.RequestException):
        return "catalogue_request_error"
    if isinstance(exc, ValueError):
        message = str(exc)
        allowed = {
            "stac_redirects_are_not_followed",
            "stac_response_missing_feature_collection",
            "unsupported_stac_pagination_method",
            "invalid_stac_pagination_port",
            "stac_pagination_link_must_use_official_https_host",
            "bbox_must_be_[west,south,east,north]",
            "bbox_coordinates_must_be_finite",
            "invalid_wgs84_bbox",
            "start_date_must_not_follow_end_date",
            "max_cloud_cover_percent_must_be_between_0_and_100",
            "max_items_must_be_between_1_and_2000",
            "minimum_scenes_per_tile_must_be_between_1_and_50",
        }
        return message if message in allowed else "catalogue_validation_error"
    return "catalogue_unexpected_error"


def parse_config(raw):
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("SATELLITE_AOI_CONFIG_JSON_secret_missing")
    config = json.loads(raw)
    # Precedence: site value > config (secret) value > MINIMUM_EVIDENCE_TIER env > "A".
    config.setdefault("minimum_evidence_tier", (os.environ.get("MINIMUM_EVIDENCE_TIER") or "A").strip())
    sites = config.get("sites")
    if not isinstance(sites, list) or not 1 <= len(sites) <= 12:
        raise ValueError("sites_must_contain_1_to_12_independent_aois")
    groups = []
    total_patches = 0
    for site in sites:
        if not isinstance(site, dict):
            raise ValueError("every_site_must_be_an_object")
        group = site.get("split_group")
        if not isinstance(group, str) or not GROUP_ID.fullmatch(group):
            raise ValueError("every_site_requires_safe_split_group_id")
        groups.append(group)

        # Validate temporal bounds during preflight, before any network or database work.
        start_value = site.get("start_date")
        end_value = site.get("end_date", "today")
        if not isinstance(start_value, str) or not start_value.strip():
            raise ValueError("every_site_requires_start_date")
        if not isinstance(end_value, str) or not end_value.strip():
            raise ValueError("site_end_date_must_be_iso_date_or_today")
        try:
            start_day = date.fromisoformat(start_value)
            end_day = date.today() if end_value == "today" else date.fromisoformat(end_value)
        except ValueError:
            raise ValueError("site_dates_must_be_iso_8601_calendar_dates")
        if start_day > end_day:
            raise ValueError("site_start_date_after_end_date")

        bbox = site.get("bbox")
        if not isinstance(bbox, list) or len(bbox) != 4:
            raise ValueError("bbox_must_be_west_south_east_north")
        try:
            west, south, east, north = (float(value) for value in bbox)
        except (TypeError, ValueError):
            raise ValueError("bbox_coordinates_must_be_numeric")
        if not all(math.isfinite(value) for value in (west, south, east, north)):
            raise ValueError("bbox_coordinates_must_be_finite")
        if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
            raise ValueError("bbox_must_be_ordered_and_within_wgs84_bounds")

        try:
            patch_width = int(site.get("patch_width_pixels", 32))
            patch_height = int(site.get("patch_height_pixels", 32))
        except (TypeError, ValueError, OverflowError):
            raise ValueError("patch_dimensions_must_be_integers")
        if not 2 <= patch_width <= 256 or not 2 <= patch_height <= 256:
            raise ValueError("patch_dimensions_must_be_2_to_256_pixels")
        target_dimensions = {}
        for target_key in ("target_width_m", "target_height_m"):
            try:
                target_value = float(site.get(target_key, config.get(target_key, 10.0)))
            except (TypeError, ValueError, OverflowError):
                raise ValueError(target_key + "_must_be_numeric")
            if not math.isfinite(target_value) or not 1.0 <= target_value <= 1000.0:
                raise ValueError(target_key + "_must_be_between_1_and_1000")
            target_dimensions[target_key] = target_value
        # Optimistic upper bound on native 10 m pixel centres that can fit inside
        # an axis-aligned target. If even this upper bound is below nine, fail
        # before catalogue calls/downloads; the exact grid-aligned polygon gate
        # remains authoritative during ingestion.
        max_possible_native_centres = (
            math.ceil(target_dimensions["target_width_m"] / SENTINEL2_NATIVE_10M_PIXEL_SIZE_M)
            * math.ceil(target_dimensions["target_height_m"] / SENTINEL2_NATIVE_10M_PIXEL_SIZE_M)
        )
        minimum_tier = str(site.get("minimum_evidence_tier", config.get("minimum_evidence_tier", "A")))
        required_centres = EVIDENCE_TIER.minimum_pixels_for_tier(minimum_tier)
        if max_possible_native_centres < required_centres:
            raise ValueError(
                "target_footprint_cannot_contain_%d_native_sentinel2_pixels" % required_centres)

        centers = site.get("patch_centers")
        if centers is None:
            centers = [site.get("center_wgs84")]
        if not isinstance(centers, list) or not 1 <= len(centers) <= 8:
            raise ValueError("each_site_requires_1_to_8_patch_centers")
        seen_centers = set()
        for center in centers:
            if not isinstance(center, dict):
                raise ValueError("patch_center_must_be_object")
            try:
                lat, lon = float(center["latitude"]), float(center["longitude"])
            except (KeyError, TypeError, ValueError):
                raise ValueError("patch_center_requires_latitude_and_longitude")
            if not math.isfinite(lat) or not math.isfinite(lon) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError("patch_center_outside_wgs84_bounds")
            if not (south <= lat <= north and west <= lon <= east):
                raise ValueError("patch_center_outside_site_bbox")
            coordinate_key = (lat, lon)
            if coordinate_key in seen_centers:
                raise ValueError("duplicate_patch_centers_within_site")
            seen_centers.add(coordinate_key)
        total_patches += len(centers)
    if len(groups) != len(set(groups)):
        raise ValueError("split_group_ids_must_be_unique_across_independent_aois")
    if total_patches > 48:
        raise ValueError("total_patch_count_exceeds_48")
    max_scenes = int(config.get("max_scenes_per_site", 6))
    min_scenes = int(config.get("minimum_scenes", 3))
    max_cloud = float(config.get("max_cloud_cover_percent", 25))
    max_items = int(config.get("max_items_per_site", 100))
    if not 3 <= min_scenes <= max_scenes <= 12:
        raise ValueError("scene_limits_must_satisfy_3_le_min_le_max_le_12")
    if not 0 <= max_cloud <= 100:
        raise ValueError("invalid_cloud_cover_limit")
    if not 1 <= max_items <= 2000:
        raise ValueError("max_items_per_site_must_be_1_to_2000")
    for key, default in (("reflectance_min_value", -0.2), ("reflectance_max_value", 1.6),
                         ("max_out_of_range_fraction", 0.05), ("minimum_valid_pixel_fraction", 0.25)):
        try:
            value = float(config.get(key, default))
        except (TypeError, ValueError, OverflowError):
            raise ValueError("quality_" + key + "_must_be_numeric")
        if not math.isfinite(value):
            raise ValueError("quality_" + key + "_must_be_finite")
        config[key] = value
    if config["reflectance_min_value"] >= config["reflectance_max_value"]:
        raise ValueError("quality_reflectance_bounds_invalid")
    for key in ("max_out_of_range_fraction", "minimum_valid_pixel_fraction"):
        if not 0 <= config[key] <= 1:
            raise ValueError("quality_" + key + "_must_be_0_to_1")
        if key == "minimum_valid_pixel_fraction" and config[key] == 0:
            raise ValueError("quality_minimum_valid_pixel_fraction_must_be_positive")
    for key in ("reflectance_scale_factor", "reflectance_offset"):
        if key in config:
            try:
                value = float(config[key])
            except (TypeError, ValueError, OverflowError):
                raise ValueError(key + "_must_be_numeric")
            valid = math.isfinite(value) and (0.0 < value <= 1.0 if key == "reflectance_scale_factor" else -1.0 <= value <= 1.0)
            if not valid:
                raise ValueError(key + "_outside_plausible_range")
    return config, max_scenes, min_scenes, max_cloud, max_items


def effective_date(value):
    if value == "today":
        return datetime.now(timezone.utc).date().isoformat()
    return date.fromisoformat(value).isoformat()


def run_intake(raw_config, output_dir):
    config, max_scenes, min_scenes, max_cloud, max_items = parse_config(raw_config)
    output = Path(output_dir).resolve()
    output.mkdir(parents=True, exist_ok=True)
    intake_dir = output / "intake"
    intake_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for site_index, site in enumerate(config["sites"], start=1):
        group = site["split_group"]
        group_hash = hashlib.sha256(group.encode("utf-8")).hexdigest()[:12]
        start = date.fromisoformat(site["start_date"]).isoformat()
        end = effective_date(site.get("end_date", "today"))
        centers = site.get("patch_centers") or [site.get("center_wgs84")]
        requested_patch_count = len(centers)
        if start > end:
            results.append({"site_index": site_index, "status": "skipped", "reason": "start_date_after_end_date",
                            "requested_patch_count": requested_patch_count, "sample_count": 0})
            continue
        discovery_config = {
            "bbox": site["bbox"], "start_date": start, "end_date": end,
            "max_cloud_cover_percent": max_cloud, "max_items": max_items,
            "minimum_scenes_per_tile": min_scenes,
        }
        candidate_path = intake_dir / (group_hash + "-sentinel2-candidates.json")
        with tempfile.TemporaryDirectory(prefix="satellite-intake-") as tmp:
            discovery_path = Path(tmp) / "discovery.json"
            discovery_path.write_text(json.dumps(discovery_config), encoding="utf-8")
            try:
                discovered = DISCOVERY.discover(discovery_path, candidate_path)
            except Exception as exc:
                results.append({"site_index": site_index, "status": "discovery_failed",
                                "error_type": type(exc).__name__,
                                "error_code": safe_discovery_error_code(exc),
                                "requested_patch_count": requested_patch_count, "sample_count": 0})
                continue
            scenes = discovered.get("scenes", [])
            if discovered.get("catalog_complete") is not True:
                results.append({
                    "site_index": site_index,
                    "status": "catalog_incomplete",
                    "scene_count": len(scenes),
                    "pagination_truncated": bool(discovered.get("pagination_truncated")),
                    "pagination_remaining": bool(discovered.get("pagination_remaining")),
                    "requested_item_limit_reached": bool(discovered.get("requested_item_limit_reached")),
                    "sample_count": 0,
                    "requested_patch_count": requested_patch_count,
                })
                continue
            if len(scenes) < min_scenes:
                results.append({"site_index": site_index, "status": "insufficient_scenes",
                                "scene_count": len(scenes), "minimum_required": min_scenes,
                                "requested_patch_count": requested_patch_count, "sample_count": 0})
                continue
            # Keep the newest bounded set; discovery output is chronological.
            discovered["scenes"] = scenes[-max_scenes:]
            discovered["selected_scene_count"] = len(discovered["scenes"])
            candidate_path.write_text(json.dumps(discovered, indent=2, ensure_ascii=False) + "\n",
                                      encoding="utf-8")
            sample_results = []
            for center_index, center in enumerate(centers):
                ingestion_config = {
                    "candidate_report": str(candidate_path),
                    "center_wgs84": center,
                    "patch_width_pixels": int(site.get("patch_width_pixels", 32)),
                    "patch_height_pixels": int(site.get("patch_height_pixels", 32)),
                    "target_width_m": float(site.get("target_width_m", config.get("target_width_m", 10.0))),
                    "target_height_m": float(site.get("target_height_m", config.get("target_height_m", 10.0))),
                    "split_group": group, "minimum_scenes": min_scenes,
                    "output_dir": str(output),
                    "minimum_evidence_tier": str(site.get(
                        "minimum_evidence_tier", config.get("minimum_evidence_tier", "A"))),
                }
                for calibration_key in ("reflectance_scale_factor", "reflectance_offset",
                                        "reflectance_min_value", "reflectance_max_value",
                                        "max_out_of_range_fraction", "minimum_valid_pixel_fraction"):
                    if calibration_key in config:
                        ingestion_config[calibration_key] = float(config[calibration_key])
                ingestion_path = Path(tmp) / ("ingestion-" + str(center_index) + ".json")
                ingestion_path.write_text(json.dumps(ingestion_config), encoding="utf-8")
                try:
                    ingested = INGESTION.ingest(ingestion_path)
                    sample_results.append({"status": ingested["status"],
                                           "scene_count": ingested.get("scene_count")})
                except Exception as exc:
                    sample_results.append({"status": "ingestion_failed",
                                           "error_type": type(exc).__name__,
                                           "error_code": INGESTION.safe_error_code(exc)})
            success_count = sum(x["status"] in {"sample_ingested", "already_ingested"} for x in sample_results)
            results.append({
                "site_index": site_index,
                "status": "complete" if success_count == len(sample_results) else ("partial" if success_count else "no_samples"),
                "sample_count": success_count,
                "requested_patch_count": len(centers),
                "samples": sample_results,
            })
    successful_groups = {x["site_index"] for x in results if x.get("sample_count", 0) > 0}
    successful_samples = sum(x.get("sample_count", 0) for x in results)
    report = {
        "schema_version": "1.1",
        "status": "complete" if successful_samples and all(x.get("status") == "complete" for x in results) else ("partial" if successful_samples else "not_ready"),
        "site_count": len(results),
        "successful_sample_count": successful_samples,
        "independent_group_count": len(successful_groups),
        "max_scenes_per_site": max_scenes,
        "minimum_scenes": min_scenes,
        "minimum_evidence_tier_default": config["minimum_evidence_tier"],
        "total_patch_count_requested": sum(x.get("requested_patch_count", 0) for x in results),
        "results": results,
        "coordinates_written_to_log": False,
        "scientific_scope": "Unlabelled satellite surface reflectance intake only; no underground detection or depth inference.",
    }
    report_path = output / "intake-run-report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def validate_config_only(raw_config):
    """Validate private JSON without discovery, downloads, or database access."""
    config, max_scenes, min_scenes, max_cloud, max_items = parse_config(raw_config)
    patch_count = sum(len(site.get("patch_centers") or [site.get("center_wgs84")])
                      for site in config["sites"])
    return {
        "status": "configuration_valid",
        "site_count": len(config["sites"]),
        "requested_patch_count": patch_count,
        "max_scenes_per_site": max_scenes,
        "minimum_scenes": min_scenes,
        "max_cloud_cover_percent": max_cloud,
        "max_items_per_site": max_items,
        "minimum_evidence_tier_default": config["minimum_evidence_tier"],
        "coordinates_written_to_log": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default="data/learning")
    parser.add_argument("--validate-only", action="store_true",
                        help="validate private AOI JSON without contacting the catalogue or downloading data")
    args = parser.parse_args()
    try:
        raw_config = os.environ.get("SATELLITE_AOI_CONFIG_JSON")
        if args.validate_only:
            print(json.dumps(validate_config_only(raw_config), ensure_ascii=False))
            return 0
        report = run_intake(raw_config, args.output_dir)
        print(json.dumps({k: report[k] for k in (
            "status", "site_count", "successful_sample_count", "independent_group_count",
            "total_patch_count_requested", "minimum_evidence_tier_default",
            "coordinates_written_to_log", "results"
        )}, ensure_ascii=False))
        return 0 if report["successful_sample_count"] else 2
    except json.JSONDecodeError as exc:
        # Report only parser location; never echo the secret or its contents.
        print(json.dumps({"status": "intake_not_run", "error_type": "JSONDecodeError",
                          "error_code": "invalid_json_syntax",
                          "json_line": exc.lineno, "json_column": exc.colno,
                          "coordinates_written_to_log": False}, ensure_ascii=False))
        return 2
    except Exception as exc:
        message = str(exc)
        safe_code = message if re.fullmatch(r"[a-z0-9_]{1,96}", message) else "configuration_or_intake_error"
        print(json.dumps({"status": "intake_not_run", "error_type": type(exc).__name__,
                          "error_code": safe_code,
                          "coordinates_written_to_log": False}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
