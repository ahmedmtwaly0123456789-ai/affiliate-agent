#!/usr/bin/env python3
"""Extract Prithvi-EO-2.0 tiny-TL contextual embeddings from four HLS S30 scenes.

Requires four chronological, aligned, native-30 m HLS V2 S30 six-band stacks
(B02,B03,B04,B05,B06,B07) and matching single-band Fmask QA rasters.
Cloud, cloud-adjacent, shadow, snow/ice and water pixels are masked. The
result is a contextual representation only, never a cavity or depth result.
"""
import argparse
import datetime as dt
import json
import math
import os
import re
import sys

import numpy as np
import rasterio
import torch
from rasterio.windows import Window
from terratorch.registry import BACKBONE_REGISTRY

from hls_quality_mask import aerosol_histogram, decode_fmask

BANDS = ["B02", "B03", "B04", "B05", "B06", "B07"]
MEAN = np.array([1087., 1342., 1433., 2734., 1958., 1363.], dtype=np.float32)
STD = np.array([2248., 2179., 2178., 1850., 1242., 1049.], dtype=np.float32)
PATCH = 224
MIN_VALID_FRACTION = 0.95
DATE_RE = re.compile(r"\.(\d{7})T\d{6}\.", re.IGNORECASE)
MODEL_ID = "ibm-nasa-geospatial/Prithvi-EO-2.0-tiny-TL"


def acquisition_date(path):
    match = DATE_RE.search(os.path.basename(path))
    if not match:
        raise ValueError(f"Cannot read HLS acquisition date from filename: {os.path.basename(path)}")
    return dt.datetime.strptime(match.group(1), "%Y%j").date()


def validate_file(path):
    if "HLS.S30." not in os.path.basename(path).upper():
        raise ValueError(f"Expected an HLS S30 stack (not L30): {path}")
    with rasterio.open(path) as src:
        if src.count != 6:
            raise ValueError(f"{path}: expected six HLS S30 bands, got {src.count}")
        if src.crs is None:
            raise ValueError(f"{path}: missing CRS")
        if not (math.isclose(abs(src.res[0]), 30, abs_tol=1) and math.isclose(abs(src.res[1]), 30, abs_tol=1)):
            raise ValueError(f"{path}: expected native 30 m pixels, got {src.res}")
        if src.width != PATCH or src.height != PATCH:
            raise ValueError(f"{path}: expected a pre-cropped {PATCH}x{PATCH} context stack")
        descriptions = [x.upper() if x else "" for x in src.descriptions]
        if descriptions != BANDS:
            raise ValueError(f"{path}: band descriptions must be {BANDS}, got {descriptions}")
        return {"path": path, "width": src.width, "height": src.height, "crs": str(src.crs),
                "transform": tuple(src.transform), "nodata": src.nodata,
                "band_descriptions": descriptions, "resolution_m": list(src.res)}


def validate_qa_file(path, reference):
    if "HLS.S30." not in os.path.basename(path).upper() or not os.path.basename(path).upper().endswith(".FMASK.TIF"):
        raise ValueError(f"Expected a matching HLS S30 Fmask QA raster: {path}")
    with rasterio.open(path) as src:
        if src.count != 1:
            raise ValueError(f"{path}: Fmask must be a single-band raster")
        if src.crs is None or str(src.crs) != reference["crs"]:
            raise ValueError(f"{path}: Fmask CRS does not match the reflectance stack")
        if src.width != PATCH or src.height != PATCH:
            raise ValueError(f"{path}: Fmask dimensions do not match the 224x224 stack")
        if tuple(src.transform) != reference["transform"]:
            raise ValueError(f"{path}: Fmask geotransform does not match the reflectance stack")
        if not (math.isclose(abs(src.res[0]), 30, abs_tol=1) and math.isclose(abs(src.res[1]), 30, abs_tol=1)):
            raise ValueError(f"{path}: Fmask must retain the native 30 m grid")
        if not np.issubdtype(np.dtype(src.dtypes[0]), np.integer):
            raise ValueError(f"{path}: Fmask must be integer-valued")
        return {"path": path, "width": src.width, "height": src.height,
                "crs": str(src.crs), "transform": tuple(src.transform),
                "dtype": src.dtypes[0], "nodata": src.nodata}


