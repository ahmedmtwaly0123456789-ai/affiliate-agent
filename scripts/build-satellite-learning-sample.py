#!/usr/bin/env python3
"""Package already-prepared, exactly co-registered satellite rasters into traceable NPZ samples.

This adapter performs a pixel-window crop only. It never reprojects, resamples,
interpolates, or claims that output pixels are finer than the source rasters.
"""
import argparse
import datetime as dt
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import Window
from rasterio.warp import transform


def load_config(path):
    config_path = Path(path).resolve()
    config = json.loads(config_path.read_text(encoding="utf-8"))
    scenes = config.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("Config must contain a non-empty scenes list.")
    center = config.get("center_wgs84", {})
    lat, lon = float(center["latitude"]), float(center["longitude"])
    if not math.isfinite(lat) or not -90 <= lat <= 90:
        raise ValueError("Invalid WGS84 latitude.")
    if not math.isfinite(lon) or not -180 <= lon <= 180:
        raise ValueError("Invalid WGS84 longitude.")
    width = int(config.get("patch_width_pixels", 32))
    height = int(config.get("patch_height_pixels", 32))
    if width < 2 or height < 2 or width > 1024 or height > 1024:
        raise ValueError("Patch dimensions must be between 2 and 1024 pixels.")
    modality = config.get("modality")
    allowed = {"sentinel1_slc", "sentinel1_grd", "sentinel2", "hls", "dem", "derived"}
    if modality not in allowed:
        raise ValueError("Unsupported modality.")
    band_names = config.get("band_names")
    if not isinstance(band_names, list) or not band_names or not all(isinstance(x, str) and x for x in band_names):
        raise ValueError("band_names must be a non-empty ordered list.")
    dates = []
    for scene in scenes:
        date = dt.date.fromisoformat(scene["acquisition_date"])
        dates.append(date)
        if not isinstance(scene.get("asset_path"), str) or not scene["asset_path"]:
            raise ValueError("Every scene requires asset_path.")
        if not isinstance(scene.get("source"), str) or not scene["source"]:
            raise ValueError("Every scene requires source provenance.")
        scale = float(scene.get("scale_factor", 1.0))
        if not math.isfinite(scale) or scale == 0:
            raise ValueError("scale_factor must be finite and non-zero.")
    if dates != sorted(dates) or len(set(dates)) != len(dates):
        raise ValueError("Scene dates must be unique and chronological.")
    return config_path, config, lat, lon, width, height, modality, band_names


def resolve(path, base):
    candidate = Path(path)
    return candidate.resolve() if candidate.is_absolute() else (base / candidate).resolve()


def grid_signature(src):
    if src.crs is None:
        raise ValueError("Raster is missing CRS.")
    if src.count < 1:
        raise ValueError("Raster has no bands.")
    if not all(math.isfinite(float(v)) for v in src.transform):
        raise ValueError("Raster transform is not finite.")
    return (src.width, src.height, str(src.crs), tuple(src.transform), tuple(src.res))


