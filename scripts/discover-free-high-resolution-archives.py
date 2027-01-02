#!/usr/bin/env python3
"""Metadata-only discovery of free high-resolution SkyFi archive scenes.

This script searches only SkyFi's open-data catalogue (openData=true). It never
places orders, initiates tasking, downloads imagery, or logs private AOI geometry.
"""
import argparse
import json
import math
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

import requests

API_ROOT = "https://app.skyfi.com/platform-api"
MAX_PAGES = 10
MAX_RESULTS_PER_PAGE = 100
TARGET_MAX_GSD_M = 1.5
CONTEXT_SIZE_M = 1000.0
REGION_SIZE_M = 100000.0
WIDE_FROM_DATE = "2015-01-01T00:00:00+00:00"
DIAGNOSTIC_MAX_PAGES = 3


def finite_positive(value, key):
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(key + "_must_be_numeric") from None
    if not math.isfinite(number) or number <= 0:
        raise ValueError(key + "_must_be_finite_positive")
    return number


def target_polygon_wkt(center, width_m, height_m):
    if not isinstance(center, dict):
        raise ValueError("center_wgs84_must_be_object")
    try:
        lat = float(center.get("latitude"))
        lon = float(center.get("longitude"))
    except (TypeError, ValueError, OverflowError):
        raise ValueError("center_coordinates_must_be_numeric") from None
    if not math.isfinite(lat) or not math.isfinite(lon) or not -89.9 <= lat <= 89.9 or not -180 <= lon <= 180:
        raise ValueError("center_outside_supported_wgs84_bounds")
    half_h = height_m / 2
    half_w = width_m / 2
    dlat = half_h / 111320.0
    dlon = half_w / (111320.0 * math.cos(math.radians(lat)))
    west, east = lon - dlon, lon + dlon
    south, north = lat - dlat, lat + dlat
    if west < -180 or east > 180 or south < -90 or north > 90:
        raise ValueError("target_polygon_crosses_wgs84_boundary")
    return (
        f"POLYGON (({west:.10f} {south:.10f}, {east:.10f} {south:.10f}, "
        f"{east:.10f} {north:.10f}, {west:.10f} {north:.10f}, "
        f"{west:.10f} {south:.10f}))"
    )


def iso_utc_day(value, default_today=False):
    if value in (None, "", "today") and default_today:
        value = date.today().isoformat()
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError("site_date_must_be_iso_calendar_date") from None
    return parsed.isoformat() + "T00:00:00+00:00"


def load_targets(raw):
    if not raw:
        raise ValueError("SATELLITE_AOI_CONFIG_JSON_secret_missing")
    try:
        config = json.loads(raw)
    except json.JSONDecodeError:
        raise ValueError("SATELLITE_AOI_CONFIG_JSON_invalid") from None
    sites = config.get("sites")
    if not isinstance(sites, list) or not sites:
        raise ValueError("sites_missing_or_invalid")
    targets = []
    for site_index, site in enumerate(sites):
        if not isinstance(site, dict):
            raise ValueError("site_entry_invalid")
        width = finite_positive(site.get("target_width_m", config.get("target_width_m", 10)), "target_width_m")
        height = finite_positive(site.get("target_height_m", config.get("target_height_m", 10)), "target_height_m")
        if width > 10 or height > 10:
            raise ValueError("target_dimensions_must_remain_at_most_10m")
        centers = site.get("patch_centers") or [site.get("center_wgs84")]
        if not isinstance(centers, list) or not centers:
            raise ValueError("site_centers_missing")
        start = iso_utc_day(site.get("start_date", config.get("start_date")))
        end = iso_utc_day(site.get("end_date", config.get("end_date", "today")), default_today=True)
        if start > end:
            raise ValueError("site_start_date_after_end_date")
        for center_index, center in enumerate(centers):
            targets.append({
                "site_index": site_index,
                "center_index": center_index,
                "wkt": target_polygon_wkt(center, width, height),
                "context_wkt": target_polygon_wkt(center, CONTEXT_SIZE_M, CONTEXT_SIZE_M),
                "region_wkt": target_polygon_wkt(center, REGION_SIZE_M, REGION_SIZE_M),
                "from_date": start,
                "to_date": end,
                "target_width_m": width,
                "target_height_m": height,
            })
    return targets


