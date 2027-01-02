#!/usr/bin/env python3
"""Read bounded native-grid Sentinel-2 COG windows into traceable NPZ learning samples.

SAS credentials are requested at runtime and kept only in memory. They are never written to
reports, logs, manifests, model artifacts or Git. Spectral bands remain at native 10 m;
the 20 m SCL categorical QA layer is nearest-neighbour mapped only to construct a validity
mask, never treated as 10 m spectral information.
"""
import argparse
import hashlib
import json
import math
import os
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit

import numpy as np
import rasterio
import requests
from rasterio.enums import Resampling
from rasterio.windows import Window, bounds as window_bounds, from_bounds
from rasterio.warp import transform, transform_bounds


def _load_evidence_tier():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "evidence_tier", Path(__file__).resolve().parent / "evidence_tier.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


EVIDENCE_TIER = _load_evidence_tier()

COLLECTION = "sentinel-2-l2a"
TOKEN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/token/" + COLLECTION
BANDS = ("B02", "B03", "B04", "B08")
VALID_SCL_CLASSES = (2, 4, 5, 6)
MAX_COG_WINDOW_PIXELS = 256 * 256
REMOTE_GDAL_OPTIONS = {
    "GDAL_HTTP_TIMEOUT": "30",
    "GDAL_HTTP_MAX_RETRY": "2",
    "GDAL_HTTP_RETRY_DELAY": "1",
    "GDAL_HTTP_MAX_TOTAL_CONNECTIONS": "4",
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
}


def validate_qa_read_window(window, source_width, source_height, out_height, out_width):
    """Fail closed on malformed or unexpectedly large SCL source windows."""
    values = (window.col_off, window.row_off, window.width, window.height)
    if not all(math.isfinite(float(value)) for value in values):
        raise ValueError("scl_window_geometry_invalid")
    if window.width < 1 or window.height < 1:
        raise ValueError("scl_window_empty")
    if (window.col_off < 0 or window.row_off < 0
            or window.col_off + window.width > source_width
            or window.row_off + window.height > source_height):
        raise ValueError("scl_window_outside_source_bounds")
    # Permit generous projection/rounding differences while bounding remote reads.
    if (window.width > out_width * 4 or window.height > out_height * 4
            or window.width * window.height > out_height * out_width * 16):
        raise ValueError("scl_window_exceeds_safe_read_limit")
    return True


def load_config(path):
    config_path = Path(path).resolve()
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    center = cfg.get("center_wgs84", {})
    lat, lon = float(center["latitude"]), float(center["longitude"])
    if not math.isfinite(lat) or not -90 <= lat <= 90 or not math.isfinite(lon) or not -180 <= lon <= 180:
        raise ValueError("invalid_wgs84_center")
    width, height = int(cfg.get("patch_width_pixels", 32)), int(cfg.get("patch_height_pixels", 32))
    if not 2 <= width <= 256 or not 2 <= height <= 256:
        raise ValueError("patch_dimensions_must_be_2_to_256_pixels")
    for key in ("target_width_m", "target_height_m"):
        try:
            value = float(cfg.get(key, 10.0))
        except (TypeError, ValueError, OverflowError):
            raise ValueError(key + "_must_be_numeric")
        if not math.isfinite(value) or not 1.0 <= value <= 1000.0:
            raise ValueError(key + "_must_be_between_1_and_1000")
        cfg[key] = value
    for key in ("reflectance_scale_factor", "reflectance_offset"):
        if key in cfg:
            try:
                value = float(cfg[key])
            except (TypeError, ValueError, OverflowError):
                raise ValueError(key + "_must_be_numeric")
            valid = math.isfinite(value) and (0.0 < value <= 1.0 if key == "reflectance_scale_factor" else -1.0 <= value <= 1.0)
            if not valid:
                raise ValueError(key + "_outside_plausible_range")
    quality_values = {}
    for key, default in (("reflectance_min_value", -0.2), ("reflectance_max_value", 1.6),
                         ("max_out_of_range_fraction", 0.05), ("minimum_valid_pixel_fraction", 0.25)):
        try:
            quality_values[key] = float(cfg.get(key, default))
        except (TypeError, ValueError, OverflowError):
            raise ValueError("quality_" + key + "_must_be_numeric")
        if not math.isfinite(quality_values[key]):
            raise ValueError("quality_" + key + "_must_be_finite")
    if quality_values["reflectance_min_value"] >= quality_values["reflectance_max_value"]:
        raise ValueError("quality_reflectance_bounds_invalid")
    for key in ("max_out_of_range_fraction", "minimum_valid_pixel_fraction"):
        if not 0.0 <= quality_values[key] <= 1.0:
            raise ValueError("quality_" + key + "_must_be_0_to_1")
        if key == "minimum_valid_pixel_fraction" and quality_values[key] == 0.0:
            raise ValueError("quality_minimum_valid_pixel_fraction_must_be_positive")
    group = cfg.get("split_group")
    if not isinstance(group, str) or not group.strip():
        raise ValueError("split_group_required_and_must_be_nonempty")
    candidates = Path(cfg["candidate_report"])
    if not candidates.is_absolute():
        candidates = config_path.parent / candidates
    if not candidates.is_file():
        raise ValueError("candidate_report_missing")
    output = Path(cfg.get("output_dir", "samples"))
    if not output.is_absolute():
        output = config_path.parent / output
    return config_path, cfg, lat, lon, width, height, group, candidates.resolve(), output.resolve()


