#!/usr/bin/env python3
"""Metadata-only discovery for NISAR L-band and ESA BIOMASS P-band products.

No raster assets are downloaded. NISAR search uses the ASF Search API;
BIOMASS search uses the ESA MAAP STAC API. BIOMASS may require a MAAP
access token depending on the collection/authorization state.
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

ASF_SEARCH = "https://api.daac.asf.alaska.edu/services/search/param"
MAAP_STAC_SEARCH = "https://catalog.maap.eo.esa.int/catalogue/search"

def validate_bbox(bbox):
    if len(bbox) != 4:
        raise ValueError("BBOX must contain min_lon,min_lat,max_lon,max_lat.")
    west, south, east, north = [float(v) for v in bbox]
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("BBOX coordinates are invalid or not ordered.")
    return [west, south, east, north]

def validate_dates(start, end):
    start_date = dt.date.fromisoformat(start)
    end_date = dt.date.fromisoformat(end)
    if start_date > end_date:
        raise ValueError("Start date must be on or before end date.")
    return start_date.isoformat(), end_date.isoformat()

def bbox_polygon_wkt(bbox):
    west, south, east, north = bbox
    return (f"POLYGON(({west} {south}, {east} {south}, "
            f"{east} {north}, {west} {north}, {west} {south}))")

def build_nisar_url(bbox, start, end, product_level="GCOV", max_results=200):
    params = {
        "dataset": "NISAR",
        "processingLevel": product_level,
        "dataMaturity": "VALIDATED",
        "intersectsWith": bbox_polygon_wkt(bbox),
        "start": start,
        "end": end,
        "output": "json",
        "maxResults": str(max_results)
    }
    return ASF_SEARCH + "?" + urllib.parse.urlencode(params)

def build_biomass_payload(bbox, start, end, limit=200):
    return {
        "collections": ["BiomassLevel1b"],
        "bbox": bbox,
        "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z",
        "limit": limit
    }

def fetch_json(url, payload=None, token=None, timeout=60):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Accept": "application/geo+json, application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(
        url, data=data, headers=headers, method="POST" if data is not None else "GET"
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read(1200).decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from None
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error: {exc.reason}") from None

def extract_features(data):
    if isinstance(data, dict):
        if isinstance(data.get("features"), list):
            return data["features"]
        if isinstance(data.get("results"), list):
            return data["results"]
    if isinstance(data, list):
        return data
    return []

def summarize_feature(feature, source):
    props = feature.get("properties") or {}
    assets = feature.get("assets") or {}
    links = feature.get("links") or []
    asset_links = {}
    for name, asset in assets.items():
        if isinstance(asset, dict) and asset.get("href"):
            asset_links[name] = asset["href"]
    return {
        "source": source,
        "id": feature.get("id") or props.get("sceneName") or props.get("granuleUR"),
        "datetime": props.get("datetime") or props.get("startTime") or props.get("acquisitionStartTime"),
        "product_type": props.get("productType") or props.get("processingLevel"),
        "data_maturity": props.get("dataMaturity"),
        "geometry": feature.get("geometry"),
        "assets": asset_links,
        "metadata_links": [
            {"rel": link.get("rel"), "href": link.get("href")}
            for link in links if link.get("href") and link.get("rel") in ("self", "describedby", "alternate")
        ],
        "native_resolution_m": None,
        "resolution_note": "Not inferred from catalogue footprint; inspect product metadata before observability calculations."
    }

def discover(bbox, start, end, max_results=200, biomass_token=None, fetcher=fetch_json):
    nisar_records, biomass_records = [], []
    errors = {}
    for level in ("GCOV", "GSLC"):
        try:
            url = build_nisar_url(bbox, start, end, level, max_results)
            data = fetcher(url)
            nisar_records.extend(summarize_feature(x, "NISAR_L_BAND") for x in extract_features(data))
        except Exception as exc:
            errors[f"NISAR_{level}"] = str(exc)
    try:
        payload = build_biomass_payload(bbox, start, end, max_results)
        data = fetcher(MAAP_STAC_SEARCH, payload, biomass_token)
        biomass_records = [summarize_feature(x, "BIOMASS_P_BAND") for x in extract_features(data)]
    except Exception as exc:
        errors["BIOMASS"] = str(exc)

    return {
        "status": "metadata_discovered" if nisar_records or biomass_records else "no_metadata_or_provider_unavailable",
        "search_area_bbox_wgs84": bbox,
        "date_range_utc": [start, end],
        "query_only": True,
        "raster_downloaded": False,
        "nisar": {"records": nisar_records, "count": len(nisar_records)},
        "biomass": {"records": biomass_records, "count": len(biomass_records)},
        "provider_errors": errors,
        "scientific_warning": (
            "Catalogue footprints establish scene coverage only. They do not establish target-scale resolution, "
            "subsurface penetration, cavity presence, or depth. Inspect each product's native effective resolution "
            "and quality metadata before analysis."
        )
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bbox", required=True, help="WGS84 min_lon,min_lat,max_lon,max_lat")
    parser.add_argument("--start-date", required=True)
    parser.add_argument("--end-date", required=True)
    parser.add_argument("--max-results", type=int, default=200)
    parser.add_argument("--output", default="radar-mission-catalog.json")
    args = parser.parse_args()
    try:
        bbox = validate_bbox(args.bbox.split(","))
        start, end = validate_dates(args.start_date, args.end_date)
        if not 1 <= args.max_results <= 2000:
            raise ValueError("max-results must be between 1 and 2000.")
        result = discover(bbox, start, end, args.max_results, os.environ.get("BIOMASS_MAAP_TOKEN"))
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2, ensure_ascii=False)
            handle.write("\\n")
        print(json.dumps({
            "status": result["status"],
            "nisar_count": result["nisar"]["count"],
            "biomass_count": result["biomass"]["count"],
            "provider_errors": result["provider_errors"],
            "output": args.output
        }, indent=2, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "invalid_input_or_search_failure", "error": str(exc)}), file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
