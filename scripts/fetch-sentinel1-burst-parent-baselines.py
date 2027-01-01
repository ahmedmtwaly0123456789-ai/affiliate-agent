#!/usr/bin/env python3
"""Enrich ASF burst pairs with parent-SLC baseline metadata when available.

ASF burst products do not themselves provide a burst-specific perpendicular
baseline in their catalog records. This stage resolves parent SLC scenes by
ASF groupID, then reads the parent-scene baseline stack. Values are explicitly
labelled as parent-scene screening metadata, not burst-specific verification.
"""
import argparse
import json
import math
import sys
import urllib.error
import urllib.parse
import urllib.request

ASF_HOST = "api.daac.asf.alaska.edu"
SEARCH_URL = f"https://{ASF_HOST}/services/search/param"
BASELINE_URL = f"https://{ASF_HOST}/services/search/baseline"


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


def features_of(payload):
    if isinstance(payload, dict):
        return payload.get("features", payload.get("results", [])) or []
    return payload if isinstance(payload, list) else []


def canonical_id(value):
    if not isinstance(value, str):
        return None
    result = value.strip()
    if result.endswith(".SAFE"):
        result = result[:-5]
    if result.endswith("-SLC"):
        result = result[:-4]
    return result or None


def finite_number(value):
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def search_parent_slcs(group_ids, fetcher=fetch_json):
    group_ids = sorted({x for x in group_ids if isinstance(x, str) and x.strip()})
    if not group_ids:
        return {}, {"status": "no_group_ids", "feature_count": 0}
    params = {
        "dataset": "SENTINEL-1",
        "processingLevel": "SLC",
        "groupid": ",".join(group_ids[:200]),
        "output": "geojson",
        "maxResults": "5000"
    }
    url = SEARCH_URL + "?" + urllib.parse.urlencode(params)
    payload = fetcher(url)
    mapping = {}
    for feature in features_of(payload):
        props = feature.get("properties") or {}
        group_id = props.get("groupID") or props.get("groupId")
        parent_id = props.get("fileID") or props.get("granuleName") or feature.get("id")
        parent_id = canonical_id(parent_id)
        if isinstance(group_id, str) and parent_id:
            mapping[group_id] = parent_id
    return mapping, {
        "status": "parent_slc_records_found" if mapping else "no_parent_slc_records",
        "feature_count": len(features_of(payload)),
        "group_id_query_count": min(len(group_ids), 200),
        "possibly_truncated": len(group_ids) > 200
    }


def baseline_stack(reference_id, fetcher=fetch_json):
    params = {"reference": reference_id, "processingLevel": "SLC", "output": "geojson"}
    url = BASELINE_URL + "?" + urllib.parse.urlencode(params)
    return features_of(fetcher(url))