def request_sas_token(session=None):
    session = session or requests.Session()
    response = session.get(TOKEN_URL, timeout=30)
    response.raise_for_status()
    payload = response.json()
    token = payload.get("token")
    if not isinstance(token, str) or not token.strip():
        raise ValueError("planetary_computer_token_response_invalid")
    return token.lstrip("?"), payload.get("msft:expiry")


def signed_href(href, token):
    """Sign only unsigned Sentinel-2 L2A assets from the documented blob container."""
    parts = urlsplit(href)
    try:
        port = parts.port
    except ValueError as exc:
        raise ValueError("asset_href_invalid_port") from exc
    decoded_path = parts.path
    # Decode repeatedly so encoded dot-segments and encoded separators cannot bypass
    # the container boundary before GDAL/libcurl normalizes the request path.
    for _ in range(5):
        next_path = unquote(decoded_path)
        if next_path == decoded_path:
            break
        decoded_path = next_path
    path_segments = decoded_path.replace("\\\\", "/").split("/")
    if (parts.scheme != "https" or parts.hostname != "sentinel2l2a01.blob.core.windows.net"
            or port not in (None, 443) or parts.username or parts.password
            or parts.query or parts.fragment or not parts.path.startswith("/sentinel2-l2/")
            or "\\\\" in decoded_path or any(segment in (".", "..") for segment in path_segments)):
        raise ValueError("asset_href_must_be_unsigned_sentinel2_blob_url")
    if (not isinstance(token, str) or not token.strip()
            or any(char in token for char in "\r\n?#")):
        raise ValueError("planetary_computer_token_invalid")
    return urlunsplit((parts.scheme, parts.netloc, parts.path, token.strip().lstrip("?"), ""))


def read_scl_validity(href, token, source_crs, source_transform, window, out_height, out_width):
    signed = signed_href(href, token)
    with rasterio.Env(**REMOTE_GDAL_OPTIONS):
        with rasterio.open(signed) as src:
            if src.count < 1 or src.crs is None:
                raise ValueError("scl_asset_missing_grid")
            left, bottom, right, top = window_bounds(window, source_transform)
            bounds = transform_bounds(source_crs, src.crs, left, bottom, right, top, densify_pts=11)
            if not all(math.isfinite(float(value)) for value in bounds):
                raise ValueError("scl_window_geometry_invalid")
            qa_window = from_bounds(*bounds, transform=src.transform).round_offsets().round_lengths()
            validate_qa_read_window(qa_window, src.width, src.height, out_height, out_width)
            values = src.read(
                1, window=qa_window,
                out_shape=(out_height, out_width),
                resampling=Resampling.nearest,
                masked=True,
            )
            raw = np.asarray(values.filled(0))
            valid = ~np.ma.getmaskarray(values) & np.isin(raw, VALID_SCL_CLASSES)
            return valid, {
                "asset_native_resolution": [abs(float(x)) for x in src.res],
                "source_window_pixels": [int(qa_window.width), int(qa_window.height)],
                "resampling": "nearest_neighbor_for_categorical_QA_mask_only",
                "valid_scl_classes": list(VALID_SCL_CLASSES),
                "excluded_scl_classes": "all others including no-data, saturated, cloud-shadow, cloud, cirrus and snow",
            }


def scene_id(item):
    return item.get("item_id") or item.get("id")


BAND_ID_BY_NAME = {"B02": "1", "B03": "2", "B04": "3", "B08": "7"}


