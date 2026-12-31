#!/usr/bin/env python3
"""Prepare four aligned NASA HLS S30 dates for Prithvi-EO-2.0.

HLS V2 distributes each reflectance band and Fmask QA as separate COGs.
This adapter crops the same 224x224 native 30 m context window from four
chronological HLS S30 dates, writes six-band stacks plus matching Fmask rasters,
and emits a manifest for extract-prithvi-features.py. No resampling occurs.
"""
import argparse
import datetime as dt
import json
import math
import os
import re
import sys
import urllib.parse
from pathlib import Path

import rasterio
from rasterio.windows import Window
from rasterio.warp import transform

BANDS = ["B02", "B03", "B04", "B05", "B06", "B07"]
PATCH = 224
DATE_RE = re.compile(r"\.(\d{7})T\d{6}\.", re.IGNORECASE)
TILE_RE = re.compile(r"HLS\.S30\.(T\d{2}[A-Z]{3})\.", re.IGNORECASE)


def asset_basename(path):
    parsed = urllib.parse.urlparse(str(path))
    return os.path.basename(parsed.path if parsed.scheme else str(path))


def date_token(path):
    match = DATE_RE.search(asset_basename(path))
    if not match:
        raise ValueError(f"Cannot read HLS acquisition date from {path}")
    return match.group(1)


def validate_scene(scene):
    date = dt.date.fromisoformat(scene["date"])
    band_paths = scene.get("bands")
    if not isinstance(band_paths, dict) or set(band_paths) != set(BANDS):
        raise ValueError("Each scene must provide exactly B02,B03,B04,B05,B06,B07 paths.")
    all_paths = [band_paths[x] for x in BANDS]
    fmask_path = scene.get("fmask")
    if not fmask_path:
        raise ValueError("Every HLS S30 date requires its matching Fmask QA file.")
    for band, path in band_paths.items():
        name = asset_basename(path).upper()
        if not name.startswith("HLS.S30.") or not name.endswith(f".{band}.TIF"):
            raise ValueError(f"{path}: expected an HLS S30 {band} COG; L30 inputs are not accepted.")
        if date_token(path) != date.strftime("%Y%j"):
            raise ValueError(f"{path}: filename acquisition date does not match manifest date.")
    qa_name = os.path.basename(fmask_path).upper()
    if not qa_name.startswith("HLS.S30.") or not qa_name.endswith(".FMASK.TIF"):
        raise ValueError("Fmask path must be the matching HLS S30 Fmask COG.")
    if date_token(fmask_path) != date.strftime("%Y%j"):
        raise ValueError("Fmask acquisition date does not match manifest date.")
    return date, band_paths, fmask_path, all_paths


def grid_signature(src):
    if src.crs is None:
        raise ValueError("HLS input is missing a CRS.")
    if src.count != 1:
        raise ValueError("Each HLS source COG must contain exactly one band.")
    if not (math.isclose(abs(src.res[0]), 30, abs_tol=1) and math.isclose(abs(src.res[1]), 30, abs_tol=1)):
        raise ValueError(f"Expected native 30 m HLS grid, got {src.res}.")
    return (src.width, src.height, str(src.crs), tuple(src.transform), tuple(src.res))


def validate_manifest(manifest):
    scenes = manifest.get("scenes")
    if not isinstance(scenes, list) or len(scenes) != 4:
        raise ValueError("Manifest must contain exactly four HLS S30 scenes.")
    validated = [validate_scene(scene) for scene in scenes]
    dates = [x[0] for x in validated]
    if dates != sorted(dates) or len(set(dates)) != 4:
        raise ValueError("HLS dates must be unique and chronological.")
    reference = None
    tile = None
    for date, band_paths, fmask_path, _ in validated:
        for band in BANDS:
            with rasterio.open(band_paths[band]) as src:
                signature = grid_signature(src)
                if reference is None:
                    reference = signature
                elif signature != reference:
                    raise ValueError("All HLS bands and dates must share exactly the same native grid; no resampling is allowed.")
                match = TILE_RE.search(asset_basename(band_paths[band]))
                if match:
                    if tile is None:
                        tile = match.group(1).upper()
                    elif tile != match.group(1).upper():
                        raise ValueError("All HLS scenes must belong to the same MGRS tile.")
        with rasterio.open(fmask_path) as qa:
            if qa.count != 1 or grid_signature(qa) != reference:
                raise ValueError("Fmask must be a single-band raster on the exact same grid as the reflectance COGs.")
            if not ("int" in qa.dtypes[0] or "uint" in qa.dtypes[0]):
                raise ValueError("Fmask must use an integer data type.")
    return validated, reference, tile or "TILE"


def resolve_asset_path(value, manifest_dir):
    parsed = urllib.parse.urlparse(str(value))
    if parsed.scheme in ("http", "https"):
        if parsed.scheme != "https" or parsed.hostname != "data.lpdaac.earthdatacloud.nasa.gov":
            raise ValueError("Remote HLS assets must use the official HTTPS LP DAAC host.")
        return str(value)
    if parsed.scheme:
        raise ValueError("Unsupported remote asset scheme.")
    path = Path(value)
    return str(path.resolve() if path.is_absolute() else (manifest_dir / path).resolve())