def enrich(payload, fetcher=fetch_json, max_reference_lookups=25):
    if not isinstance(payload, dict) or not isinstance(payload.get("pairs"), list):
        raise ValueError("Input must contain a pairs array.")
    if not isinstance(max_reference_lookups, int) or isinstance(max_reference_lookups, bool) or not 1 <= max_reference_lookups <= 100:
        raise ValueError("max_reference_lookups must be between 1 and 100.")
    pairs = payload["pairs"]
    group_ids = []
    for pair in pairs:
        if isinstance(pair, dict):
            group_ids.extend([pair.get("reference_group_id"), pair.get("secondary_group_id")])
    try:
        parent_map, parent_search = search_parent_slcs(group_ids, fetcher)
    except Exception as exc:
        parent_map, parent_search = {}, {"status": "parent_slc_lookup_failed", "error": str(exc)}

    reference_ids = []
    for pair in pairs:
        if not isinstance(pair, dict):
            continue
        parent_id = parent_map.get(pair.get("reference_group_id"))
        if parent_id and parent_id not in reference_ids:
            reference_ids.append(parent_id)
    selected_references = reference_ids[:max_reference_lookups]
    baseline_by_reference, baseline_errors = {}, {}
    for reference_id in selected_references:
        try:
            rows = baseline_stack(reference_id, fetcher)
            baseline_by_reference[reference_id] = rows
        except Exception as exc:
            baseline_errors[reference_id] = str(exc)

    enriched_pairs = []
    for original in pairs:
        if not isinstance(original, dict):
            continue
        pair = dict(original)
        ref_id = parent_map.get(pair.get("reference_group_id"))
        sec_id = parent_map.get(pair.get("secondary_group_id"))
        pair["reference_parent_slc_id"] = ref_id
        pair["secondary_parent_slc_id"] = sec_id
        baseline = None
        status = "parent_slc_mapping_missing"
        if ref_id and sec_id:
            if ref_id not in selected_references:
                status = "baseline_lookup_cap_reached"
            elif ref_id in baseline_errors:
                status = "baseline_lookup_failed"
            else:
                for feature in baseline_by_reference.get(ref_id, []):
                    props = feature.get("properties") or {}
                    candidate_id = canonical_id(props.get("fileID") or props.get("granuleName") or feature.get("id"))
                    if candidate_id == sec_id:
                        perpendicular = finite_number(props.get("perpendicularBaseline", props.get("perpendicular_baseline")))
                        temporal = finite_number(props.get("temporalBaseline", props.get("temporal_baseline")))
                        if perpendicular is not None:
                            baseline = {
                                "parent_slc_perpendicular_baseline_m": perpendicular,
                                "parent_slc_temporal_baseline_days": temporal,
                                "reference_parent_slc_id": ref_id,
                                "secondary_parent_slc_id": sec_id,
                                "source": "ASF Search API baseline endpoint",
                                "scope": "parent_slc_scene_level_screening_only"
                            }
                            status = "parent_slc_baseline_available"
                        else:
                            status = "baseline_record_found_without_numeric_perpendicular_baseline"
                        break
                else:
                    status = "secondary_parent_slc_not_in_reference_baseline_stack"
        pair["parent_slc_baseline_status"] = status
        pair["parent_slc_baseline"] = baseline
        enriched_pairs.append(pair)

    available = sum(1 for pair in enriched_pairs if pair["parent_slc_baseline"] is not None)
    return {
        "method_version": "sentinel1-parent-slc-baseline-evidence-v1",
        "status": "baseline_evidence_enriched" if enriched_pairs else "no_burst_pairs_to_enrich",
        "provider": "Alaska Satellite Facility DAAC",
        "input_pair_count": len(pairs),
        "parent_slc_search": parent_search,
        "reference_baseline_lookup_count": len(selected_references),
        "reference_baseline_lookup_errors": baseline_errors,
        "parent_slc_baseline_available_pair_count": available,
        "parent_slc_baseline_unavailable_pair_count": len(enriched_pairs) - available,
        "pairs": enriched_pairs,
        "scientific_guardrails": [
            "ASF burst catalog records do not provide a burst-specific perpendicular baseline; this stage resolves parent SLC scenes and reports parent-scene baseline metadata only.",
            "Parent-SLC baseline values are screening context, not proof of burst overlap, TOPS co-registration, coherence or a valid interferogram.",
            "Missing baseline metadata is not interpreted as zero baseline or as evidence of no data.",
            "No SLC download, HyP3 submission, interferogram, displacement or subsurface depth estimate is performed."
        ]
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--max-reference-lookups", type=int, default=25)
    parser.add_argument("--output", default="sentinel1-burst-pairs-with-baselines.json")
    args = parser.parse_args()
    try:
        with open(args.input, encoding="utf-8") as handle:
            result = enrich(json.load(handle), max_reference_lookups=args.max_reference_lookups)
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
        print(json.dumps({
            "status": result["status"],
            "parent_slc_baseline_available_pair_count": result["parent_slc_baseline_available_pair_count"],
            "output": args.output
        }))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "invalid_input", "error": str(exc)}, file=sys.stderr))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
