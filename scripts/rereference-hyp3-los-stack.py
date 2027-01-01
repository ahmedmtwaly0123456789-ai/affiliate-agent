#!/usr/bin/env python3
"""Re-reference verified HyP3 LOS displacement maps to one externally verified stable point.

No reference point is selected automatically. This operation only subtracts
the sampled LOS value at the user-supplied common reference pixel.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np
import rasterio
from rasterio.warp import transform


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def resolve_raster(root, filename):
    if not isinstance(filename, str) or Path(filename).name != filename:
        raise ValueError("Raster filenames must be basenames.")
    base = Path(root).resolve()
    path = (base / filename).resolve()
    if path.parent != base or not path.is_file():
        raise ValueError("Raster missing or outside product directory: " + filename)
    return path


def validate_reference(reference):
    if not isinstance(reference, dict):
        raise ValueError("A reviewed common reference point is required.")
    lon, lat = reference.get("longitude_wgs84"), reference.get("latitude_wgs84")
    if not finite(lon) or not finite(lat) or not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise ValueError("Common reference point must be valid WGS84 longitude/latitude.")
    if reference.get("status") != "independently_verified_stable":
        raise ValueError("Common reference point must be independently verified stable.")
    if not isinstance(reference.get("evidence_reference"), str) or not reference["evidence_reference"].strip():
        raise ValueError("An evidence_reference is required for the stable reference point.")
    if not isinstance(reference.get("verification_method"), str) or not reference["verification_method"].strip():
        raise ValueError("A verification_method is required for the stable reference point.")
    return float(lon), float(lat)


def apply_common_reference(manifest, output_dir):
    reference = manifest.get("stable_reference_point")
    lon, lat = validate_reference(reference)
    pairs = manifest.get("pairs")
    if not isinstance(pairs, list) or len(pairs) < 2:
        raise ValueError("At least two completed HyP3 pairs are required.")
    output = Path(output_dir).resolve()
    output.mkdir(parents=True, exist_ok=True)
    accepted, rejected = [], []
    common_grid = None
    common_resolution = None
    common_direction = None
    seen_pairs = set()

    for index, item in enumerate(pairs):
        try:
            result_path = Path(item["result_json"]).resolve()
            result = json.loads(result_path.read_text(encoding="utf-8"))
            if result.get("method_version") != "hyp3-insar-results-v1" or result.get("status") != "downloaded_and_summarized" or result.get("download_performed") is not True:
                raise ValueError("product_not_verified_downloaded_hyp3_result")
            summary = result.get("product_summary") or {}
            pair_meta = summary.get("pair_metadata") or {}
            refs = pair_meta.get("reference_acquisition_timestamps_utc") or []
            secs = pair_meta.get("secondary_acquisition_timestamps_utc") or []
            if len(refs) != 1 or len(secs) != 1 or refs[0] >= secs[0]:
                raise ValueError("missing_or_invalid_pair_acquisition_timestamps")
            pair_key = (refs[0], secs[0])
            if pair_key in seen_pairs:
                raise ValueError("duplicate_interferogram_pair")
            seen_pairs.add(pair_key)
            rasters = summary.get("rasters") or []
            los_candidates = [r.get("file") for r in rasters if r.get("product_role") == "line_of_sight_displacement"]
            coh_candidates = [r.get("file") for r in rasters if r.get("product_role") == "normalized_coherence"]
            los_name = item.get("los_displacement_file") or (los_candidates[0] if len(los_candidates) == 1 else None)
            coh_name = item.get("coherence_file") or (coh_candidates[0] if len(coh_candidates) == 1 else None)
            if los_name not in los_candidates or len(los_candidates) != 1:
                raise ValueError("exactly_one_classified_los_displacement_raster_required")
            if coh_name not in coh_candidates or len(coh_candidates) != 1:
                raise ValueError("exactly_one_classified_coherence_raster_required")
            root = Path(item["product_root"])
            los_path = resolve_raster(root, los_name)
            coh_path = resolve_raster(root, coh_name)
            resolution = summary.get("effective_resolution_m")
            if not finite(resolution) or resolution <= 0:
                raise ValueError("missing_valid_effective_resolution")
            orbit = pair_meta.get("orbit_metadata") or {}
            direction = orbit.get("reference_pass_direction")
            if direction not in ("ASCENDING", "DESCENDING") or orbit.get("secondary_pass_direction") != direction:
                raise ValueError("missing_or_inconsistent_pass_direction")

            with rasterio.open(los_path) as los_ds, rasterio.open(coh_path) as coh_ds:
                if los_ds.crs is None or not los_ds.crs.is_projected:
                    raise ValueError("LOS raster must use a projected CRS.")
                if str(los_ds.crs.linear_units).lower() not in ("metre", "meter", "metres", "meters"):
                    raise ValueError("LOS raster CRS must use metres.")
                if (los_ds.crs != coh_ds.crs or los_ds.transform != coh_ds.transform
                        or los_ds.width != coh_ds.width or los_ds.height != coh_ds.height):
                    raise ValueError("LOS and coherence rasters must have identical native grids.")
                if los_ds.count != 1 or coh_ds.count != 1:
                    raise ValueError("LOS and coherence rasters must be single-band.")
                grid = (los_ds.crs.to_string(), tuple(los_ds.transform), los_ds.width, los_ds.height)
                if common_grid is not None:
                    if grid != common_grid:
                        raise ValueError("native_grid_mismatch_no_resampling_allowed")
                    if not math.isclose(float(resolution), common_resolution, rel_tol=0, abs_tol=0.01):
                        raise ValueError("effective_resolution_mismatch")
                    if direction != common_direction:
                        raise ValueError("mixed_orbit_directions_not_comparable")
                x, y = transform("EPSG:4326", los_ds.crs, [lon], [lat])
                row, col = los_ds.index(x[0], y[0])
                if not (0 <= row < los_ds.height and 0 <= col < los_ds.width):
                    raise ValueError("common_reference_point_outside_product_footprint")
                los_sample = los_ds.read(1, window=((row, row+1), (col, col+1)), masked=True)[0, 0]
                coh_sample = coh_ds.read(1, window=((row, row+1), (col, col+1)), masked=True)[0, 0]
                if np.ma.is_masked(los_sample) or np.ma.is_masked(coh_sample):
                    raise ValueError("common_reference_point_is_nodata_in_los_or_coherence")
                los_value, coherence = float(los_sample), float(coh_sample)
                if not math.isfinite(los_value) or not math.isfinite(coherence):
                    raise ValueError("common_reference_point_has_nonfinite_values")
                if coherence < 0.1:
                    raise ValueError("common_reference_point_coherence_below_hyp3_default_unwrapping_threshold")
                array = los_ds.read(1, masked=True)
                valid = ~np.ma.getmaskarray(array) & np.isfinite(np.asarray(array.filled(np.nan), dtype=np.float64))
                adjusted = np.asarray(array.filled(np.nan), dtype=np.float32) - np.float32(los_value)
                nodata = los_ds.nodata if los_ds.nodata is not None else -9999.0
                adjusted[~valid] = nodata
                output_name = f"pair-{index+1:03d}-common-reference-los.tif"
                output_path = output / output_name
                profile = los_ds.profile.copy()
                profile.update(dtype="float32", count=1, nodata=nodata, compress="deflate")
                with rasterio.open(output_path, "w", **profile) as dst:
                    dst.write(adjusted, 1)
                    dst.update_tags(
                        method_version="hyp3-los-common-reference-v1",
                        source_job_id=result["job_id"],
                        source_los_file=los_name,
                        common_reference_longitude_wgs84=str(lon),
                        common_reference_latitude_wgs84=str(lat),
                        common_reference_los_value_m=str(los_value),
                        reference_coherence=str(coherence),
                        reference_evidence_reference=reference["evidence_reference"],
                        interpretation="relative LOS displacement after subtracting the value at an externally verified stable reference point"
                    )
            digest = hashlib.sha256(output_path.read_bytes()).hexdigest()
            if common_grid is None:
                common_grid, common_resolution, common_direction = grid, float(resolution), direction
            accepted.append({
                "job_id": result["job_id"], "reference_acquisition_utc": refs[0],
                "secondary_acquisition_utc": secs[0], "source_los_file": los_name,
                "source_coherence_file": coh_name, "common_reference_los_value_m": los_value,
                "reference_coherence": coherence, "effective_resolution_m": float(resolution),
                "pass_direction": direction, "output_raster": str(output_path),
                "output_sha256": digest
            })
        except Exception as exc:
            rejected.append({"index": index, "reason": str(exc)})

    eligible = len(accepted) == len(pairs) and len(accepted) >= 2
    return {
        "method_version": "hyp3-los-common-reference-v1",
        "status": "common_reference_applied" if eligible else "partial_or_failed_common_reference",
        "stable_reference_point": {
            "longitude_wgs84": lon, "latitude_wgs84": lat,
            "evidence_reference": reference["evidence_reference"],
            "verification_method": reference["verification_method"],
            "status": reference["status"]
        },
        "pair_count": len(accepted), "rejected_pair_count": len(rejected),
        "common_grid": {
            "crs": common_grid[0], "transform": list(common_grid[1]),
            "width": common_grid[2], "height": common_grid[3]
        } if common_grid else None,
        "effective_resolution_m": common_resolution, "pass_direction": common_direction,
        "pairs": accepted, "rejected_pairs": rejected,
        "scientific_guardrails": [
            "This is a relative reference correction, not an SBAS/PS time-series inversion.",
            "The stable reference point is supplied and independently attested by the operator; no automatic stable point selection occurs.",
            "The point must be valid in both LOS and coherence rasters and have coherence >= 0.1.",
            "Only source LOS displacement rasters are accepted; phase is never converted here.",
            "No resampling or reprojection is performed.",
            "All outputs remain relative to the common reference point and are not absolute ground motion.",
            "No cavity probability or subsurface depth is estimated."
        ]
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output-dir", default="insar-common-reference")
    parser.add_argument("--output", default="insar-common-reference-report.json")
    args = parser.parse_args()
    try:
        manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
        report = apply_common_reference(manifest, args.output_dir)
        Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
        print(json.dumps({"status": report["status"], "pair_count": report["pair_count"],
                          "rejected_pair_count": report["rejected_pair_count"], "output": args.output}))
        return 0 if report["status"] == "common_reference_applied" else 2
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
