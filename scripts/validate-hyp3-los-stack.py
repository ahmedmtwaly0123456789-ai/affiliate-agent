#!/usr/bin/env python3
"""Validate a HyP3 LOS displacement pair network before any time-series inversion.

This script validates provenance and raster compatibility only. It does not
perform SBAS/PS inversion, remove atmosphere, estimate uncertainty, or infer
subsurface structures.
"""
import argparse
import json
import math
from pathlib import Path
import sys

import rasterio


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def safe_product_path(root, filename):
    if not isinstance(filename, str) or Path(filename).name != filename:
        raise ValueError("LOS raster filename must be a basename from the product inventory.")
    base = Path(root).resolve()
    path = (base / filename).resolve()
    if path.parent != base or not path.is_file():
        raise ValueError("LOS raster is missing or escapes the declared product root: " + filename)
    return path


def connected_network(edges):
    nodes = set()
    adjacency = {}
    for first, second in edges:
        nodes.update((first, second))
        adjacency.setdefault(first, set()).add(second)
        adjacency.setdefault(second, set()).add(first)
    if not nodes:
        return False, 0
    reached = set()
    pending = [next(iter(nodes))]
    while pending:
        node = pending.pop()
        if node in reached:
            continue
        reached.add(node)
        pending.extend(adjacency.get(node, set()) - reached)
    return reached == nodes, len(nodes)