def build(config_path, output_dir):
    config_path, config, lat, lon, patch_w, patch_h, modality, band_names = load_config(config_path)
    base = config_path.parent
    output = Path(output_dir).resolve()
    output.mkdir(parents=True, exist_ok=True)
    scenes = config["scenes"]
    signature = None
    raster_paths = []
    for scene in scenes:
        path = resolve(scene["asset_path"], base)
        if not path.is_file():
            raise ValueError(f"Raster asset missing: {path}")
        with rasterio.open(path) as src:
            current = grid_signature(src)
            if src.count != len(band_names):
                raise ValueError(f"{path}: expected {len(band_names)} bands, found {src.count}.")
            if signature is None:
                signature = current
            elif current != signature:
                raise ValueError("All dates must share identical dimensions, CRS, affine transform and native resolution; resampling is prohibited.")
            descriptions = list(src.descriptions)
            if any(descriptions[i] and descriptions[i] != band_names[i] for i in range(len(band_names))):
                raise ValueError(f"{path}: raster band descriptions do not match configured band_names.")
            raster_paths.append(path)
    width, height, crs, affine, resolution = signature
    with rasterio.open(raster_paths[0]) as ref:
        xs, ys = transform("EPSG:4326", ref.crs, [lon], [lat])
        row, col = rasterio.transform.rowcol(ref.transform, xs[0], ys[0])
    left = int(col) - patch_w // 2
    top = int(row) - patch_h // 2
    if left < 0 or top < 0 or left + patch_w > width or top + patch_h > height:
        raise ValueError("Requested AOI context window extends beyond the source raster.")
    window = Window(left, top, patch_w, patch_h)
    cube = np.zeros((len(scenes), len(band_names), patch_h, patch_w), dtype=np.float32)
    valid = np.zeros((len(scenes), patch_h, patch_w), dtype=bool)
    lineage = []
    for index, (scene, path) in enumerate(zip(scenes, raster_paths)):
        scale = float(scene.get("scale_factor", 1.0))
        with rasterio.open(path) as src:
            values = src.read(window=window, masked=True).astype("float32")
            masks = np.ma.getmaskarray(values)
            data = np.asarray(values.filled(0), dtype=np.float32) * scale
            pixel_valid = ~np.any(masks, axis=0) & np.all(np.isfinite(data), axis=0)
            cube[index] = np.where(pixel_valid[None, :, :], data, 0.0)
            valid[index] = pixel_valid
        qa_record = None
        if scene.get("qa_asset_path"):
            qa_path = resolve(scene["qa_asset_path"], base)
            if not qa_path.is_file():
                raise ValueError(f"QA asset missing: {qa_path}")
            with rasterio.open(qa_path) as qa:
                if grid_signature(qa) != signature or qa.count != 1:
                    raise ValueError("QA raster must be single-band and exactly aligned to the data grid.")
                qa_values = qa.read(1, window=window, masked=True)
                qa_valid = ~np.ma.getmaskarray(qa_values)
                if "qa_valid_values" in scene:
                    qa_valid &= np.isin(np.asarray(qa_values), scene["qa_valid_values"])
                if "qa_invalid_values" in scene:
                    qa_valid &= ~np.isin(np.asarray(qa_values), scene["qa_invalid_values"])
                valid[index] &= qa_valid
                cube[index, :, ~valid[index]] = 0.0
            qa_record = {"path": str(qa_path), "valid_values": scene.get("qa_valid_values"),
                         "invalid_values": scene.get("qa_invalid_values")}
        lineage.append({
            "acquisition_date": scene["acquisition_date"],
            "source": scene["source"],
            "asset_path": str(path),
            "qa": qa_record,
            "scale_factor_applied": scale
        })
    sample_id = config.get("sample_id") or hashlib.sha256(
        (str(config.get("split_group", "unknown")) + "|" + "|".join(x["acquisition_date"] for x in lineage)).encode()
    ).hexdigest()[:20]
    asset_name = sample_id + ".npz"
    np.savez_compressed(output / asset_name, x=cube, valid_mask=valid)
    transform_values = list(affine)
    metadata = {
        "schema_version": "1.0",
        "sample_id": sample_id,
        "split_group": config["split_group"],
        "modality": modality,
        "center_wgs84": {"latitude": lat, "longitude": lon},
        "patch_shape_pixels": [patch_h, patch_w],
        "native_pixel_size_crs_units": [abs(float(resolution[0])), abs(float(resolution[1]))],
        "native_crs": crs,
        "source_affine_transform": transform_values,
        "band_order": band_names,
        "tensor_shape": list(cube.shape),
        "valid_pixel_count_by_date": [int(x.sum()) for x in valid],
        "scenes": lineage,
        "interpretation": "Prepared satellite input tensor only; no subsurface target inference."
    }
    (output / (sample_id + ".metadata.json")).write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    manifest_row = {
        "sample_id": sample_id,
        "split_group": config["split_group"],
        "modality": modality,
        "acquisition_date": lineage[-1]["acquisition_date"],
        "asset_path": asset_name,
        "source": ";".join(x["source"] for x in lineage),
        "label": {"type": "none"},
        "metadata_path": sample_id + ".metadata.json",
        "native_crs": crs,
        "native_pixel_size_crs_units": metadata["native_pixel_size_crs_units"],
        "band_order": band_names
    }
    manifest_path = output / "dataset-manifest.jsonl"
    with manifest_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(manifest_row, ensure_ascii=False) + "\n")
    return {"status": "sample_prepared", "sample_id": sample_id, "tensor_shape": list(cube.shape),
            "valid_pixel_count_by_date": metadata["valid_pixel_count_by_date"],
            "manifest": str(manifest_path), "metadata": str(output / (sample_id + ".metadata.json")),
            "scientific_limit": "No underground feature, metal, cavity or depth prediction is produced."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--output-dir", default="data/learning")
    args = parser.parse_args()
    try:
        print(json.dumps(build(args.config, args.output_dir), ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "not_prepared", "error_type": type(exc).__name__,
                          "error": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
