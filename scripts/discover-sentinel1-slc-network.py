#!/usr/bin/env python3
"""Discover Sentinel-1 IW SLC scenes and form metadata-only InSAR pair candidates.

This does not download SLC data, form interferograms, unwrap phase, or estimate
displacement. A pair is only a catalogue candidate until orbit, baseline,
TOPS/ESD co-registration, coherence, DEM, atmospheric and unwrapping checks pass.
"""
import argparse
import datetime as dt
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict

STAC_SEARCH = "https://stac.opensearch.dataspace.copernicus.eu/v1/search"
STAC_HOST = "stac.opensearch.dataspace.copernicus.eu"
IW_ID = re.compile(r"_(IW)_SLC__", re.IGNORECASE)
POL_ID = re.compile(r"_(1S(?:DV|DH|SV|SH))_", re.IGNORECASE)
IW_AZIMUTH_RESOLUTION_M = [22.5, 22.7]


def validate_bbox(values):
    if len(values) != 4:
        raise ValueError("bbox must contain west,south,east,north.")
    west, south, east, north = [float(x) for x in values]
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("Invalid WGS84 bbox.")
    return [west, south, east, north]


def validate_dates(start, end):
    a, b = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    if a > b:
        raise ValueError("start-date must be on or before end-date.")
    return a.isoformat(), b.isoformat()