def extract_archives(payload):
    if isinstance(payload, list):
        return payload, None
    if not isinstance(payload, dict):
        raise ValueError("skyfi_response_invalid")
    archives = payload.get("archives")
    if archives is None:
        archives = payload.get("items", [])
    if not isinstance(archives, list):
        raise ValueError("skyfi_archive_list_invalid")
    return archives, payload.get("nextPage") or payload.get("next_page")


def build_search_body(target, *, open_data=True, overlap=True, wkt=None, providers=("SATELLOGIC",), wide_dates=False):
    body = {
        "aoi": wkt or target["wkt"],
        "fromDate": WIDE_FROM_DATE if wide_dates else target["from_date"],
        "toDate": target["to_date"],
        "productTypes": ["DAY", "MULTISPECTRAL"],
        "maxCloudCoveragePercent": 100,
        "maxOffNadirAngle": 45,
        "pageSize": MAX_RESULTS_PER_PAGE,
    }
    if providers:
        body["providers"] = list(providers)
    if open_data:
        body["openData"] = True
    if overlap:
        body["minOverlapRatio"] = 0.95
    return body


def fetch_archives(session, api_key, body, max_pages=MAX_PAGES):
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "X-Skyfi-Api-Key": api_key,
    }
    url = API_ROOT + "/archives"
    all_items = []
    next_page = None
    for page_number in range(max_pages):
        response = session.post(url, headers=headers, json=body, timeout=(10, 45)) if page_number == 0 else session.get(
            API_ROOT + "/archives?" + urlencode({"page": next_page}), headers=headers, timeout=(10, 45)
        )
        if response.status_code == 401:
            raise RuntimeError("skyfi_authentication_failed")
        if response.status_code == 429:
            raise RuntimeError("skyfi_rate_limit_exceeded")
        if response.status_code != 200:
            raise RuntimeError("skyfi_http_" + str(response.status_code))
        try:
            payload = response.json()
            items, next_page = extract_archives(payload)
        except (ValueError, json.JSONDecodeError):
            raise RuntimeError("skyfi_response_parse_failed") from None
        all_items.extend(items)
        if not next_page:
            break
    return all_items


def search_one_target(session, api_key, target, max_pages=MAX_PAGES):
    all_items = fetch_archives(session, api_key, build_search_body(target), max_pages)
    # Keep only provider-confirmed free products and sufficiently fine GSD.
    qualified = []
    for item in all_items:
        if not isinstance(item, dict):
            continue
        try:
            gsd = float(item.get("gsd"))
            price = float(item.get("priceForOneSquareKm"))
        except (TypeError, ValueError, OverflowError):
            continue
        if (
            item.get("provider") == "SATELLOGIC"
            # The request already filters openData=true server-side; some
            # responses omit the field, so only an explicit False rejects.
            and item.get("openData") is not False
            and price == 0
            and math.isfinite(gsd)
            and 0 < gsd <= TARGET_MAX_GSD_M
        ):
            qualified.append({
                "archive_id": item.get("archiveId"),
                "identifier": item.get("identifier"),
                "provider": item.get("provider"),
                "constellation": item.get("constellation"),
                "product_type": item.get("productType"),
                "capture_timestamp": item.get("captureTimestamp"),
                "gsd_m_reported_by_catalogue": gsd,
                "cloud_coverage_percent": item.get("cloudCoveragePercent"),
                "off_nadir_angle_deg": item.get("offNadirAngle"),
                "overlap_ratio": item.get("overlapRatio"),
                "overlap_sqkm": item.get("overlapSqkm"),
                "open_data": item.get("openData"),
                "price_per_sqkm": price,
            })
    return qualified, len(all_items)