def validate_stack(paths, qa_paths):
    if len(paths) != 4 or len(qa_paths) != 4:
        raise ValueError("Exactly four HLS S30 reflectance stacks and four matching Fmask files are required.")
    dates = [acquisition_date(path) for path in paths]
    qa_dates = [acquisition_date(path) for path in qa_paths]
    if dates != sorted(dates) or len(set(dates)) != 4:
        raise ValueError("HLS scenes must be unique and chronological.")
    if qa_dates != dates:
        raise ValueError("Fmask QA files must match the reflectance dates in the same order.")
    metadata = [validate_file(path) for path in paths]
    reference = metadata[0]
    for item in metadata[1:]:
        if any(item[key] != reference[key] for key in ("width", "height", "crs", "transform", "resolution_m")):
            raise ValueError("All four HLS scenes must share exactly the same grid, CRS and dimensions.")
    qa_metadata = [validate_qa_file(path, reference) for path in qa_paths]
    return dates, metadata, qa_metadata


def read_context(path, qa_path):
    with rasterio.open(path) as src, rasterio.open(qa_path) as qa_src:
        window = Window(0, 0, PATCH, PATCH)
        raw_masked = src.read(window=window, masked=True).astype(np.float32)
        raw = np.asarray(raw_masked.filled(np.nan), dtype=np.float32)
        valid = np.all(np.isfinite(raw), axis=0)
        valid &= ~np.any(np.ma.getmaskarray(raw_masked), axis=0)
        if src.nodata is not None:
            valid &= np.all(raw != src.nodata, axis=0)

        qa_masked = qa_src.read(1, window=window, masked=True)
        qa_values = np.asarray(qa_masked.filled(255), dtype=np.uint16)
        fmask_clear, aerosol = decode_fmask(qa_values)
        qa_clear = fmask_clear & ~np.ma.getmaskarray(qa_masked)
        valid &= qa_clear

        valid_fraction = float(valid.mean())
        if valid_fraction < MIN_VALID_FRACTION:
            raise ValueError(
                f"{path}: only {valid_fraction:.1%} valid pixels remain after Fmask; "
                f"{MIN_VALID_FRACTION:.0%} is the configured input-quality floor."
            )
        p99 = float(np.percentile(raw[:, valid], 99))
        if p99 < 100 or p99 > 15000:
            raise ValueError(f"{path}: expected HLS scaled reflectance, p99={p99:.1f}")
        normalized = (raw - MEAN[:, None, None]) / STD[:, None, None]
        # Match the official Prithvi inference convention for nodata placeholders.
        normalized[:, ~valid] = 0.0001
        masked_fraction = float(1.0 - qa_clear.mean())
        aerosol_counts = aerosol_histogram(qa_values, valid_mask=valid)
        return normalized, valid_fraction, p99, tuple(src.transform), masked_fraction, aerosol_counts


def pool_feature_array(array, num_features=192):
    """Spatially/temporally pool common TerraTorch feature tensor layouts."""
    values = np.asarray(array)
    if values.ndim == 2 and values.shape[-1] == num_features:
        pooled = values[0]
    elif values.ndim == 3 and values.shape[-1] == num_features:
        pooled = values[0].mean(axis=0)
    elif values.ndim == 3 and values.shape[1] == num_features:
        pooled = values[0].mean(axis=-1)
    elif values.ndim == 4 and values.shape[1] == num_features:
        pooled = values[0].mean(axis=(1, 2))
    elif values.ndim == 4 and values.shape[-1] == num_features:
        pooled = values[0].mean(axis=(0, 1))
    elif values.ndim == 5 and values.shape[1] == num_features:
        pooled = values[0].mean(axis=(1, 2, 3))
    elif values.ndim == 5 and values.shape[2] == num_features:
        pooled = values[0].mean(axis=(0, 2, 3))
    elif values.ndim == 5 and values.shape[-1] == num_features:
        pooled = values[0].mean(axis=(0, 1, 2))
    else:
        raise ValueError(f"Unsupported TerraTorch feature tensor shape {values.shape}; expected a 192-channel feature axis.")
    pooled = np.asarray(pooled, dtype=np.float32).reshape(-1)
    if pooled.shape[0] != num_features or not np.isfinite(pooled).all():
        raise ValueError("Pooled Prithvi embedding has an invalid shape or non-finite values.")
    return pooled


