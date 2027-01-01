#!/usr/bin/env python3
"""Discover cloud-filtered Sentinel-2 L2A scenes through the public Planetary Computer STAC API.

This stage retrieves catalogue metadata only. It does not download imagery, sign asset URLs,
or infer underground features. Asset URLs are deliberately left unsigned and are not persisted
as access tokens.
"""
import argparse
import json
import math
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

import requests

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
STAC_HOST = "planetarycomputer.microsoft.com"
MAX_PAGINATION_PAGES = 25
COLLECTION = "sentinel-2-l2a"
REQUIRED_ASSETS = ("B02", "B03", "B04", "B08")


def load_config(path):
    config_path = Path(path).resolve()
    config = json.loads(config_path.read_text(encoding="utf-8"))
    bbox = config.get("bbox")
    if not isinstance(bbox, list) or len(bbox) != 4:
        raise ValueError("bbox_must_be_[west,south,east,north]")
    west, south, east, north = [float(v) for v in bbox]
    if not all(math.isfinite(v) for v in (west, south, east, north)):
        raise ValueError("bbox_coordinates_must_be_finite")
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("invalid_wgs84_bbox")
    start = date.fromisoformat(config["start_date"])
    end = date.fromisoformat(config["end_date"])
    if start > end:
        raise ValueError("start_date_must_not_follow_end_date")
    cloud = float(config.get("max_cloud_cover_percent", 30))
    if not math.isfinite(cloud) or not 0 <= cloud <= 100:
        raise ValueError("max_cloud_cover_percent_must_be_between_0_and_100")
    max_items = int(config.get("max_items", 100))
    if not 1 <= max_items <= 2000:
        raise ValueError("max_items_must_be_between_1_and_2000")
    minimum = int(config.get("minimum_scenes_per_tile", 3))
    if not 1 <= minimum <= 50:
        raise ValueError("minimum_scenes_per_tile_must_be_between_1_and_50")
    return config_path, {
        "bbox": [west, south, east, north],
        "datetime": start.isoformat() + "T00:00:00Z/" + end.isoformat() + "T23:59:59Z",
        "max_cloud_cover_percent": cloud,
        "max_items": max_items,
        "minimum_scenes_per_tile": minimum,
    }


def _request_page(session, method, href, body=None):
    if method == "POST":
        response = session.post(href, json=body, timeout=45, allow_redirects=False)
    else:
        response = session.get(href, timeout=45, allow_redirects=False)
    status_code = getattr(response, "status_code", None)
    if isinstance(status_code, int) and 300 <= status_code < 400:
        raise ValueError("stac_redirects_are_not_followed")
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("features"), list):
        raise ValueError("stac_response_missing_feature_collection")
    return payload


def _next_request(payload):
    for link in payload.get("links", []):
        if link.get("rel") == "next" and isinstance(link.get("href"), str):
            method = str(link.get("method", "GET")).upper()
            if method not in {"GET", "POST"}:
                raise ValueError("unsupported_stac_pagination_method")
            return method, link["href"], link.get("body") if method == "POST" else None
    return None


def validate_pagination_href(href):
    parsed = urlparse(href)
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("invalid_stac_pagination_port") from exc
    if (parsed.scheme != "https" or parsed.hostname != STAC_HOST
            or port not in (None, 443) or parsed.username or parsed.password):
        raise ValueError("stac_pagination_link_must_use_official_https_host")
    return href


def normalize_item(item):
    props = item.get("properties") or {}
    assets = item.get("assets") or {}
    missing = [key for key in REQUIRED_ASSETS if not isinstance(assets.get(key), dict)
               or not isinstance(assets[key].get("href"), str)]
    if missing:
        return None
    cloud = props.get("eo:cloud_cover")
    try:
        cloud = float(cloud)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(cloud) or not 0 <= cloud <= 100:
        return None
    tile = props.get("s2:mgrs_tile")
    acquired = props.get("datetime") or props.get("start_datetime")
    if not isinstance(tile, str) or not tile.strip() or not isinstance(acquired, str):
        return None
    try:
        acquisition_day = date.fromisoformat(acquired[:10])
    except ValueError:
        return None
    collection = item.get("collection")
    if collection not in {COLLECTION, None}:
        return None
    def asset_metadata(asset):
        raster_bands = asset.get("raster:bands")
        if not isinstance(raster_bands, list):
            return []
        allowed = ("scale", "offset", "nodata", "data_type", "unit")
        return [{key: band[key] for key in allowed if key in band}
                for band in raster_bands if isinstance(band, dict)]

    product_metadata = assets.get("product-metadata") or assets.get("product_metadata")
    if not isinstance(product_metadata, dict) or not isinstance(product_metadata.get("href"), str):
        product_metadata = None

    return {
        "item_id": item.get("id"),
        "collection": COLLECTION,
        "mgrs_tile": tile,
        "acquisition_datetime": acquired,
        "acquisition_date": acquisition_day.isoformat(),
        "cloud_cover_percent": cloud,
        "platform": props.get("platform"),
        "processing_baseline": props.get("s2:processing_baseline"),
        "assets": {key: {
            "href": assets[key]["href"],
            "type": assets[key].get("type"),
            "raster:bands": asset_metadata(assets[key]),
        } for key in REQUIRED_ASSETS + (("SCL",) if isinstance(assets.get("SCL"), dict) and isinstance(assets["SCL"].get("href"), str) else ())},
        "product_metadata": {"href": product_metadata["href"]} if product_metadata else None,
        "asset_urls_signed": False,
    }


