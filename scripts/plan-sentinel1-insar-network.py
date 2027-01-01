#!/usr/bin/env python3
"""Build a conservative multi-date Sentinel-1 SLC temporal network plan.

This is metadata-only: it does not download SLCs, submit HyP3 jobs, form
interferograms, unwrap phase, or estimate displacement. A connected temporal
graph is not an SBAS-ready network until perpendicular baselines, orbit quality,
burst overlap, TOPS/ESD registration, coherence and phase quality are verified.
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import re
import sys
from collections import defaultdict

GRANULE_RE = re.compile(
    r"^S1[ABCD]_IW_SLC__1S(?:DV|DH|SV|SH)_"
    r"\d{8}T\d{6}_\d{8}T\d{6}_\d{6}_[0-9A-F]{6}_[0-9A-F]{4}$",
    re.IGNORECASE,
)
# ASF Burst InSAR 5x1-look option: 40 m effective resolution, 20 m pixel spacing.
BURST_BEST_EFFECTIVE_RESOLUTION_M = 40.0
BURST_BEST_PIXEL_SPACING_M = 20.0


def parse_time(value):
    if not isinstance(value, str):
        raise ValueError("timestamp_missing")
    parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp_timezone_missing")
    return parsed.astimezone(dt.timezone.utc)


def validate_pair(pair):
    if not isinstance(pair, dict):
        return False, "pair_not_object"
    first, second = pair.get("master_id"), pair.get("slave_id")
    if not isinstance(first, str) or not GRANULE_RE.fullmatch(first):
        return False, "invalid_reference_iw_slc_granule_id"
    if not isinstance(second, str) or not GRANULE_RE.fullmatch(second):
        return False, "invalid_secondary_iw_slc_granule_id"
    if first == second:
        return False, "identical_granules"
    if pair.get("relative_orbit") is None or not isinstance(pair.get("relative_orbit"), int):
        return False, "relative_orbit_missing"
    if pair.get("orbit_state") not in ("ascending", "descending"):
        return False, "orbit_state_missing_or_invalid"
    pols = pair.get("polarizations")
    if not isinstance(pols, list) or not pols or any(x not in ("VV", "HH", "VH", "HV") for x in pols):
        return False, "polarizations_missing_or_invalid"
    if "VV" not in pols and "HH" not in pols:
        return False, "co_polarization_missing"
    try:
        t1, t2 = parse_time(pair.get("master_datetime")), parse_time(pair.get("slave_datetime"))
    except (ValueError, TypeError):
        return False, "invalid_acquisition_datetime"
    if t1 >= t2:
        return False, "reference_not_older_than_secondary"
    if first.split("_")[0] != second.split("_")[0]:
        return False, "platform_mismatch"
    if first.split("_")[4] != second.split("_")[4]:
        return False, "mode_or_polarization_code_mismatch"
    return True, None


class DisjointSet:
    def __init__(self, values):
        self.parent = {value: value for value in values}
        self.rank = {value: 0 for value in values}

    def find(self, value):
        while self.parent[value] != value:
            self.parent[value] = self.parent[self.parent[value]]
            value = self.parent[value]
        return value

    def union(self, left, right):
        a, b = self.find(left), self.find(right)
        if a == b:
            return False
        if self.rank[a] < self.rank[b]:
            a, b = b, a
        self.parent[b] = a
        if self.rank[a] == self.rank[b]:
            self.rank[a] += 1
        return True


def build_network(payload, target_side_m=None, max_pairs=50):
    if not isinstance(payload, dict) or not isinstance(payload.get("pairs"), list):
        raise ValueError("Input must contain a pairs array.")
    if isinstance(max_pairs, bool) or not isinstance(max_pairs, int) or not 1 <= max_pairs <= 500:
        raise ValueError("max_pairs must be an integer between 1 and 500.")
    if target_side_m is not None:
        target_side_m = float(target_side_m)
        if not math.isfinite(target_side_m) or target_side_m <= 0:
            raise ValueError("target_side_m must be positive and finite.")

    groups, rejected = defaultdict(list), []
    for index, pair in enumerate(payload["pairs"]):
        valid, reason = validate_pair(pair)
        if not valid:
            rejected.append({"index": index, "reason": reason})
            continue
        key = (pair["relative_orbit"], pair["orbit_state"], tuple(sorted(pair["polarizations"])))
        t1, t2 = parse_time(pair["master_datetime"]), parse_time(pair["slave_datetime"])
        edge = {
            "master_id": pair["master_id"], "slave_id": pair["slave_id"],
            "master_datetime": t1.isoformat().replace("+00:00", "Z"),
            "slave_datetime": t2.isoformat().replace("+00:00", "Z"),
            "temporal_baseline_days": round((t2 - t1).total_seconds() / 86400, 3),
            "relative_orbit": pair["relative_orbit"], "orbit_state": pair["orbit_state"],
            "polarizations": sorted(pair["polarizations"]),
            "perpendicular_baseline_m": pair.get("perpendicular_baseline_m"),
            "precise_orbit_verified": pair.get("precise_orbit_verified") is True,
            "coregistration_verified": pair.get("coregistration_verified") is True,
            "coherence_assessed": pair.get("coherence_assessed") is True,
        }
        edge["edge_id"] = "s1-" + hashlib.sha256(
            (edge["master_id"] + "|" + edge["slave_id"]).encode()
        ).hexdigest()[:12]
        groups[key].append(edge)

    networks = []
    for key, edges in sorted(groups.items(), key=lambda item: str(item[0])):
        nodes = {}
        for edge in edges:
            nodes[edge["master_id"]] = edge["master_datetime"]
            nodes[edge["slave_id"]] = edge["slave_datetime"]
        dsu = DisjointSet(nodes)
        for edge in edges:
            dsu.union(edge["master_id"], edge["slave_id"])
        components = defaultdict(list)
        for edge in edges:
            components[dsu.find(edge["master_id"])].append(edge)

        for component_edges in components.values():
            component_nodes = sorted({
                endpoint for edge in component_edges
                for endpoint in (edge["master_id"], edge["slave_id"])
            })
            ordered_edges = sorted(
                component_edges,
                key=lambda x: (x["temporal_baseline_days"], x["master_datetime"], x["edge_id"])
            )
            # Preserve connectivity first with a minimum spanning tree, then add
            # shortest remaining temporal-baseline edges for redundancy.
            tree = DisjointSet(component_nodes)
            selected, selected_ids = [], set()
            for edge in ordered_edges:
                if len(selected) >= max_pairs:
                    break
                if tree.union(edge["master_id"], edge["slave_id"]):
                    selected.append(edge)
                    selected_ids.add(edge["edge_id"])
            for edge in ordered_edges:
                if len(selected) >= max_pairs:
                    break
                if edge["edge_id"] not in selected_ids:
                    selected.append(edge)
                    selected_ids.add(edge["edge_id"])
            selected.sort(key=lambda x: (x["master_datetime"], x["slave_datetime"], x["edge_id"]))
            n, m = len(component_nodes), len(selected)
            if n < 3:
                status = "insufficient_acquisitions_for_timeseries"
            elif m < n - 1:
                status = "edge_cap_prevented_connectivity"
            elif m >= n:
                status = "connected_redundant_temporal_network_candidate"
            else:
                status = "connected_tree_without_redundancy"
            degrees = {node: 0 for node in component_nodes}
            for edge in selected:
                degrees[edge["master_id"]] += 1
                degrees[edge["slave_id"]] += 1
            networks.append({
                "network_id": "network-" + hashlib.sha256("|".join(component_nodes).encode()).hexdigest()[:12],
                "relative_orbit": key[0], "orbit_state": key[1], "polarizations": list(key[2]),
                "acquisition_count": n, "candidate_edge_count": len(component_edges),
                "selected_edge_count": m, "minimum_node_degree": min(degrees.values()),
                "maximum_node_degree": max(degrees.values()),
                "acquisitions": [{"granule_id": node, "datetime": nodes[node]} for node in sorted(component_nodes, key=lambda x: nodes[x])],
                "selected_pairs": selected,
                "temporal_graph_status": status,
                "sbas_processing_ready": False,
                "missing_processing_evidence": [
                    "measured perpendicular baseline for every pair",
                    "precise or restituted orbit provenance",
                    "common burst footprint and polarization verification",
                    "TOPS co-registration and ESD residuals",
                    "interferogram and coherence quality",
                    "DEM/topographic phase removal and phase-unwrapping quality",
                    "atmospheric/orbital correction and stable reference selection"
                ]
            })

    if target_side_m is None:
        target_status = "target_scale_not_assessed"
    elif target_side_m < BURST_BEST_EFFECTIVE_RESOLUTION_M:
        target_status = "not_observable_at_target_scale"
    else:
        target_status = "context_scale_only_requires_independent_review"
    return {
        "method_version": "sentinel1-insar-temporal-network-v1",
        "status": "network_candidates_found" if networks else "no_valid_temporal_network",
        "input_provider": payload.get("provider"),
        "input_collection": payload.get("collection"),
        "metadata_only": True,
        "slc_downloaded": False,
        "jobs_submitted": False,
        "interferograms_generated": False,
        "displacement_estimated": False,
        "target_observability": {
            "target_side_m": target_side_m,
            "best_documented_burst_insar_effective_resolution_m": BURST_BEST_EFFECTIVE_RESOLUTION_M,
            "corresponding_pixel_spacing_m": BURST_BEST_PIXEL_SPACING_M,
            "status": target_status,
            "note": "The best documented ASF Burst InSAR 5x1-look option has 40 m effective resolution and 20 m pixel spacing. Pixel spacing is not effective resolution; this does not isolate a 1-10 m target."
        },
        "network_count": len(networks),
        "networks": networks,
        "rejected_pair_count": len(rejected),
        "rejected_pairs": rejected,
        "scientific_guardrails": [
            "A connected temporal graph is only a candidate network, not an SBAS displacement solution.",
            "No perpendicular baselines are inferred from temporal baselines.",
            "A network is not processing-ready until all pair geometry, orbit, burst, registration, coherence and phase-quality gates pass.",
            "InSAR measures line-of-sight surface displacement; it does not image underground cavities, identify metals or measure subsurface depth.",
            "A 1-10 m target is below the documented 40 m best effective resolution of ASF Burst InSAR products."
        ]
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--target-side-m", type=float)
    parser.add_argument("--max-pairs", type=int, default=50)
    parser.add_argument("--output", default="sentinel1-insar-network-plan.json")
    args = parser.parse_args()
    try:
        with open(args.input, encoding="utf-8") as handle:
            result = build_network(json.load(handle), args.target_side_m, args.max_pairs)
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\\n")
        print(json.dumps({
            "status": result["status"], "network_count": result["network_count"],
            "jobs_submitted": False, "output": args.output
        }, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "invalid_input", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