def parse_product_reflectance_calibration(xml_text, processing_baseline):
    """Read authoritative BOA quantification and per-band offsets from product metadata."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError("product_metadata_xml_invalid") from exc

    def local_name(element):
        return element.tag.rsplit("}", 1)[-1]

    quantification = None
    offsets = {}
    for element in root.iter():
        name = local_name(element)
        if name == "BOA_QUANTIFICATION_VALUE" and element.text:
            quantification = element.text.strip()
        elif name == "BOA_ADD_OFFSET" and element.text:
            band_id = element.attrib.get("band_id")
            if band_id is not None:
                offsets[str(band_id)] = element.text.strip()

    try:
        quantification = float(quantification)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("product_metadata_boa_quantification_missing")
    if not math.isfinite(quantification) or quantification <= 0:
        raise ValueError("product_metadata_boa_quantification_invalid")

    try:
        baseline = float(str(processing_baseline).replace("_", "."))
    except (TypeError, ValueError, OverflowError):
        raise ValueError("product_metadata_processing_baseline_missing")
    if not math.isfinite(baseline) or baseline <= 0:
        raise ValueError("product_metadata_processing_baseline_invalid")
    if baseline >= 4.0 and any(band_id not in offsets for band_id in BAND_ID_BY_NAME.values()):
        raise ValueError("product_metadata_boa_offset_missing_for_required_band")

    calibration = {}
    for band, band_id in BAND_ID_BY_NAME.items():
        raw_offset = offsets.get(band_id, "0")
        try:
            offset_dn = float(raw_offset)
        except (TypeError, ValueError, OverflowError):
            raise ValueError("product_metadata_boa_offset_invalid")
        if not math.isfinite(offset_dn):
            raise ValueError("product_metadata_boa_offset_invalid")
        calibration[band] = {
            "scale": 1.0 / quantification,
            "offset": offset_dn / quantification,
            "scale_source": "product_metadata_boa_quantification",
            "offset_source": "product_metadata_boa_add_offset",
        }
    return calibration


def fetch_product_reflectance_calibration(item, token, session):
    """Fetch the unsigned product-metadata asset through the in-memory Planetary Computer SAS."""
    metadata_asset = item.get("product_metadata")
    if not isinstance(metadata_asset, dict) or not isinstance(metadata_asset.get("href"), str):
        raise ValueError("candidate_missing_product_metadata_asset")
    response = session.get(signed_href(metadata_asset["href"], token), timeout=30)
    response.raise_for_status()
    return parse_product_reflectance_calibration(
        response.text, item.get("processing_baseline")
    )


def resolve_reflectance_calibration(asset, cfg, band, product_calibration=None):
    """Prefer complete STAC calibration, then ESA product metadata, then explicit private config."""
    raster_bands = asset.get("raster:bands")
    metadata = raster_bands[0] if isinstance(raster_bands, list) and raster_bands and isinstance(raster_bands[0], dict) else {}
    result = {}
    complete_stac = metadata.get("scale") is not None and metadata.get("offset") is not None
    for field, config_key, low, high in (
        ("scale", "reflectance_scale_factor", 0.0, 1.0),
        ("offset", "reflectance_offset", -1.0, 1.0),
    ):
        if complete_stac:
            raw, source = metadata[field], "stac_raster_bands"
        elif product_calibration and band in product_calibration:
            raw, source = product_calibration[band][field], product_calibration[band][field + "_source"]
        else:
            if config_key not in cfg:
                raise ValueError("reflectance_" + field + "_missing_for_" + band)
            raw, source = cfg[config_key], "explicit_config_fallback"
        try:
            value = float(raw)
        except (TypeError, ValueError, OverflowError):
            raise ValueError("reflectance_" + field + "_invalid_for_" + band)
        valid = math.isfinite(value) and (low < value <= high if field == "scale" else low <= value <= high)
        if not valid:
            raise ValueError("reflectance_" + field + "_outside_plausible_range_for_" + band)
        result[field] = value
        result[field + "_source"] = source
    return result




def validate_reflectance_quality(cube, valid_mask, cfg):
    """Apply conservative surface-reflectance sanity gates; not a geology classifier."""
    cube = np.asarray(cube, dtype=np.float32)
    mask = np.asarray(valid_mask, dtype=bool).copy()
    if cube.ndim != 4 or mask.ndim != 3 or cube.shape[0] != mask.shape[0] or cube.shape[2:] != mask.shape[1:]:
        raise ValueError("quality_tensor_and_mask_shapes_incompatible")
    lower = float(cfg.get("reflectance_min_value", -0.2))
    upper = float(cfg.get("reflectance_max_value", 1.6))
    max_bad_fraction = float(cfg.get("max_out_of_range_fraction", 0.05))
    min_valid_fraction = float(cfg.get("minimum_valid_pixel_fraction", 0.25))
    if not all(math.isfinite(x) for x in (lower, upper, max_bad_fraction, min_valid_fraction)):
        raise ValueError("quality_thresholds_must_be_finite")
    if lower >= upper or not 0 <= max_bad_fraction <= 1 or not 0 < min_valid_fraction <= 1:
        raise ValueError("quality_thresholds_invalid")
    height, width = mask.shape[1:]
    reports = []
    for time_index in range(cube.shape[0]):
        initial = mask[time_index].copy()
        initial_count = int(initial.sum())
        if initial_count == 0:
            raise ValueError("no_valid_pixels_after_spectral_and_SCL_masks")
        combined = initial.copy()
        band_reports = {}
        for channel_index, band in enumerate(BANDS):
            values = cube[time_index, channel_index]
            in_range = np.isfinite(values) & (values >= lower) & (values <= upper)
            bad_count = int((initial & ~in_range).sum())
            bad_fraction = bad_count / initial_count
            if bad_fraction > max_bad_fraction:
                raise ValueError("reflectance_out_of_range_fraction_exceeds_limit")
            combined &= in_range
            band_reports[band] = {
                "out_of_range_pixel_count": bad_count,
                "out_of_range_fraction_of_pre_quality_valid_pixels": bad_fraction,
            }
        valid_count = int(combined.sum())
        valid_fraction = valid_count / float(height * width)
        if valid_fraction < min_valid_fraction:
            raise ValueError("valid_pixel_fraction_below_minimum")
        for channel_index, band in enumerate(BANDS):
            selected = cube[time_index, channel_index][combined]
            band_reports[band]["percentiles"] = {
                "p02": float(np.percentile(selected, 2)),
                "p50": float(np.percentile(selected, 50)),
                "p98": float(np.percentile(selected, 98)),
            }
            band_reports[band]["minimum"] = float(selected.min())
            band_reports[band]["maximum"] = float(selected.max())
        mask[time_index] = combined
        reports.append({
            "valid_pixel_count_before_reflectance_gate": initial_count,
            "valid_pixel_count_after_reflectance_gate": valid_count,
            "valid_pixel_fraction_of_patch": valid_fraction,
            "bands": band_reports,
        })
    return mask, {
        "status": "passed",
        "reflectance_bounds": [lower, upper],
        "maximum_out_of_range_fraction_per_band": max_bad_fraction,
        "minimum_valid_pixel_fraction_per_acquisition": min_valid_fraction,
        "scene_reports": reports,
        "interpretation_limit": "Broad numerical sanity screening only; not atmospheric validation, land-cover validation or subsurface evidence.",
    }



def target_footprint_pixel_mask(height, width, corners):
    """Return native-grid pixel centres geometrically inside the target polygon."""
    if not isinstance(corners, (list, tuple)) or len(corners) != 4:
        raise ValueError("target_footprint_polygon_invalid")
    points = [(float(point[0]), float(point[1])) for point in corners]
    if not all(math.isfinite(value) for point in points for value in point):
        raise ValueError("target_footprint_polygon_invalid")
    rows, cols = np.indices((int(height), int(width)), dtype=np.float64)
    px, py = cols + 0.5, rows + 0.5
    inside = np.zeros((int(height), int(width)), dtype=bool)
    for index in range(len(points)):
        x1, y1 = points[index]
        x2, y2 = points[(index + 1) % len(points)]
        if y1 == y2:
            continue
        crossing = ((y1 > py) != (y2 > py)) & (
            px < (x2 - x1) * (py - y1) / (y2 - y1) + x1
        )
        inside ^= crossing
    return inside


def count_valid_pixels_inside_target(valid_mask, corners):
    """Count valid native-resolution pixel centres inside target for each acquisition."""
    mask = np.asarray(valid_mask, dtype=bool)
    if mask.ndim != 3:
        raise ValueError("target_footprint_valid_mask_shape_invalid")
    footprint = target_footprint_pixel_mask(mask.shape[1], mask.shape[2], corners)
    return [int(np.count_nonzero(scene_mask & footprint)) for scene_mask in mask]


def enforce_minimum_target_pixels(valid_mask, corners, minimum=9):
    counts = count_valid_pixels_inside_target(valid_mask, corners)
    if not counts or any(count < int(minimum) for count in counts):
        if int(minimum) == 9:
            raise ValueError("target_footprint_has_fewer_than_9_valid_native_pixels")
        raise ValueError("target_footprint_below_minimum_evidence_tier")
    return counts


def build_target_context_geometry(center_x, center_y, crs, affine, window,
                                  patch_width, patch_height, target_width_m, target_height_m):
    """Describe a metric target footprint inside a larger native-pixel context window.

    Geometry bookkeeping only; it does not create a target label or imply subsurface visibility.
    """
    if not crs.is_projected:
        raise ValueError("target_geometry_requires_projected_crs")
    try:
        unit_name, meters_per_unit = crs.linear_units_factor
        meters_per_unit = float(meters_per_unit)
    except (AttributeError, TypeError, ValueError, OverflowError):
        raise ValueError("target_geometry_projected_unit_unavailable")
    if not math.isfinite(meters_per_unit) or meters_per_unit <= 0:
        raise ValueError("target_geometry_projected_unit_invalid")
    half_x = float(target_width_m) / (2.0 * meters_per_unit)
    half_y = float(target_height_m) / (2.0 * meters_per_unit)
    corners = [(center_x-half_x, center_y-half_y), (center_x+half_x, center_y-half_y),
               (center_x+half_x, center_y+half_y), (center_x-half_x, center_y+half_y)]
    inverse = ~affine
    relative = [[float((inverse @ point)[0] - window.col_off),
                 float((inverse @ point)[1] - window.row_off)] for point in corners]
    cols, rows = [v[0] for v in relative], [v[1] for v in relative]
    bounds = [min(cols), min(rows), max(cols), max(rows)]
    tolerance = 1e-7
    if bounds[0] < -tolerance or bounds[1] < -tolerance or bounds[2] > patch_width+tolerance or bounds[3] > patch_height+tolerance:
        raise ValueError("target_footprint_outside_context_window")
    return {"geometry_type": "axis_aligned_metric_rectangle_in_projected_crs",
            "center_projected_crs_units": [float(center_x), float(center_y)],
            "projected_crs_linear_unit": unit_name, "meters_per_projected_crs_unit": meters_per_unit,
            "target_width_m": float(target_width_m), "target_height_m": float(target_height_m),
            "bounds_projected_crs_units": [float(center_x-half_x), float(center_y-half_y),
                                           float(center_x+half_x), float(center_y+half_y)],
            "corner_pixel_coordinates_relative_to_context": relative,
            "pixel_bounds_relative_to_context": bounds,
            "nominal_target_pixel_span": [bounds[2]-bounds[0], bounds[3]-bounds[1]],
            "interpretation": "Geometry only; not a resolved target, detection, or depth estimate."}

def ingest(config_path, session=None):
    # Reuse one HTTP session for the SAS token and every metadata/asset request.
    # Passing None onward would make product-metadata retrieval call .get() on None.
    session = session or requests.Session()
    config_path, cfg, lat, lon, patch_w, patch_h, group, candidate_path, output = load_config(config_path)
    candidates = json.loads(candidate_path.read_text(encoding="utf-8"))
    scenes = candidates.get("scenes")
    tile = candidates.get("selected_mgrs_tile")
    if not isinstance(scenes, list) or not scenes or not tile:
        raise ValueError("candidate_report_has_no_selected_tile_scenes")
    if len(scenes) > 24:
        raise ValueError("scene_count_exceeds_24_scene_safety_cap")
    token, expiry = request_sas_token(session)
    output.mkdir(parents=True, exist_ok=True)
    manifest = output / "dataset-manifest.jsonl"
    existing = set()
    if manifest.exists():
        for line in manifest.read_text(encoding="utf-8").splitlines():
            if line.strip():
                existing.add(json.loads(line).get("sample_id"))
    cube_scenes, validity, lineage = [], [], []
    grid = None
    reference_window = None
    reference_crs = None
    reference_transform = None
    reference_resolution = None
    for item in scenes:
        item_assets = item.get("assets", {})
        if any(not isinstance(item_assets.get(name), dict) or not item_assets[name].get("href") for name in BANDS):
            raise ValueError("candidate_missing_required_10m_band")
        if not isinstance(item_assets.get("SCL"), dict) or not item_assets["SCL"].get("href"):
            raise ValueError("candidate_missing_SCL_cloud_quality_asset")
        product_calibration = fetch_product_reflectance_calibration(item, token, session)
        bands = []
        band_masks = []
        band_calibrations = {}
        current_grid = None
        current_window = None
        for band in BANDS:
            href = signed_href(item_assets[band]["href"], token)
            with rasterio.Env(**REMOTE_GDAL_OPTIONS):
                with rasterio.open(href) as src:
                    if src.crs is None or src.count < 1:
                        raise ValueError("spectral_asset_missing_crs_or_band")
                    if current_grid is None:
                        current_grid = (src.width, src.height, str(src.crs), tuple(src.transform), tuple(src.res))
                        xs, ys = transform("EPSG:4326", src.crs, [lon], [lat])
                        row, col = rasterio.transform.rowcol(src.transform, xs[0], ys[0])
                        current_window = Window(int(col) - patch_w // 2, int(row) - patch_h // 2, patch_w, patch_h)
                        if current_window.col_off < 0 or current_window.row_off < 0 or current_window.col_off + patch_w > src.width or current_window.row_off + patch_h > src.height:
                            raise ValueError("requested_patch_outside_source_scene")
                        if current_window.width * current_window.height > MAX_COG_WINDOW_PIXELS:
                            raise ValueError("spectral_window_exceeds_safe_read_limit")
                    elif current_grid != (src.width, src.height, str(src.crs), tuple(src.transform), tuple(src.res)):
                        raise ValueError("spectral_bands_do_not_share_identical_native_grid")
                    values = src.read(1, window=current_window, masked=True)
                    data = np.asarray(values.filled(0), dtype=np.float32)
                    calibration = resolve_reflectance_calibration(item_assets[band], cfg, band, product_calibration)
                    band_calibrations[band] = calibration
                    data = data * calibration["scale"] + calibration["offset"]
                    mask = ~np.ma.getmaskarray(values) & np.isfinite(data)
                    bands.append(np.where(mask, data, 0.0))
                    band_masks.append(mask)
        if grid is None:
            grid = current_grid
            reference_window = current_window
            reference_crs = str(current_grid[2])
            reference_transform = rasterio.Affine(*current_grid[3][:6])
            reference_resolution = current_grid[4]
        elif current_grid != grid or current_window != reference_window:
            raise ValueError("acquisitions_do_not_share_exact_native_grid_and_pixel_window")
        spectral_valid = np.logical_and.reduce(band_masks)
        scl_valid, scl_info = read_scl_validity(
            item_assets["SCL"]["href"], token, current_grid[2], reference_transform,
            current_window, patch_h, patch_w
        )
        pixel_valid = spectral_valid & scl_valid
        stack = np.stack(bands, axis=0)
        stack[:, ~pixel_valid] = 0.0
        cube_scenes.append(stack)
        validity.append(pixel_valid)
        lineage.append({
            "item_id": scene_id(item),
            "acquisition_date": item.get("acquisition_date"),
            "acquisition_datetime": item.get("acquisition_datetime"),
            "mgrs_tile": item.get("mgrs_tile"),
            "cloud_cover_percent_scene_level": item.get("cloud_cover_percent"),
            "source": "Microsoft Planetary Computer Sentinel-2 L2A STAC",
            "band_order": list(BANDS),
            "reflectance_calibration_by_band": band_calibrations,
            "pixel_cloud_mask": scl_info,
            "valid_pixel_count": int(pixel_valid.sum()),
        })
    if len(cube_scenes) < int(cfg.get("minimum_scenes", 3)):
        raise ValueError("insufficient_acquisitions_for_temporal_sample")
    dates = [str(x["acquisition_date"]) for x in lineage]
    if any(not x or x == "None" for x in dates) or dates != sorted(set(dates)):
        raise ValueError("scene_dates_must_be_unique_and_chronological")
    cube = np.stack(cube_scenes, axis=0).astype(np.float32)
    mask = np.stack(validity, axis=0).astype(bool)
    center_x_values, center_y_values = transform("EPSG:4326", reference_crs, [lon], [lat])
    target_context_geometry = build_target_context_geometry(
        center_x_values[0], center_y_values[0], rasterio.crs.CRS.from_string(reference_crs),
        reference_transform, reference_window, patch_w, patch_h,
        cfg["target_width_m"], cfg["target_height_m"])
    mask, quality_report = validate_reflectance_quality(cube, mask, cfg)
    minimum_evidence_tier = str(cfg.get("minimum_evidence_tier", "A"))
    minimum_target_pixels = EVIDENCE_TIER.minimum_pixels_for_tier(minimum_evidence_tier)
    target_valid_pixel_counts = enforce_minimum_target_pixels(
        mask, target_context_geometry["corner_pixel_coordinates_relative_to_context"], minimum_target_pixels
    )
    sample_evidence_tier = EVIDENCE_TIER.lowest_tier(target_valid_pixel_counts)
    for time_index in range(cube.shape[0]):
        cube[time_index, :, ~mask[time_index]] = 0.0
        lineage[time_index]["valid_pixel_count_before_reflectance_gate"] = quality_report["scene_reports"][time_index]["valid_pixel_count_before_reflectance_gate"]
        lineage[time_index]["valid_pixel_count"] = int(mask[time_index].sum())
        lineage[time_index]["reflectance_quality"] = quality_report["scene_reports"][time_index]
    if not mask.any():
        raise ValueError("no_valid_pixels_after_spectral_and_SCL_masks")
    sample_id = hashlib.sha256((group + "|" + tile + "|" + "|".join(dates) + "|" +
                                f"{lat:.7f},{lon:.7f}|{patch_w}x{patch_h}|{cfg['target_width_m']}x{cfg['target_height_m']}").encode()).hexdigest()[:24]
    if sample_id in existing:
        return {"status": "already_ingested", "sample_id": sample_id}
    asset_name = sample_id + ".npz"
    metadata_name = sample_id + ".metadata.json"
    metadata = {
        "schema_version": "1.1", "sample_id": sample_id, "split_group": group,
        "modality": "sentinel2", "synthetic": False,
        "center_wgs84": {"latitude": lat, "longitude": lon},
        "mgrs_tile": tile, "patch_shape_pixels": [patch_h, patch_w],
        "spatial_design": {"target_footprint": target_context_geometry,
            "context_window": {"width_pixels": patch_w, "height_pixels": patch_h,
                "native_pixel_size_crs_units": [abs(float(reference_resolution[0])), abs(float(reference_resolution[1]))],
                "role": "surrounding spatial context; not the target footprint"},
            "target_and_context_are_distinct": True},
        "native_crs": reference_crs,
        "native_pixel_size_crs_units": [abs(float(reference_resolution[0])), abs(float(reference_resolution[1]))],
        "source_affine_transform": list(reference_transform),
        "band_order": list(BANDS), "tensor_shape": list(cube.shape),
        "valid_pixel_count_by_date": [int(x.sum()) for x in mask],
        "target_footprint_valid_native_pixel_count_by_date": target_valid_pixel_counts,
        "minimum_valid_native_pixels_inside_target_per_acquisition": minimum_target_pixels,
        "minimum_evidence_tier": minimum_evidence_tier,
        "evidence_tier": sample_evidence_tier,
        "training_eligible": EVIDENCE_TIER.is_training_eligible(sample_evidence_tier),
        "scenes": lineage,
        "reflectance_quality_control": quality_report,
        "sas_token_expiry_utc": expiry,
        "sas_token_persisted": False,
        "qa_resampling_notice": "Only the categorical 20 m SCL quality mask is nearest-neighbour mapped to the 10 m spectral pixel window; no spectral band is resampled.",
        "scientific_scope": "Satellite surface reflectance sample only; no subsurface target, metal, cavity or depth inference."
    }
    row = {
        "sample_id": sample_id, "split_group": group, "modality": "sentinel2",
        "acquisition_date": dates[-1], "asset_path": asset_name,
        "source": "ESA:Sentinel-2-L2A via Microsoft Planetary Computer",
        "label": {"type": "none"}, "metadata_path": metadata_name,
        "native_crs": reference_crs,
        "native_pixel_size_crs_units": metadata["native_pixel_size_crs_units"],
        "band_order": list(BANDS), "synthetic": False,
        "quality": {"scene_count": len(dates), "valid_pixel_fraction": float(mask.mean()),
                    "reflectance_quality_status": quality_report["status"]}
    }
    with tempfile.TemporaryDirectory(dir=output) as temp_dir:
        temp = Path(temp_dir)
        np.savez_compressed(temp / asset_name, x=cube, valid_mask=mask)
        (temp / metadata_name).write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        # Atomic asset moves; append manifest only after both files exist.
        os.replace(temp / asset_name, output / asset_name)
        os.replace(temp / metadata_name, output / metadata_name)
    with manifest.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return {"status": "sample_ingested", "sample_id": sample_id, "scene_count": len(dates),
            "tensor_shape": list(cube.shape), "valid_pixel_count_by_date": [int(x.sum()) for x in mask],
            "manifest": str(manifest), "sas_token_persisted": False,
            "scientific_limit": "Surface reflectance sample only; no underground detection or depth inference.",
            "reflectance_quality_status": quality_report["status"]}


SAFE_VALIDATION_CODES = {
    "invalid_wgs84_center",
    "patch_dimensions_must_be_2_to_256_pixels",
    "split_group_required_and_must_be_nonempty",
    "candidate_report_missing",
    "planetary_computer_token_response_invalid",
    "asset_href_must_be_https",
    "asset_href_must_be_unsigned_sentinel2_blob_url",
    "asset_href_invalid_port",
    "planetary_computer_token_invalid",
    "scl_asset_missing_grid",
    "scl_window_empty",
    "scl_window_geometry_invalid",
    "scl_window_outside_source_bounds",
    "scl_window_exceeds_safe_read_limit",
    "spectral_window_exceeds_safe_read_limit",
    "candidate_report_has_no_selected_tile_scenes",
    "scene_count_exceeds_24_scene_safety_cap",
    "candidate_missing_required_10m_band",
    "candidate_missing_SCL_cloud_quality_asset",
    "product_metadata_xml_invalid", "product_metadata_boa_quantification_missing",
    "product_metadata_boa_quantification_invalid", "product_metadata_processing_baseline_missing",
    "product_metadata_processing_baseline_invalid", "product_metadata_boa_offsets_missing",
    "product_metadata_boa_offset_missing_for_required_band", "product_metadata_boa_offset_invalid", "candidate_missing_product_metadata_asset",
    "reflectance_scale_missing_for_B02", "reflectance_scale_missing_for_B03",
    "reflectance_scale_missing_for_B04", "reflectance_scale_missing_for_B08",
    "reflectance_offset_missing_for_B02", "reflectance_offset_missing_for_B03",
    "reflectance_offset_missing_for_B04", "reflectance_offset_missing_for_B08",
    "reflectance_scale_invalid_for_B02", "reflectance_scale_invalid_for_B03",
    "reflectance_scale_invalid_for_B04", "reflectance_scale_invalid_for_B08",
    "reflectance_offset_invalid_for_B02", "reflectance_offset_invalid_for_B03",
    "reflectance_offset_invalid_for_B04", "reflectance_offset_invalid_for_B08",
    "reflectance_scale_outside_plausible_range_for_B02", "reflectance_scale_outside_plausible_range_for_B03",
    "reflectance_scale_outside_plausible_range_for_B04", "reflectance_scale_outside_plausible_range_for_B08",
    "reflectance_offset_outside_plausible_range_for_B02", "reflectance_offset_outside_plausible_range_for_B03",
    "reflectance_offset_outside_plausible_range_for_B04", "reflectance_offset_outside_plausible_range_for_B08",
    "spectral_asset_missing_crs_or_band",
    "requested_patch_outside_source_scene",
    "spectral_bands_do_not_share_identical_native_grid",
    "acquisitions_do_not_share_exact_native_grid_and_pixel_window",
    "insufficient_acquisitions_for_temporal_sample",
    "scene_dates_must_be_unique_and_chronological",
    "no_valid_pixels_after_spectral_and_SCL_masks",
    "reflectance_out_of_range_fraction_exceeds_limit",
    "valid_pixel_fraction_below_minimum",
    "target_footprint_polygon_invalid",
    "target_footprint_valid_mask_shape_invalid",
    "target_footprint_has_fewer_than_9_valid_native_pixels",
    "target_footprint_below_minimum_evidence_tier",
    "minimum_evidence_tier_must_be_A_B_or_C",
    "quality_tensor_and_mask_shapes_incompatible",
    "quality_thresholds_must_be_finite",
    "quality_thresholds_invalid",
    "quality_minimum_valid_pixel_fraction_must_be_positive",
}


def safe_error_code(exc):
    """Return only allowlisted internal codes; never echo arbitrary exception text."""
    message = str(exc).strip()
    if isinstance(exc, ValueError) and message in SAFE_VALIDATION_CODES:
        return message
    if isinstance(exc, requests.RequestException):
        return "provider_request_error"
    if isinstance(exc, (OSError, rasterio.errors.RasterioError)):
        return "remote_raster_io_error"
    if isinstance(exc, ValueError):
        return "validation_error"
    return "unexpected_error"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    try:
        result = ingest(args.config)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as exc:
        # Never echo arbitrary exception text: GDAL/HTTP errors can embed signed asset URLs.
        print(json.dumps({"status": "ingestion_failed", "error_type": type(exc).__name__,
                          "error_code": safe_error_code(exc),
                          "sensitive_urls_redacted": True}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
