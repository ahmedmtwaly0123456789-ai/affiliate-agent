#!/usr/bin/env python3
"""Discover ASF Sentinel-1 burst SLC products and metadata-only repeat-pass pairs."""
import argparse
import datetime as dt
import hashlib
import json
import math
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

ASF_HOST = "api.daac.asf.alaska.edu"
ASF_SEARCH = f"https://{ASF_HOST}/services/search/param"
BURST_ID_RE = re.compile(r"^S1_\d+_IW[1-3]_\d{8}T\d{6}_(VV|HH)_[0-9A-F]{4}-BURST$", re.IGNORECASE)
BURST_LOOKS = {"20x4": {"effective_resolution_m": 160, "pixel_spacing_m": 80},
               "10x2": {"effective_resolution_m": 80, "pixel_spacing_m": 40},
               "5x1": {"effective_resolution_m": 40, "pixel_spacing_m": 20}}


def validate_bbox(values):
    if len(values) != 4:
        raise ValueError("bbox must contain west,south,east,north.")
    west, south, east, north = map(float, values)
    if not all(math.isfinite(x) for x in (west, south, east, north)):
        raise ValueError("bbox coordinates must be finite.")
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("Invalid WGS84 bbox.")
    return [west, south, east, north]


def parse_time(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(dt.timezone.utc)
    except ValueError:
        return None


def fetch_json(url, timeout=90):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != ASF_HOST or not parsed.path.startswith("/services/search/"):
        raise ValueError("Refusing to call a non-ASF Search API URL.")
    request = urllib.request.Request(url, headers={"Accept": "application/geo+json, application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read(1200).decode("utf-8", errors="replace")
        raise RuntimeError(f"ASF Search API returned HTTP {exc.code}: {detail}") from None
    except urllib.error.URLError as exc:
        raise RuntimeError(f"ASF Search API network error: {exc.reason}") from None


def bbox_wkt(bbox):
    west, south, east, north = bbox
    return f"POLYGON(({west} {south},{east} {south},{east} {north},{west} {north},{west} {south}))"


def summarize_feature(feature):
    props = feature.get("properties") or {}
    burst_id = props.get("fileID") or props.get("granuleName") or feature.get("id")
    match = BURST_ID_RE.fullmatch(str(burst_id or ""))
    if not match:
        return None, "invalid_or_missing_burst_granule_id"
    full_burst_id = props.get("fullBurstID") or props.get("full_burst_id")
    if not isinstance(full_burst_id, str) or not full_burst_id.strip():
        return None, "full_burst_id_missing"
    stamp = re.search(r"_(\d{8}T\d{6})_", str(burst_id))
    acquired = parse_time(stamp.group(1) + "Z") if stamp else None
    if acquired is None:
        return None, "burst_acquisition_time_missing"
    pol = str(props.get("polarization") or match.group(1)).upper()
    if pol not in ("VV", "HH"):
        return None, "unsupported_or_cross_polarization_burst"
    direction = str(props.get("flightDirection") or props.get("orbitDirection") or "").upper()
    if direction in ("A", "ASC"):
        direction = "ASCENDING"
    if direction in ("D", "DESC"):
        direction = "DESCENDING"
    if direction not in ("ASCENDING", "DESCENDING"):
        return None, "orbit_direction_missing"
    return {
        "burst_granule_id": str(burst_id),
        "full_burst_id": full_burst_id,
        "datetime": acquired.isoformat().replace("+00:00", "Z"),
        "polarization": pol,
        "flight_direction": direction,
        "relative_orbit": props.get("relativeOrbit") or props.get("relativeOrbitNumber"),
        "group_id": props.get("groupID") or props.get("groupId"),
        "geometry": feature.get("geometry"),
        "metadata_source": "ASF DAAC Search API SLC-BURST"
    }, None


def build_pairs(features, start_date, end_date, min_days=6, max_days=48):
    start, end = dt.date.fromisoformat(start_date), dt.date.fromisoformat(end_date)
    groups, excluded = {}, []
    for feature in features:
        scene, reason = summarize_feature(feature)
        if reason:
            excluded.append({"id": feature.get("id"), "reason": reason})
            continue
        when = parse_time(scene["datetime"])
        if not start <= when.date() <= end:
            excluded.append({"id": scene["burst_granule_id"], "reason": "outside_requested_date_window"})
            continue
        key = (scene["full_burst_id"], scene["polarization"], scene["flight_direction"])
        groups.setdefault(key, []).append(scene)
    pairs = []
    for (full_id, pol, direction), scenes in groups.items():
        scenes.sort(key=lambda x: x["datetime"])
        for i, first in enumerate(scenes):
            t1 = parse_time(first["datetime"])
            for second in scenes[i + 1:]:
                t2 = parse_time(second["datetime"])
                days = (t2 - t1).total_seconds() / 86400
                if min_days <= days <= max_days:
                    digest = hashlib.sha256((first["burst_granule_id"] + "|" + second["burst_granule_id"]).encode()).hexdigest()[:12]
                    pairs.append({
                        "pair_id": "burst-" + digest,
                        "reference_granule": first["burst_granule_id"],
                        "secondary_granule": second["burst_granule_id"],
                        "reference_datetime": first["datetime"],
                        "secondary_datetime": second["datetime"],
                        "temporal_baseline_days": round(days, 3),
                        "full_burst_id": full_id,
                        "reference_group_id": first.get("group_id"),
                        "secondary_group_id": second.get("group_id"),
                        "polarization": pol,
                        "flight_direction": direction,
                        "perpendicular_baseline_m": None,
                        "baseline_verified": False,
                        "pair_status": "ASF_full_burst_id_matched_temporal_candidate_only"
                    })
    pairs.sort(key=lambda x: (x["temporal_baseline_days"], x["reference_datetime"], x["pair_id"]))
    return pairs, excluded, len(groups)


def discover(bbox, start_date, end_date, max_results=5000, fetcher=fetch_json):
    params = {
        "dataset": "SLC-BURST", "processingLevel": "BURST",
        "intersectsWith": bbox_wkt(bbox), "start": start_date, "end": end_date,
        "output": "geojson", "maxResults": str(max_results)
    }
    url = ASF_SEARCH + "?" + urllib.parse.urlencode(params)
    try:
        response = fetcher(url)
        features = response.get("features", []) if isinstance(response, dict) else []
        pairs, excluded, groups = build_pairs(features, start_date, end_date)
        return {
            "method_version": "sentinel1-asf-burst-discovery-v1",
            "status": "burst_pair_candidates_found" if pairs else "no_valid_burst_pair_candidates",
            "provider": "Alaska Satellite Facility DAAC",
            "dataset": "SLC-BURST",
            "search_bbox_wgs84": bbox,
            "date_range_utc": [start_date, end_date],
            "feature_count": len(features),
            "burst_scene_count": len(features) - len(excluded),
            "burst_stack_count": groups,
            "pair_candidate_count": len(pairs),
            "result_limit": max_results,
            "possibly_truncated": len(features) >= max_results,
            "pairs": pairs,
            "excluded_count": len(excluded),
            "excluded": excluded[:200],
            "processing_guardrails": [
                "Pairs are matched by ASF fullBurstID, co-polarization and orbit direction.",
                "Temporal separation is only an initial filter; perpendicular baseline is not supplied or inferred here.",
                "Each candidate still requires same-burst geometry, precise/restituted orbit, baseline, TOPS/ESD, coherence and phase-quality checks.",
                "No SLC download, HyP3 job submission, interferogram, displacement or depth estimate is performed."
            ]
        }
    except Exception as exc:
        return {
            "method_version": "sentinel1-asf-burst-discovery-v1",
            "status": "provider_unavailable_or_search_failed",
            "provider": "Alaska Satellite Facility DAAC",
            "provider_error": str(exc),
            "pairs": [],
            "scientific_guardrails": ["Provider failure is not evidence that no Sentinel-1 bursts exist."]
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bbox", required=True, help="WGS84 west,south,east,north")
    parser.add_argument("--start-date", required=True)
    parser.add_argument("--end-date", required=True)
    parser.add_argument("--max-results", type=int, default=5000)
    parser.add_argument("--output", default="sentinel1-burst-pairs.json")
    args = parser.parse_args()
    try:
        bbox = validate_bbox(args.bbox.split(","))
        if dt.date.fromisoformat(args.start_date) > dt.date.fromisoformat(args.end_date):
            raise ValueError("start-date must not be after end-date.")
        if not 1 <= args.max_results <= 10000:
            raise ValueError("max-results must be between 1 and 10000.")
        result = discover(bbox, args.start_date, args.end_date, args.max_results)
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
        print(json.dumps({"status": result["status"], "pair_candidate_count": result.get("pair_candidate_count", 0), "output": args.output}))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "invalid_input", "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
