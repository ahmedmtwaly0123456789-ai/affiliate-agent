#!/usr/bin/env python3
"""Fetch a completed HyP3 InSAR job and summarize its GeoTIFF products conservatively."""
import argparse
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import sys
import zipfile

import numpy as np
import rasterio
from rasterio.mask import mask
from rasterio.warp import transform_geom


def safe_extract(zip_path, destination):
    destination = Path(destination).resolve()
    extracted = []
    with zipfile.ZipFile(zip_path) as archive:
        members = archive.infolist()
        for member in members:
            name = PurePosixPath(member.filename)
            if name.is_absolute() or ".." in name.parts:
                raise ValueError("Unsafe path in HyP3 product archive.")
            target = (destination / Path(*name.parts)).resolve()
            if target != destination and destination not in target.parents:
                raise ValueError("Archive member escapes extraction directory.")
        for member in members:
            if member.is_dir():
                continue
            target = destination / Path(*PurePosixPath(member.filename).parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as src, open(target, "wb") as dst:
                while True:
                    block = src.read(1024 * 1024)
                    if not block:
                        break
                    dst.write(block)
            extracted.append(str(target))
    return extracted


def parse_effective_resolution(text_files):
    pattern = re.compile(r"Resolution of output\s*\(m\)\s*[:=]?\s*([0-9]+(?:\.[0-9]+)?)", re.IGNORECASE)
    for path in text_files:
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        match = pattern.search(text)
        if match:
            value = float(match.group(1))
            if math.isfinite(value) and value > 0:
                return value
    return None


def classify_product_raster(path):
    """Classify only ASF-documented filename suffixes; never infer displacement from phase."""
    name = Path(path).name.lower()
    roles = (
        ("_corr.tif", "normalized_coherence", "dimensionless", "0 to 1; higher means greater phase coherence"),
        ("_unw_phase.tif", "unwrapped_interferometric_phase", "radian", "negative toward sensor; positive away from sensor"),
        ("_wrapped_phase.tif", "wrapped_interferometric_phase", "radian", "wrapped between -pi and +pi; not displacement"),
        ("_los_disp.tif", "line_of_sight_displacement", "meter", "positive toward sensor; negative away from sensor"),
        ("_vert_disp.tif", "vertical_displacement", "meter", "positive uplift; negative subsidence; assumes purely vertical motion"),
        ("_lv_theta.tif", "look_vector_elevation_angle", "radian", "look-vector elevation angle"),
        ("_lv_phi.tif", "look_vector_orientation_angle", "radian", "orientation angle measured from east toward north"),
        ("_water_mask.tif", "water_mask", "categorical", "1 land; 0 water"),
        ("_dem.tif", "digital_elevation_model", "meter", "terrain elevation"),
        ("_amp.tif", "amplitude", None, None),
    )
    for suffix, role, units, sign in roles:
        if name.endswith(suffix):
            return {"product_role": role, "units": units, "sign_convention": sign}
    return {"product_role": "unclassified_raster", "units": None, "sign_convention": None}


def parse_pair_metadata(text_files):
    reference_raw = []
    secondary_raw = []
    timestamp_pattern = re.compile(r"(?<!\d)(\d{8})T(\d{6})(?!\d)")
    for path in text_files:
        try:
            content = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in content.splitlines():
            match = re.match(r"\s*Reference Granule\s*[:=]\s*(.*?)\s*$", line, re.IGNORECASE)
            if match and match.group(1):
                reference_raw.append(match.group(1))
            match = re.match(r"\s*Secondary Granule\s*[:=]\s*(.*?)\s*$", line, re.IGNORECASE)
            if match and match.group(1):
                secondary_raw.append(match.group(1))
    def extract(raw_values):
        values = []
        for raw in raw_values:
            for match in timestamp_pattern.finditer(raw):
                token = match.group(1) + "T" + match.group(2)
                iso = f"{token[:4]}-{token[4:6]}-{token[6:8]}T{token[9:11]}:{token[11:13]}:{token[13:15]}Z"
                if iso not in values:
                    values.append(iso)
        return values
    def first_number(pattern, label):
        regex = re.compile(pattern, re.IGNORECASE)
        for path in text_files:
            try:
                content = Path(path).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for line in content.splitlines():
                match = regex.match(line)
                if match:
                    try:
                        value = float(match.group(1))
                    except (TypeError, ValueError):
                        continue
                    if math.isfinite(value):
                        return value
        return None
    def first_text(pattern):
        regex = re.compile(pattern, re.IGNORECASE)
        for path in text_files:
            try:
                content = Path(path).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for line in content.splitlines():
                match = regex.match(line)
                if match and match.group(1).strip():
                    return match.group(1).strip().upper()
        return None
    reference_point = {
        "latitude_wgs84": first_number(r"\\s*Latitude of the reference point \\(WGS84\\)\\s*[:=]\\s*([-+0-9.eE]+)", "lat"),
        "longitude_wgs84": first_number(r"\\s*Longitude of the reference point \\(WGS84\\)\\s*[:=]\\s*([-+0-9.eE]+)", "lon"),
        "x_projected_m": first_number(r"\\s*X coordinate of the reference point in the map projection\\s*[:=]\\s*([-+0-9.eE]+)", "x"),
        "y_projected_m": first_number(r"\\s*Y coordinate of the reference point in the map projection\\s*[:=]\\s*([-+0-9.eE]+)", "y"),
    }
    orbit_metadata = {
        "reference_pass_direction": first_text(r"\\s*Reference Pass Direction\\s*[:=]\\s*(.*?)\\s*$"),
        "secondary_pass_direction": first_text(r"\\s*Secondary Pass Direction\\s*[:=]\\s*(.*?)\\s*$"),
        "reference_orbit_number": first_number(r"\\s*Reference Orbit Number\\s*[:=]\\s*([0-9]+)", "reference orbit"),
        "secondary_orbit_number": first_number(r"\\s*Secondary Orbit Number\\s*[:=]\\s*([0-9]+)", "secondary orbit"),
    }
    return {
        "reference_point": reference_point if any(v is not None for v in reference_point.values()) else None,
        "orbit_metadata": orbit_metadata,
        "reference_granules_raw": reference_raw,
        "secondary_granules_raw": secondary_raw,
        "reference_acquisition_timestamps_utc": extract(reference_raw),
        "secondary_acquisition_timestamps_utc": extract(secondary_raw),
        "timestamp_source": "HyP3 parameter text Reference Granule / Secondary Granule fields",
        "timestamp_note": "Pair timestamps identify the two acquisitions; they are not a single acquisition timestamp."
    }


def parse_bbox(value):
    values = [float(part) for part in value.split(",")]
    if len(values) != 4:
        raise ValueError("bbox must be west,south,east,north in WGS84.")
    west, south, east, north = values
    if not all(math.isfinite(v) for v in values):
        raise ValueError("bbox coordinates must be finite.")
    if west >= east or south >= north or west < -180 or east > 180 or south < -90 or north > 90:
        raise ValueError("Invalid WGS84 bbox coordinates.")
    return values


def bbox_geometry(bbox):
    west, south, east, north = bbox
    return {"type": "Polygon", "coordinates": [[[west, south], [east, south],
            [east, north], [west, north], [west, south]]]}


def summarize_values(values):
    values = np.asarray(values, dtype=np.float64)
    values = values[np.isfinite(values)]
    if not values.size:
        return {"valid_pixel_count": 0, "minimum": None, "maximum": None, "mean": None}
    return {
        "valid_pixel_count": int(values.size),
        "minimum": float(values.min()),
        "maximum": float(values.max()),
        "mean": float(values.mean()),
    }


def read_aoi_values(ds, bbox):
    if ds.crs is None:
        raise ValueError("HyP3 raster has no CRS; AOI statistics cannot be transformed.")
    geom = transform_geom("EPSG:4326", ds.crs, bbox_geometry(bbox))
    try:
        data, _ = mask(ds, [geom], crop=True, filled=False, indexes=1)
    except ValueError as exc:
        if "do not overlap" in str(exc).lower() or "outside" in str(exc).lower():
            return np.array([], dtype=np.float64), 0
        raise
    values = np.asarray(data.compressed(), dtype=np.float64)
    values = values[np.isfinite(values)]
    return values, int(data.size)


def summarize_raster(path, target_bbox=None, context_bbox=None,
                     effective_resolution_m=None, target_side_m=None):
    with rasterio.open(path) as ds:
        valid_count = 0
        total_count = 0
        value_sum = 0.0
        value_min = None
        value_max = None
        below_coherence_threshold = 0
        is_coherence = ("_corr" in Path(path).name.lower() or "coherence" in Path(path).name.lower())
        for _, window in ds.block_windows(1):
            block = ds.read(1, window=window, masked=True)
            values = np.asarray(block.compressed(), dtype=np.float64)
            values = values[np.isfinite(values)]
            total_count += int(block.size)
            if values.size == 0:
                continue
            valid_count += int(values.size)
            value_sum += float(values.sum(dtype=np.float64))
            lo, hi = float(values.min()), float(values.max())
            value_min = lo if value_min is None else min(value_min, lo)
            value_max = hi if value_max is None else max(value_max, hi)
            if is_coherence:
                below_coherence_threshold += int(np.count_nonzero(values < 0.1))
        transform = ds.transform
        projected_metre_grid = bool(
            ds.crs and ds.crs.is_projected and
            str(ds.crs.linear_units).lower() in ("metre", "meter", "metres", "meters")
        )
        pixel_x = abs(float(transform.a)) if projected_metre_grid else None
        pixel_y = abs(float(transform.e)) if projected_metre_grid else None
        result = {
            "file": Path(path).name,
            **classify_product_raster(path),
            "width": ds.width,
            "height": ds.height,
            "crs": str(ds.crs) if ds.crs else None,
            "pixel_spacing_m": [pixel_x, pixel_y],
            "nodata": ds.nodata,
            "valid_pixel_count": valid_count,
            "total_pixel_count": total_count,
            "valid_fraction": valid_count / total_count if total_count else None,
            "minimum": value_min,
            "maximum": value_max,
            "mean": value_sum / valid_count if valid_count else None,
            "coherence_fraction_below_0_1": (
                below_coherence_threshold / valid_count
                if is_coherence and valid_count else None
            ),
            "coherence_note": (
                "0.1 is the documented HyP3 default coherence mask threshold for phase unwrapping; this fraction is descriptive, not a project-specific acceptance threshold."
                if is_coherence else None
            )
        }
        if context_bbox is not None:
            context_values, context_total = read_aoi_values(ds, context_bbox)
            result["context_aoi"] = {
                "bbox_wgs84": context_bbox,
                "raster_pixel_count": context_total,
                **summarize_values(context_values),
            }
        if target_bbox is not None:
            target_values, target_total = read_aoi_values(ds, target_bbox)
            result["target_aoi"] = {
                "bbox_wgs84": target_bbox,
                "raster_pixel_count": target_total,
                "valid_pixel_count": int(target_values.size),
                "observability": (
                    "not_assessable_missing_effective_resolution"
                    if effective_resolution_m is None else
                    "not_observable_at_target_scale"
                    if target_side_m is not None and target_side_m < effective_resolution_m else
                    "limited_context_only"
                    if target_values.size < 9 else
                    "adequate_for_internal_summary_only"
                ),
            }
            target_status = result["target_aoi"]["observability"]
            if target_status == "adequate_for_internal_summary_only":
                result["target_aoi"]["statistics"] = summarize_values(target_values)
            else:
                result["target_aoi"]["statistics"] = None
                result["target_aoi"]["statistics_suppressed_reason"] = (
                    "Target footprint is smaller than the product effective resolution."
                    if target_status == "not_observable_at_target_scale" else
                    "Effective resolution metadata is missing."
                    if target_status == "not_assessable_missing_effective_resolution" else
                    "Fewer than nine valid target pixels; retain counts as limited context only."
                )
        return result


def inspect_products(downloaded_files, target_side_m, target_bbox=None, context_bbox=None):
    extracted = []
    for file_path in downloaded_files:
        suffix = Path(file_path).suffix.lower()
        if zipfile.is_zipfile(file_path):
            destination = Path(file_path).parent / (Path(file_path).stem + "-extracted")
            extracted.extend(safe_extract(file_path, destination))
        elif suffix in (".tif", ".tiff", ".txt", ".md"):
            extracted.append(str(Path(file_path).resolve()))
    text_files = [p for p in extracted if p.lower().endswith((".txt", ".md"))]
    effective_resolution = parse_effective_resolution(text_files)
    pair_metadata = parse_pair_metadata(text_files)
    rasters = []
    for file_path in extracted:
        if file_path.lower().endswith((".tif", ".tiff")):
            rasters.append(summarize_raster(file_path, target_bbox, context_bbox, effective_resolution, target_side_m))
    if target_side_m is None:
        observability = "target_scale_not_assessed"
    elif effective_resolution is None:
        observability = "not_assessable_missing_effective_resolution"
    elif target_side_m < effective_resolution:
        observability = "not_observable_at_target_scale"
    else:
        observability = "context_scale_only_requires_independent_review"
    return {
        "effective_resolution_m": effective_resolution,
        "pair_metadata": pair_metadata,
        "target_side_m": target_side_m,
        "target_bbox_wgs84": target_bbox,
        "context_bbox_wgs84": context_bbox,
        "target_observability": observability,
        "raster_count": len(rasters),
        "rasters": rasters,
        "extracted_file_count": len(extracted),
        "interpretation": "HyP3 InSAR outputs describe line-of-sight surface deformation and coherence. They do not image underground cavities or measure subsurface depth."
    }


def fetch(job_id, token, confirm_download=False, target_side_m=10.0, output_dir="hyp3-results",
          client_factory=None, target_bbox=None, context_bbox=None):
    if confirm_download is not True:
        raise ValueError("Explicit download confirmation is required.")
    if not isinstance(token, str) or not token.strip():
        raise ValueError("EARTHDATA_TOKEN is required.")
    if not isinstance(job_id, str) or not job_id.strip() or len(job_id) > 128:
        raise ValueError("A valid HyP3 job ID is required.")
    if target_bbox is not None:
        target_bbox = parse_bbox(target_bbox) if isinstance(target_bbox, str) else target_bbox
    if context_bbox is not None:
        context_bbox = parse_bbox(context_bbox) if isinstance(context_bbox, str) else context_bbox
    if target_side_m is not None:
        target_side_m = float(target_side_m)
        if not math.isfinite(target_side_m) or target_side_m <= 0:
            raise ValueError("target_side_m must be positive and finite.")
    if client_factory is None:
        from hyp3_sdk import HyP3
        client_factory = lambda token: HyP3(token=token)
    client = client_factory(token)
    job = client.get_job_by_id(job_id)
    status = getattr(job, "status_code", "UNKNOWN")
    if status in ("PENDING", "RUNNING"):
        return {
            "method_version": "hyp3-insar-results-v1",
            "status": "job_not_complete",
            "job_id": job_id,
            "job_status": status,
            "download_performed": False,
            "target_observability": "not_assessed"
        }
    if status == "FAILED":
        return {
            "method_version": "hyp3-insar-results-v1",
            "status": "job_failed",
            "job_id": job_id,
            "job_status": status,
            "download_performed": False,
            "error": "HyP3 reported that the processing job failed."
        }
    if status != "SUCCEEDED":
        raise ValueError("Unexpected HyP3 job status: " + str(status))
    if job.expired():
        return {
            "method_version": "hyp3-insar-results-v1",
            "status": "product_expired",
            "job_id": job_id,
            "job_status": status,
            "download_performed": False
        }
    files = getattr(job, "files", None) or []
    if not files:
        raise ValueError("Succeeded HyP3 job has no downloadable product files.")
    for item in files:
        filename = item.get("filename") if isinstance(item, dict) else None
        if not isinstance(filename, str) or Path(filename).name != filename or filename in ("", ".", ".."):
            raise ValueError("Unsafe or missing product filename in HyP3 response.")
    downloaded = job.download_files(location=output_dir, create=True)
    downloaded_paths = [str(Path(p)) for p in downloaded]
    summary = inspect_products(downloaded_paths, target_side_m, target_bbox, context_bbox)
    return {
        "method_version": "hyp3-insar-results-v1",
        "status": "downloaded_and_summarized",
        "job_id": job_id,
        "job_status": status,
        "download_performed": True,
        "downloaded_file_count": len(downloaded_paths),
        "downloaded_files": [Path(p).name for p in downloaded_paths],
        "product_summary": summary,
        "credits_spent": "not available from job response",
        "scientific_guardrails": [
            "No cavity probability or underground depth is computed.",
            "The product's effective resolution, not just pixel spacing, governs target-scale observability.",
            "Coherence statistics are descriptive and are not a calibrated detection score."
        ]
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--target-side-m", type=float, default=10.0)
    parser.add_argument("--target-bbox", help="Optional target bbox west,south,east,north in WGS84.")
    parser.add_argument("--context-bbox", help="Optional surrounding context bbox west,south,east,north in WGS84.")
    parser.add_argument("--output-dir", default="hyp3-results")
    parser.add_argument("--output", default="hyp3-insar-results.json")
    parser.add_argument("--confirm-download", action="store_true")
    args = parser.parse_args()
    token = os.environ.get("EARTHDATA_TOKEN")
    try:
        result = fetch(args.job_id, token, args.confirm_download, args.target_side_m, args.output_dir,
                       target_bbox=args.target_bbox, context_bbox=args.context_bbox)
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
        print(json.dumps({
            "status": result["status"],
            "job_id": result["job_id"],
            "download_performed": result["download_performed"],
            "output": args.output
        }, ensure_ascii=False))
        return 0
    except Exception as exc:
        message = str(exc)
        if token:
            message = message.replace(token, "[REDACTED]")
        print(json.dumps({"status": "not_downloaded", "error": message}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