def extract(paths, qa_paths, latitude, longitude, prefix):
    dates, metadata, qa_metadata = validate_stack(paths, qa_paths)
    frames, coverage, p99s, transforms = [], [], [], []
    masked_fractions, aerosol_counts = [], []
    for path, qa_path in zip(paths, qa_paths):
        data, valid_fraction, p99, transform, masked_fraction, histogram = read_context(path, qa_path)
        frames.append(data)
        coverage.append(valid_fraction)
        p99s.append(p99)
        transforms.append(transform)
        masked_fractions.append(masked_fraction)
        aerosol_counts.append(histogram)
    if len(set(transforms)) != 1:
        raise ValueError("HLS context windows do not align across dates.")

    # Shape expected by Prithvi: batch, channels, time, height, width.
    array = np.stack(frames, axis=1)[None, ...].astype(np.float32)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    # Use the exact public TerraTorch model identifier documented by IBM/NASA.
    # The repository config pins the four-frame, six-band, time/location setup.
    model = BACKBONE_REGISTRY.build(MODEL_ID)
    model.eval().to(device)
    image = torch.from_numpy(array).to(device)
    temporal = torch.tensor(
        [[[date.year, date.timetuple().tm_yday - 1] for date in dates]],
        dtype=torch.float32,
        device=device
    )
    location = torch.tensor([[longitude, latitude]], dtype=torch.float32, device=device)
    with torch.inference_mode():
        features = model(image, temporal_coords=temporal, location_coords=location)
    if isinstance(features, dict):
        for key in ("features", "x_norm_patchtokens", "last_hidden_state"):
            if key in features:
                features = features[key]
                break
        else:
            features = list(features.values())[-1]
    if isinstance(features, (tuple, list)):
        features = features[-1]
    if not torch.is_tensor(features):
        raise RuntimeError("TerraTorch did not return a tensor feature representation.")
    feature_array = features.detach().float().cpu().numpy()
    pooled = pool_feature_array(feature_array)
    np.savez_compressed(prefix + ".npz", features=feature_array.astype(np.float32),
                        pooled_embedding=pooled.astype(np.float32))
    result = {
        "status": "contextual_features_extracted",
        "model": MODEL_ID,
        "model_variant": "prithvi_eo_v2_tiny_tl",
        "device": str(device),
        "source": "NASA HLS V2 S30",
        "band_order": BANDS,
        "source_pixel_size_m": 30,
        "patch_pixels": [PATCH, PATCH],
        "patch_ground_footprint_m": [PATCH * 30, PATCH * 30],
        "dates": [date.isoformat() for date in dates],
        "center_latitude": latitude,
        "center_longitude": longitude,
        "valid_pixel_fraction_per_scene": coverage,
        "fmask_masked_fraction_per_scene": masked_fractions,
        "aerosol_level_histogram_per_scene": aerosol_counts,
        "fmask_masked_bits": {
            "1": "cloud", "2": "adjacent_to_cloud_or_shadow", "3": "cloud_shadow",
            "4": "snow_or_ice", "5": "water"
        },
        "aerosol_bits": {"6-7": "reported_as_climatology_low_medium_high_not_hard_masked"},
        "minimum_valid_fraction": MIN_VALID_FRACTION,
        "reflectance_p99_per_scene": p99s,
        "feature_tensor_shape": list(feature_array.shape),
        "pooled_embedding_dimension": int(pooled.shape[0]),
        "outputs": {"features": prefix + ".npz"},
        "input_files": metadata,
        "qa_files": qa_metadata,
        "interpretation": "Contextual representation only; not a cavity probability, underground detection, or depth estimate.",
        "limitations": [
            "224x224 at 30 m covers about 6.72 km x 6.72 km.",
            "A 100 m2 target is far below this input's spatial support and cannot be resolved.",
            "The model is pretrained for general Earth observation, not underground cavity detection.",
            "Feature utility requires independent positive and negative reference sites.",
            "Cloud, cloud-adjacent, shadow, snow/ice and water pixels are masked using HLS V2 Fmask; aerosol classes are reported, not treated as cloud."
        ]
    }
    with open(prefix + ".json", "w", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-manifest", required=True,
                        help="prithvi-input-manifest.json created by prepare-hls-prithvi-stack.py")
    parser.add_argument("--output-prefix", default="prithvi-context")
    args = parser.parse_args()
    try:
        manifest = json.loads(open(args.input_manifest, encoding="utf-8").read())
        if manifest.get("status") != "hls_l30_prithvi_inputs_prepared":
            raise ValueError("Input manifest is not a validated HLS S30 preparation output.")
        data_files = manifest.get("data_files", [])
        qa_files = manifest.get("qa_files", [])
        center = manifest.get("center_wgs84") or {}
        latitude = float(center["latitude"])
        longitude = float(center["longitude"])
        if not math.isfinite(latitude) or not -90 <= latitude <= 90:
            raise ValueError("Invalid latitude in input manifest.")
        if not math.isfinite(longitude) or not -180 <= longitude <= 180:
            raise ValueError("Invalid longitude in input manifest.")
        result = extract(data_files, qa_files, latitude, longitude, args.output_prefix)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "not_run", "error_type": type(exc).__name__,
                          "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