def discover(config_path, output_path, session=None):
    config_path, cfg = load_config(config_path)
    session = session or requests.Session()
    body = {
        "collections": [COLLECTION],
        "bbox": cfg["bbox"],
        "datetime": cfg["datetime"],
        "limit": min(cfg["max_items"], 100),
        "query": {"eo:cloud_cover": {"lte": cfg["max_cloud_cover_percent"]}},
        "sortby": [{"field": "properties.datetime", "direction": "desc"}],
    }
    payload = _request_page(session, "POST", STAC_URL + "/search", body)
    raw_items = list(payload["features"])
    next_request = _next_request(payload)
    pages_read = 1
    while (next_request and len(raw_items) < cfg["max_items"]
           and pages_read < MAX_PAGINATION_PAGES):
        method, href, next_body = next_request
        validate_pagination_href(href)
        page = _request_page(session, method, href, next_body)
        raw_items.extend(page["features"])
        pages_read += 1
        next_request = _next_request(page)
    pagination_remaining = next_request is not None
    pagination_truncated = bool(
        pagination_remaining and len(raw_items) < cfg["max_items"]
        and pages_read >= MAX_PAGINATION_PAGES
    )
    normalized = []
    seen = set()
    for item in raw_items[:cfg["max_items"]]:
        result = normalize_item(item)
        if result is None or not result["item_id"] or result["item_id"] in seen:
            continue
        seen.add(result["item_id"])
        if result["cloud_cover_percent"] <= cfg["max_cloud_cover_percent"]:
            normalized.append(result)
    by_tile = {}
    for item in normalized:
        by_tile.setdefault(item["mgrs_tile"], []).append(item)
    for tile_items in by_tile.values():
        tile_items.sort(key=lambda x: (x["acquisition_datetime"], x["cloud_cover_percent"]))
    ranked_tiles = sorted(
        by_tile.items(),
        key=lambda pair: (-len(pair[1]), sum(x["cloud_cover_percent"] for x in pair[1]) / len(pair[1]), pair[0])
    )
    selected_tile, selected_items = ranked_tiles[0] if ranked_tiles else (None, [])
    enough = len(selected_items) >= cfg["minimum_scenes_per_tile"]
    output = {
        "schema_version": "1.0",
        "status": "scene_candidates_found" if selected_items else "no_matching_scenes",
        "provider": "Microsoft Planetary Computer public STAC API",
        "collection": COLLECTION,
        "query": cfg,
        "selected_mgrs_tile": selected_tile,
        "selected_scene_count": len(selected_items),
        "minimum_temporal_coverage_met": enough,
        "pages_read": pages_read,
        "pagination_truncated": pagination_truncated,
        "pagination_remaining": pagination_remaining,
        "catalog_complete": not pagination_remaining and len(raw_items) <= cfg["max_items"],
        "requested_item_limit_reached": len(raw_items) >= cfg["max_items"],
        "tile_summaries": [
            {"mgrs_tile": tile, "scene_count": len(items),
             "mean_cloud_cover_percent": round(sum(x["cloud_cover_percent"] for x in items) / len(items), 3)}
            for tile, items in ranked_tiles
        ],
        "scenes": selected_items,
        "access_notes": [
            "STAC catalogue metadata is publicly accessible without an account.",
            "Imagery assets may require a short-lived public SAS signature at download time.",
            "Asset URLs in this report are unsigned; no SAS token or credential is stored.",
            "Provider throttling may apply; retry with bounded backoff rather than increasing request volume."
        ],
        "scientific_limits": [
            "Scene discovery is not evidence of underground target detection.",
            "Cloud-cover percentage is scene metadata, not a pixel-level cloud mask.",
            "Only native 10 m B02/B03/B04/B08 assets are listed for the initial common-grid intake.",
            "The output is a scene candidate list, not a prepared training sample."
        ],
    }
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--output", default="data/learning/intake/sentinel2-scene-candidates.json")
    args = parser.parse_args()
    try:
        result = discover(args.config, args.output)
        print(json.dumps({k: result[k] for k in (
            "status", "selected_mgrs_tile", "selected_scene_count", "minimum_temporal_coverage_met"
        )}, ensure_ascii=False))
        return 0 if result["status"] == "scene_candidates_found" else 2
    except Exception as exc:
        print(json.dumps({"status": "discovery_failed", "error_type": type(exc).__name__,
                          "error": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