def validate(manifest):
    if not isinstance(manifest, dict) or not isinstance(manifest.get("pairs"), list):
        raise ValueError("Manifest must contain a pairs array.")
    pairs = manifest["pairs"]
    if len(pairs) < 2:
        raise ValueError("At least two interferogram pairs are required for network screening.")
    accepted, rejected = [], []
    reference_point = None
    common_grid = None
    common_resolution = None
    common_direction = None
    edges = []
    pair_keys = set()
    all_target_observable = True

    for index, item in enumerate(pairs):
        try:
            if not isinstance(item, dict):
                raise ValueError("pair_entry_not_object")
            result_path = Path(item["result_json"]).resolve()
            root = Path(item["product_root"]).resolve()
            result = json.loads(result_path.read_text(encoding="utf-8"))
            if result.get("method_version") != "hyp3-insar-results-v1" or result.get("status") != "downloaded_and_summarized" or result.get("download_performed") is not True:
                raise ValueError("product_not_verified_downloaded_hyp3_result")
            summary = result.get("product_summary") or {}
            pair_meta = summary.get("pair_metadata") or {}
            ref_dates = pair_meta.get("reference_acquisition_timestamps_utc") or []
            sec_dates = pair_meta.get("secondary_acquisition_timestamps_utc") or []
            if len(ref_dates) != 1 or len(sec_dates) != 1:
                raise ValueError("missing_unambiguous_reference_secondary_acquisition_times")
            ref_date, sec_date = ref_dates[0], sec_dates[0]
            if ref_date >= sec_date:
                raise ValueError("reference_secondary_dates_not_chronological")
            pair_key = (ref_date, sec_date)
            if pair_key in pair_keys:
                raise ValueError("duplicate_interferogram_pair")
            pair_keys.add(pair_key)
            edges.append(pair_key)

            rasters = summary.get("rasters") or []
            requested = item.get("los_displacement_file")
            if not requested:
                candidates = [r.get("file") for r in rasters if r.get("product_role") == "line_of_sight_displacement"]
                if len(candidates) != 1:
                    raise ValueError("exactly_one_los_displacement_raster_required")
                requested = candidates[0]
            matching = [r for r in rasters if r.get("file") == requested and r.get("product_role") == "line_of_sight_displacement"]
            if len(matching) != 1:
                raise ValueError("selected_raster_is_not_verified_los_displacement")
            raster_path = safe_product_path(root, requested)
            resolution = summary.get("effective_resolution_m")
            if not finite(resolution) or resolution <= 0:
                raise ValueError("missing_valid_effective_resolution")
            point = pair_meta.get("reference_point")
            if not isinstance(point, dict) or not all(finite(point.get(k)) for k in ("x_projected_m", "y_projected_m")):
                raise ValueError("missing_projected_reference_point_coordinates")
            orbit = pair_meta.get("orbit_metadata") or {}
            direction = orbit.get("reference_pass_direction")
            secondary_direction = orbit.get("secondary_pass_direction")
            if direction not in ("ASCENDING", "DESCENDING") or secondary_direction != direction:
                raise ValueError("missing_or_inconsistent_pass_direction")

            with rasterio.open(raster_path) as ds:
                if ds.crs is None or not ds.crs.is_projected:
                    raise ValueError("los_raster_requires_projected_crs")
                if ds.count != 1:
                    raise ValueError("los_raster_must_be_single_band")
                if ds.crs.linear_units_factor is None:
                    raise ValueError("los_raster_projected_units_unavailable")
                units_name = str(ds.crs.linear_units).lower()
                if units_name not in ("metre", "meter", "metres", "meters"):
                    raise ValueError("los_raster_crs_must_use_metres")
                grid = {
                    "crs": ds.crs.to_string(), "transform": tuple(ds.transform),
                    "width": ds.width, "height": ds.height, "dtype": ds.dtypes[0]
                }
            if common_grid is None:
                common_grid = grid
                common_resolution = float(resolution)
                common_direction = direction
                reference_point = point
            else:
                if grid != common_grid:
                    raise ValueError("native_raster_grid_mismatch_no_resampling_allowed")
                if not math.isclose(float(resolution), common_resolution, rel_tol=0, abs_tol=0.01):
                    raise ValueError("effective_resolution_mismatch")
                if direction != common_direction:
                    raise ValueError("mixed_orbit_directions_not_comparable")
                if math.hypot(point["x_projected_m"]-reference_point["x_projected_m"],
                              point["y_projected_m"]-reference_point["y_projected_m"]) > 1.0:
                    raise ValueError("pair_reference_points_differ_by_more_than_one_metre")
            target_side = summary.get("target_side_m")
            target_observability = summary.get("target_observability")
            if not finite(target_side) or target_side <= 0:
                raise ValueError("missing_target_side_m")
            if target_side < resolution or target_observability != "adequate_for_internal_summary_only":
                all_target_observable = False
            accepted.append({
                "job_id": result["job_id"], "reference_acquisition_utc": ref_date,
                "secondary_acquisition_utc": sec_date, "los_displacement_file": requested,
                "effective_resolution_m": float(resolution), "target_side_m": float(target_side),
                "target_observability": target_observability, "reference_point": point,
                "pass_direction": direction, "raster_path": str(raster_path)
            })
        except Exception as exc:
            rejected.append({"index": index, "reason": str(exc)})

    network_edges = [(p["reference_acquisition_utc"], p["secondary_acquisition_utc"]) for p in accepted]
    connected, acquisition_count = connected_network(network_edges)
    eligible = (
        not rejected and len(accepted) >= 2 and acquisition_count >= 3 and connected
        and common_grid is not None and reference_point is not None
    )
    return {
        "method_version": "hyp3-insar-los-stack-validation-v1",
        "status": ("eligible_for_context_time_series_only" if eligible and not all_target_observable else "eligible_for_target_and_context_time_series" if eligible else "not_eligible_for_time_series_inversion"),
        "pair_count": len(accepted), "rejected_pair_count": len(rejected),
        "unique_acquisition_count": acquisition_count, "network_connected": connected,
        "common_grid": common_grid, "effective_resolution_m": common_resolution,
        "reference_point": reference_point, "pass_direction": common_direction,
        "target_scale_observable": bool(eligible and all_target_observable),
        "accepted_pairs": accepted, "rejected_pairs": rejected,
        "time_series_inversion_performed": False,
        "scientific_guardrails": [
            "This is a compatibility gate only; no SBAS/PS inversion or deformation trend is calculated.",
            "Only explicitly identified LOS displacement rasters are accepted; phase and coherence are never substituted.",
            "All pairs must share the same native grid, effective resolution, orbit direction and reference point within 1 metre.",
            "No reprojection or resampling is performed.",
            "A connected acquisition network is necessary but not sufficient for a scientifically valid time series.",
            "Atmospheric correction, unwrapping quality, temporal coherence, uncertainty and independent validation remain required.",
            "No underground cavity probability or depth is estimated."
        ],
        "interpretation": "Relative surface LOS displacement only; never direct evidence of a subsurface cavity."
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, help="JSON with pairs [{result_json, product_root, optional los_displacement_file}].")
    parser.add_argument("--output", default="insar-los-stack-validation.json")
    args = parser.parse_args()
    try:
        manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
        result = validate(manifest)
        Path(args.output).write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+"\\n", encoding="utf-8")
        print(json.dumps({"status": result["status"], "pair_count": result["pair_count"],
                          "rejected_pair_count": result["rejected_pair_count"], "output": args.output}))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