def summarise_items(items):
    """Counts and schema only: no identifiers, footprints or coordinates."""
    dicts = [i for i in items if isinstance(i, dict)]
    keys = sorted({k for i in dicts[:10] for k in i})
    prices, gsds = [], []
    for i in dicts:
        for value, bucket in ((i.get("priceForOneSquareKm"), prices), (i.get("gsd"), gsds)):
            try:
                number = float(value)
            except (TypeError, ValueError, OverflowError):
                continue
            if math.isfinite(number):
                bucket.append(number)
    providers = {}
    for i in dicts:
        name = str(i.get("provider"))
        providers[name] = providers.get(name, 0) + 1
    return {
        "item_count": len(items),
        "item_field_names": keys,
        "provider_counts": providers,
        "open_data_values": sorted({str(i.get("openData")) for i in dicts}),
        "free_item_count": sum(1 for p in prices if p == 0),
        "min_price_per_sqkm": min(prices) if prices else None,
        "min_gsd_m": min(gsds) if gsds else None,
    }


def diagnose_target(session, api_key, target, max_pages=DIAGNOSTIC_MAX_PAGES):
    probes = {
        "baseline_as_production": build_search_body(target),
        "target_no_overlap_filter": build_search_body(target, overlap=False),
        "target_no_open_data_filter": build_search_body(target, open_data=False, overlap=False),
        "context_1km_open_data": build_search_body(target, overlap=False, wkt=target["context_wkt"]),
        "context_1km_all_satellogic": build_search_body(
            target, open_data=False, overlap=False, wkt=target["context_wkt"]
        ),
        "context_1km_wide_dates": build_search_body(
            target, open_data=False, overlap=False, wkt=target["context_wkt"], wide_dates=True
        ),
        "region_100km_satellogic_wide_dates": build_search_body(
            target, open_data=False, overlap=False, wkt=target["region_wkt"], wide_dates=True
        ),
        "region_100km_any_provider_wide_dates": build_search_body(
            target, open_data=False, overlap=False, wkt=target["region_wkt"], providers=None, wide_dates=True
        ),
    }
    report = {}
    for name, body in probes.items():
        try:
            report[name] = summarise_items(fetch_archives(session, api_key, body, max_pages))
        except RuntimeError as exc:
            code = str(exc)
            ok = code.startswith("skyfi_")
            report[name] = {"error_code": code if ok else "probe_failed"}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="data/high-resolution/free-archive-discovery.json")
    parser.add_argument("--max-pages", type=int, default=MAX_PAGES)
    parser.add_argument(
        "--diagnose", action="store_true",
        help="Run metadata-only probe searches that explain a zero-result catalogue; no coordinates are logged.",
    )
    args = parser.parse_args()
    api_key = os.environ.get("SKYFI_API_KEY", "").strip()
    if not api_key:
        print(json.dumps({"status": "blocked", "error_code": "SKYFI_API_KEY_secret_missing"}))
        return 2
    if not 1 <= args.max_pages <= MAX_PAGES:
        print(json.dumps({"status": "blocked", "error_code": "max_pages_out_of_range"}))
        return 2
    try:
        targets = load_targets(os.environ.get("SATELLITE_AOI_CONFIG_JSON", ""))
        session = requests.Session()
        if args.diagnose:
            diagnosis = {
                "schema_version": "1.0",
                "status": "diagnosis_completed",
                "search_only_no_orders": True,
                "probes_per_target": [diagnose_target(session, api_key, t) for t in targets],
                "interpretation": [
                    "baseline 0 but no_overlap_filter > 0: minOverlapRatio is the cause.",
                    "target probes 0 but context_1km > 0: scenes exist nearby; the 10 m target footprint is not covered.",
                    "context_1km_all_satellogic 0: no Satellogic archive scene near the site at all.",
                    "free_item_count > 0 only in *_no_open_data_filter probes: the free sample is not exposed via openData.",
                    "context_1km_wide_dates > 0 but context_1km_all_satellogic = 0: the configured date window is too narrow.",
                    "region_100km_satellogic_wide_dates = 0 but region_100km_any_provider_wide_dates > 0: key works; no Satellogic coverage in the region.",
                    "all region probes 0: key/plan/AOI problem, not coverage.",
                    "item_field_names lacks openData: the openData filter must not be required on results.",
                ],
            }
            out = Path(args.output)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(diagnosis, indent=2, sort_keys=True), encoding="utf-8")
            print(json.dumps({
                "status": "diagnosis_completed", "target_count": len(targets),
                "report_path": str(out), "coordinates_written_to_log": False,
                "orders_placed": 0, "downloads_started": 0,
                # Counts and field names only (see summarise_items); safe for logs.
                "probes_per_target": diagnosis["probes_per_target"],
            }, sort_keys=True))
            return 0
        results = []
        total_catalogue_items = 0
        for target in targets:
            matches, found_count = search_one_target(session, api_key, target, args.max_pages)
            total_catalogue_items += found_count
            results.append({
                "site_index": target["site_index"],
                "center_index": target["center_index"],
                "search_result_count": found_count,
                "free_suitable_candidates": matches,
            })
        report = {
            "schema_version": "1.0",
            "status": "completed",
            "source": "SkyFi API archive search; openData=true; provider=SATELLOGIC",
            "search_only_no_orders": True,
            "target_count": len(targets),
            "catalogue_item_count": total_catalogue_items,
            "free_suitable_candidate_count": sum(len(x["free_suitable_candidates"]) for x in results),
            "native_gsd_filter_m_max": TARGET_MAX_GSD_M,
            "results": results,
            "limitations": [
                "No image was ordered or downloaded.",
                "Open-data catalogue results may not include the separately announced 50-scene sample entitlement.",
                "Reported GSD is not geolocation accuracy; product-specific registration must be checked.",
                "No scene is training-eligible until native-grid pixel, QA, calibration, licence and geolocation gates pass."
            ],
        }
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
        print(json.dumps({
            "status": "completed",
            "target_count": len(targets),
            "catalogue_item_count": total_catalogue_items,
            "free_suitable_candidate_count": report["free_suitable_candidate_count"],
            "report_path": str(output),
            "coordinates_written_to_log": False,
            "orders_placed": 0,
            "downloads_started": 0,
        }, sort_keys=True))
        return 0
    except (ValueError, RuntimeError, requests.RequestException) as exc:
        message = str(exc)
        allowed = {
            "SATELLITE_AOI_CONFIG_JSON_secret_missing",
            "SATELLITE_AOI_CONFIG_JSON_invalid",
            "sites_missing_or_invalid",
            "site_entry_invalid",
            "site_centers_missing",
            "site_start_date_after_end_date",
            "center_wgs84_must_be_object",
            "center_coordinates_must_be_numeric",
            "center_outside_supported_wgs84_bounds",
            "target_polygon_crosses_wgs84_boundary",
            "target_dimensions_must_remain_at_most_10m",
            "site_date_must_be_iso_calendar_date",
            "target_width_m_must_be_numeric",
            "target_height_m_must_be_numeric",
            "target_width_m_must_be_finite_positive",
            "target_height_m_must_be_finite_positive",
            "skyfi_authentication_failed",
            "skyfi_rate_limit_exceeded",
            "skyfi_response_invalid",
            "skyfi_archive_list_invalid",
            "skyfi_response_parse_failed",
        }
        safe_code = message if message in allowed or message.startswith("skyfi_http_") else "free_archive_discovery_failed"
        print(json.dumps({
            "status": "failed",
            "error_code": safe_code,
            "coordinates_written_to_log": False,
            "api_key_written_to_log": False,
            "orders_placed": 0,
            "downloads_started": 0,
        }), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