def _prepare_impl(manifest_path, latitude, longitude, output_dir):
    manifest_file = Path(manifest_path).resolve()
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    center = manifest.get("center_wgs84") or {}
    if latitude is None:
        latitude = center.get("latitude")
    if longitude is None:
        longitude = center.get("longitude")
    if latitude is None or longitude is None:
        raise ValueError("Supply center coordinates or include center_wgs84 in the manifest.")
    latitude, longitude = float(latitude), float(longitude)
    if not math.isfinite(latitude) or not -90 <= latitude <= 90:
        raise ValueError("Invalid WGS84 latitude.")
    if not math.isfinite(longitude) or not -180 <= longitude <= 180:
        raise ValueError("Invalid WGS84 longitude.")
    for scene in manifest.get("scenes", []):
        if isinstance(scene.get("bands"), dict):
            scene["bands"] = {
                band: resolve_asset_path(value, manifest_file.parent)
                for band, value in scene["bands"].items()
            }
        if scene.get("fmask"):
            scene["fmask"] = resolve_asset_path(scene["fmask"], manifest_file.parent)
    validated, signature, tile = validate_manifest(manifest)
    width, height, crs, _, _ = signature
    with rasterio.open(validated[0][1]["B02"]) as ref:
        x, y = transform("EPSG:4326", ref.crs, [longitude], [latitude])
        row, col = rasterio.transform.rowcol(ref.transform, x[0], y[0])
    top, left = row - PATCH // 2, col - PATCH // 2
    if top < 0 or left < 0 or top + PATCH > height or left + PATCH > width:
        raise ValueError("Requested centre does not have a complete 224x224 HLS context window.")
    window = Window(left, top, PATCH, PATCH)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    data_files, qa_files, scene_records = [], [], []
    for date, band_paths, fmask_path, _ in validated:
        token = date.strftime("%Y%j") + "T000000"
        stack_path = out_dir / f"HLS.S30.{tile}.{token}.v2.0.stack.tif"
        qa_out_path = out_dir / f"HLS.S30.{tile}.{token}.v2.0.Fmask.tif"
        with rasterio.open(band_paths["B02"]) as reference_band:
            profile = reference_band.profile.copy()
            profile.update(driver="GTiff", width=PATCH, height=PATCH,
                           transform=reference_band.window_transform(window),
                           count=6, compress="deflate", tiled=False)
            profile.pop("blockxsize", None)
            profile.pop("blockysize", None)
            stack = []
            for band in BANDS:
                with rasterio.open(band_paths[band]) as src:
                    stack.append(src.read(1, window=window))
            with rasterio.open(stack_path, "w", **profile) as dst:
                for index, (band, values) in enumerate(zip(BANDS, stack), start=1):
                    dst.write(values, index)
                    dst.set_band_description(index, band)
        with rasterio.open(fmask_path) as qa_src:
            qa_profile = qa_src.profile.copy()
            qa_profile.update(driver="GTiff", width=PATCH, height=PATCH,
                              transform=qa_src.window_transform(window),
                              count=1, compress="deflate", tiled=False)
            qa_profile.pop("blockxsize", None)
            qa_profile.pop("blockysize", None)
            qa_window = qa_src.read(1, window=window)
            with rasterio.open(qa_out_path, "w", **qa_profile) as qa_dst:
                qa_dst.write(qa_window, 1)
                qa_dst.set_band_description(1, "Fmask")
        data_files.append(str(stack_path))
        qa_files.append(str(qa_out_path))
        scene_records.append({
            "date": date.isoformat(),
            "stack": str(stack_path),
            "fmask": str(qa_out_path),
            "source_bands": band_paths,
            "source_fmask": fmask_path,
            "valid_grid": [PATCH, PATCH],
            "native_pixel_size_m": 30
        })
    output_manifest = {
        "status": "hls_s30_prithvi_inputs_prepared",
        "source": "NASA HLS V2 S30",
        "center_wgs84": {"latitude": latitude, "longitude": longitude},
        "context_pixels": [PATCH, PATCH],
        "context_footprint_m": [PATCH * 30, PATCH * 30],
        "band_order": BANDS,
        "qa_layer": "HLS V2 Fmask",
        "data_files": data_files,
        "qa_files": qa_files,
        "scenes": scene_records,
        "interpretation": "Prepared model inputs only; no underground feature inference."
    }
    out_path = out_dir / "prithvi-input-manifest.json"
    out_path.write_text(json.dumps(output_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return output_manifest


def prepare(manifest_path, latitude=None, longitude=None, output_dir="prithvi-inputs"):
    token = os.environ.get("EARTHDATA_TOKEN")
    options = {
        "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
        "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
        "GDAL_HTTP_MAX_RETRY": "3",
        "GDAL_HTTP_RETRY_DELAY": "2"
    }
    if token:
        options["GDAL_HTTP_HEADERS"] = f"Authorization: Bearer {token}"
    with rasterio.Env(**options):
        return _prepare_impl(manifest_path, latitude, longitude, output_dir)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, help="JSON manifest containing four HLS S30 dates and their six band paths plus Fmask.")
    parser.add_argument("--center-lat", type=float)
    parser.add_argument("--center-lon", type=float)
    parser.add_argument("--output-dir", default="prithvi-inputs")
    args = parser.parse_args()
    try:
        result = prepare(args.manifest, args.center_lat, args.center_lon, args.output_dir)
        print(json.dumps({"status": result["status"], "data_files": len(result["data_files"]),
                          "manifest": str(Path(args.output_dir) / "prithvi-input-manifest.json")}))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "not_prepared", "error_type": type(exc).__name__,
                          "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