def parse_datetime(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(dt.timezone.utc)
    except ValueError:
        return None


def infer_mode(item_id, properties):
    value = properties.get("sar:instrument_mode") or properties.get("instrumentMode")
    if isinstance(value, str) and value.upper() in ("IW", "EW", "SM", "WV"):
        return value.upper()
    match = re.search(r"_(IW|EW|SM|WV)_SLC__", str(item_id), re.IGNORECASE)
    return match.group(1).upper() if match else None


def infer_polarizations(item_id, properties):
    value = properties.get("sar:polarizations") or properties.get("polarizations")
    if isinstance(value, list) and value:
        return sorted({str(x).upper() for x in value})
    match = POL_ID.search(str(item_id))
    if not match:
        return []
    code = match.group(1).upper()
    return {"1SDV": ["VH", "VV"], "1SDH": ["HH", "HV"],
            "1SSV": ["VV"], "1SSH": ["HH"]}.get(code, [])


def summarize_item(feature):
    props = feature.get("properties") or {}
    item_id = feature.get("id")
    mode = infer_mode(item_id, props)
    pols = infer_polarizations(item_id, props)
    when = props.get("datetime") or props.get("start_datetime") or props.get("startTime")
    relative_orbit = (props.get("sat:relative_orbit") or props.get("sat:relative_orbit_number")
                      or props.get("relativeOrbitNumber"))
    if isinstance(relative_orbit, str) and relative_orbit.isdigit():
        relative_orbit = int(relative_orbit)
    orbit_state = props.get("sat:orbit_state") or props.get("orbitDirection")
    platform = props.get("platform") or props.get("constellation")
    assets = feature.get("assets") or {}
    return {
        "id": item_id,
        "datetime": when,
        "datetime_valid": parse_datetime(when) is not None,
        "platform": platform,
        "mode": mode,
        "product_type": props.get("product:type") or props.get("productType"),
        "relative_orbit": relative_orbit if isinstance(relative_orbit, int) else None,
        "orbit_state": str(orbit_state).lower() if orbit_state else None,
        "polarizations": pols,
        "geometry": feature.get("geometry"),
        "asset_keys": sorted(assets.keys()),
        "has_product_archive": any(k.lower() in ("product", "safe", "s1-data") for k in assets),
        "has_manifest": any("manifest" in k.lower() for k in assets),
        "native_resolution_m": {
            "range": props.get("sar:resolution_range"),
            "azimuth": props.get("sar:resolution_azimuth")
        },
        "metadata_source": "Copernicus Data Space STAC item",
    }


def eligible_iw_scene(scene):
    return (scene.get("mode") == "IW"
            and scene.get("datetime_valid") is True
            and scene.get("relative_orbit") is not None
            and scene.get("orbit_state") in ("ascending", "descending")
            and "VV" in scene.get("polarizations", []))


def build_pair_candidates(scenes, min_days=6, max_days=48, max_pairs=2000):
    groups = defaultdict(list)
    excluded = []
    for scene in scenes:
        if not eligible_iw_scene(scene):
            excluded.append({"id": scene.get("id"), "reason": "missing_or_incompatible_iw_slc_pair_metadata"})
            continue
        key = (scene["relative_orbit"], scene["orbit_state"], tuple(scene["polarizations"]))
        groups[key].append(scene)
    pairs = []
    for key, members in groups.items():
        members.sort(key=lambda x: parse_datetime(x["datetime"]))
        for i, first in enumerate(members):
            t1 = parse_datetime(first["datetime"])
            for second in members[i + 1:]:
                t2 = parse_datetime(second["datetime"])
                days = (t2 - t1).total_seconds() / 86400
                if days < min_days or days > max_days:
                    continue
                pairs.append({
                    "master_id": first["id"], "slave_id": second["id"],
                    "master_datetime": first["datetime"], "slave_datetime": second["datetime"],
                    "temporal_baseline_days": round(days, 3),
                    "relative_orbit": key[0], "orbit_state": key[1],
                    "polarizations": list(key[2]),
                    "pair_status": "catalogue_candidate_requires_perpendicular_baseline_and_processing_checks",
                    "perpendicular_baseline_m": None,
                    "precise_orbit_verified": False,
                    "coregistration_verified": False,
                    "coherence_assessed": False,
                    "interferogram_generated": False
                })
    pairs.sort(key=lambda x: (x["temporal_baseline_days"], x["master_datetime"], x["master_id"]))
    return pairs[:max_pairs], excluded, len(groups)


def fetch_json(url, payload=None, timeout=90):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != STAC_HOST or not parsed.path.startswith("/v1/"):
        raise ValueError("Refusing to follow a STAC pagination link outside the official CDSE STAC v1 host.")
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Accept": "application/geo+json, application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers,
                                     method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read(1200).decode("utf-8", errors="replace")
        raise RuntimeError(f"CDSE STAC returned HTTP {exc.code}: {detail}") from None
    except urllib.error.URLError as exc:
        raise RuntimeError(f"CDSE STAC network error: {exc.reason}") from None


def search_scenes(bbox, start, end, limit=500, fetcher=fetch_json):
    payload = {
        "collections": ["sentinel-1-slc"],
        "bbox": bbox,
        "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z",
        "limit": limit
    }
    url, method_payload = STAC_SEARCH, payload
    features, seen = [], set()
    pages = 0
    while url and pages < 20:
        response = fetcher(url, method_payload)
        pages += 1
        for feature in response.get("features", response.get("items", [])):
            item_id = feature.get("id")
            if item_id and item_id not in seen:
                seen.add(item_id)
                features.append(feature)
        next_link = next((x for x in response.get("links", []) if x.get("rel") == "next"), None)
        if not next_link:
            break
        url = next_link.get("href")
        method = str(next_link.get("method", "GET")).upper()
        method_payload = next_link.get("body") if method == "POST" else None
    return features, pages, bool(url and pages >= 20)


def discover(bbox, start, end, target_side_m=None, fetcher=fetch_json):
    try:
        features, pages, pagination_truncated = search_scenes(bbox, start, end, fetcher=fetcher)
        scenes = [summarize_item(x) for x in features]
        iw_scenes = [x for x in scenes if x.get("mode") == "IW"]
        pairs, excluded, orbit_groups = build_pair_candidates(iw_scenes)
        return {
            "method_version": "sentinel1-slc-pair-discovery-v1",
            "status": "pair_candidates_found" if pairs else "no_eligible_pair_candidates",
            "provider": "Copernicus Data Space Ecosystem STAC",
            "collection": "sentinel-1-slc",
            "search_bbox_wgs84": bbox,
            "date_range_utc": [start, end],
            "query_only": True,
            "slc_downloaded": False,
            "interferograms_generated": False,
            "scene_count": len(scenes),
            "iw_slc_scene_count": len(iw_scenes),
            "eligible_orbit_group_count": orbit_groups,
            "pair_candidate_count": len(pairs),
            "pair_selection_policy": {
                "minimum_temporal_baseline_days": 6,
                "maximum_temporal_baseline_days": 48,
                "note": "Initial small-baseline catalogue filter only; a candidate still requires a measured perpendicular baseline and full SLC quality checks."
            },
            "pagination_truncated": pagination_truncated,
            "pages_read": pages,
            "pairs": pairs,
            "excluded_scene_count": len(excluded),
            "excluded_scenes": excluded[:100],
            "target_observability": {
                "target_side_m": target_side_m,
                "iw_azimuth_resolution_m_reference": IW_AZIMUTH_RESOLUTION_M,
                "status": ("not_observable_at_target_scale" if target_side_m is not None and target_side_m < max(IW_AZIMUTH_RESOLUTION_M)
                           else "requires_product_specific_resolution_and_sampling_check"),
                "note": "IW SLC azimuth resolution is about 22.5-22.7 m; smaller target sides cannot be isolated in azimuth. This is surface deformation context only."
            },
            "processing_gates": [
                "Verify the exact product mode, swath, burst overlap and polarization from SAFE metadata.",
                "Verify same relative orbit and compatible acquisition geometry for each pair.",
                "Retrieve precise orbit files and calculate perpendicular baselines; STAC candidates do not establish baseline suitability.",
                "Apply IW TOPS co-registration and Enhanced Spectral Diversity (ESD); record residual registration error.",
                "Generate interferograms, estimate coherence, remove flat-earth and DEM topographic phase, filter and unwrap phase.",
                "Correct or model atmospheric and residual orbital contributions; reference to a documented stable area.",
                "Build a redundant multi-temporal network before PSI/SBAS inversion and report temporal coherence/uncertainty.",
                "Keep low-coherence, unwrapping-uncertain or insufficiently sampled pixels as not_observable."
            ],
            "scientific_guardrails": [
                "Sentinel-1 GRD amplitude products cannot replace SLC complex phase for conventional repeat-pass InSAR.",
                "A catalogue pair is not an interferogram and is not a deformation measurement.",
                "InSAR measures line-of-sight surface displacement, not cavity geometry, depth or presence.",
                "No displacement or cavity probability is calculated by this discovery stage."
            ]
        }
    except Exception as exc:
        return {
            "method_version": "sentinel1-slc-pair-discovery-v1",
            "status": "provider_unavailable_or_search_failed",
            "provider_error": str(exc),
            "query_only": True,
            "slc_downloaded": False,
            "interferograms_generated": False,
            "pairs": [],
            "scientific_guardrails": ["Provider failure is not evidence that no SLC data exist."]
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bbox", required=True, help="WGS84 west,south,east,north")
    parser.add_argument("--start-date", required=True)
    parser.add_argument("--end-date", required=True)
    parser.add_argument("--target-side-meters", type=float)
    parser.add_argument("--output", default="sentinel1-slc-network.json")
    args = parser.parse_args()
    try:
        bbox = validate_bbox(args.bbox.split(","))
        start, end = validate_dates(args.start_date, args.end_date)
        if args.target_side_meters is not None and (args.target_side_meters <= 0 or args.target_side_meters > 10000):
            raise ValueError("target-side-meters must be positive and no greater than 10000.")
        result = discover(bbox, start, end, args.target_side_meters)
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
        print(json.dumps({"status": result["status"], "scene_count": result.get("scene_count", 0),
                          "pair_candidate_count": result.get("pair_candidate_count", 0),
                          "output": args.output}, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
