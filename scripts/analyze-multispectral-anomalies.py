#!/usr/bin/env python3
"""Unsupervised multispectral surface-anomaly screening; never a cavity detector.

Implements PCA residual screening, global RX, Isolation Forest, LOF, One-Class
SVM, K-means, DBSCAN and descriptive local Moran's I (LISA). Scores are
algorithm-specific and must not be fused into probabilities or interpreted as
subsurface evidence. SCL cloud/shadow classes are excluded.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.features import geometry_mask
from rasterio.warp import transform_geom
from sklearn.cluster import DBSCAN, KMeans
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.svm import OneClassSVM

RETAINED_SCL = (2, 4, 5, 6)
MIN_SAMPLES_PER_FEATURE = 5
MIN_BACKGROUND_SAMPLES = 30
MIN_TARGET_PIXELS = 9  # Only the floor for a multi-pixel target summary; not a detection requirement.


def classify_target_sampling(valid_pixels):
    """Describe native target sampling without discarding one-pixel observations."""
    count = int(valid_pixels)
    if count < 0:
        raise ValueError("valid target pixel count cannot be negative.")
    if count == 0:
        return "not_observable"
    if count == 1:
        return "single_native_pixel_context_only"
    if count < MIN_TARGET_PIXELS:
        return "sparse_native_sampling_context_only"
    return "adequate_for_internal_summary_only"


def validate_bbox(values):
    if len(values) != 4:
        raise ValueError("target-bbox must contain west,south,east,north.")
    west, south, east, north = [float(x) for x in values]
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("target-bbox must be an ordered WGS84 bounding box.")
    return [west, south, east, north]


def robust_scale(samples):
    center = np.median(samples, axis=0)
    mad = np.median(np.abs(samples - center), axis=0) * 1.4826
    std = np.std(samples, axis=0)
    scale = np.where(mad > 1e-9, mad, np.where(std > 1e-9, std, 1.0))
    return (samples - center) / scale, center, scale


def pca_residual(z):
    _, singular, vt = np.linalg.svd(z, full_matrices=False)
    components = min(3, max(1, z.shape[1] - 1), vt.shape[0])
    basis = vt[:components].T
    reconstruction = z @ basis @ basis.T
    residual = np.linalg.norm(z - reconstruction, axis=1)
    variance = singular ** 2
    ratio = variance / max(float(variance.sum()), 1e-12)
    return residual, ratio[:components].tolist(), components


def rx_score(z):
    covariance = np.cov(z, rowvar=False)
    covariance = np.atleast_2d(covariance)
    ridge = max(float(np.trace(covariance)) / max(covariance.shape[0], 1) * 1e-6, 1e-9)
    regularized = covariance + np.eye(covariance.shape[0]) * ridge
    inverse = np.linalg.pinv(regularized)
    return np.einsum("ij,jk,ik->i", z, inverse, z), ridge


def lisa_local_moran(score_grid, valid_grid):
    values = np.full(score_grid.shape, np.nan, dtype=np.float64)
    finite = valid_grid & np.isfinite(score_grid)
    if finite.sum() < 3:
        return values
    base = score_grid[finite]
    z = np.full(score_grid.shape, np.nan, dtype=np.float64)
    sd = float(np.std(base))
    if sd <= 1e-12:
        return values
    z[finite] = (base - float(np.mean(base))) / sd
    rows, cols = z.shape
    neighbor_sum = np.zeros(z.shape, dtype=np.float64)
    neighbor_count = np.zeros(z.shape, dtype=np.float64)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dy == 0 and dx == 0:
                continue
            shifted_z = np.roll(z, (dy, dx), axis=(0, 1))
            shifted_valid = np.roll(finite, (dy, dx), axis=(0, 1))
            if dy == -1:
                shifted_valid[-1, :] = False
            elif dy == 1:
                shifted_valid[0, :] = False
            if dx == -1:
                shifted_valid[:, -1] = False
            elif dx == 1:
                shifted_valid[:, 0] = False
            neighbor_sum[shifted_valid] += shifted_z[shifted_valid]
            neighbor_count[shifted_valid] += 1
    has_neighbors = finite & (neighbor_count > 0)
    lag = np.zeros(z.shape, dtype=np.float64)
    lag[has_neighbors] = neighbor_sum[has_neighbors] / neighbor_count[has_neighbors]
    values[has_neighbors] = z[has_neighbors] * lag[has_neighbors]
    return values


def fit_models(samples, z, rows, cols, flat_indices):
    n, features = z.shape
    min_required = max(MIN_BACKGROUND_SAMPLES, features * MIN_SAMPLES_PER_FEATURE)
    if n < min_required:
        return {"status": "not_observable", "reason": "insufficient_valid_background_samples",
                "valid_background_samples": int(n), "minimum_software_sample_floor": int(min_required)}
    pca, explained, components = pca_residual(z)
    rx, ridge = rx_score(z)
    contamination = min(0.05, max(1.0 / n, 0.01))
    forest = IsolationForest(n_estimators=200, contamination=contamination,
                             random_state=42, n_jobs=1)
    forest.fit(z)
    isolation = -forest.score_samples(z)
    lof = LocalOutlierFactor(n_neighbors=min(20, n - 1), contamination=contamination)
    lof.fit(z)
    lof_score = -lof.negative_outlier_factor_
    svm = OneClassSVM(kernel="rbf", gamma="scale", nu=contamination)
    svm.fit(z)
    svm_score = -svm.score_samples(z)
    cluster_count = min(4, max(2, int(math.sqrt(n / 50))))
    kmeans = KMeans(n_clusters=cluster_count, n_init=10, random_state=42)
    kmeans_labels = kmeans.fit_predict(z)
    dbscan_eps = 1.5
    dbscan = DBSCAN(eps=dbscan_eps, min_samples=max(5, features * 2))
    dbscan_labels = dbscan.fit_predict(z)
    maps = {}
    for name, values in (("pca_residual", pca), ("rx_global", rx),
                         ("isolation_forest", isolation), ("lof", lof_score),
                         ("one_class_svm", svm_score)):
        grid = np.full(rows * cols, np.nan, dtype=np.float32)
        grid[flat_indices] = values.astype(np.float32)
        maps[name] = grid.reshape(rows, cols)
    for name, values in (("kmeans_cluster", kmeans_labels), ("dbscan_cluster", dbscan_labels)):
        grid = np.full(rows * cols, -9999, dtype=np.int16)
        grid[flat_indices] = values.astype(np.int16)
        maps[name] = grid.reshape(rows, cols)
    lisa = lisa_local_moran(maps["rx_global"], np.isfinite(maps["rx_global"]))
    maps["lisa_local_moran_rx"] = lisa.astype(np.float32)
    return {
        "status": "context_surface_anomaly_screened",
        "valid_background_samples": int(n),
        "feature_count": int(features),
        "pca_components": int(components),
        "pca_explained_variance_ratio": explained,
        "rx_covariance_ridge": ridge,
        "isolation_forest": {"estimators": 200, "contamination_heuristic": contamination, "random_state": 42},
        "lof": {"neighbors": min(20, n - 1), "contamination_heuristic": contamination},
        "one_class_svm": {"kernel": "rbf", "nu_heuristic": contamination},
        "kmeans": {"clusters_heuristic": cluster_count, "random_state": 42},
        "dbscan": {"eps_standardized_units_heuristic": dbscan_eps, "min_samples": max(5, features * 2)},
        "lisa": {"statistic": "descriptive_local_morans_i_on_rx_score", "permutation_p_values": False},
        "maps": maps
    }


def run(input_path, target_bbox, output_prefix):
    target_bbox = validate_bbox(target_bbox)
    with rasterio.open(input_path) as src:
        if src.count < 6:
            raise ValueError("Expected Sentinel-2 bands B02,B03,B04,B08,B11,SCL in that order.")
        if src.crs is None:
            raise ValueError("Input raster has no CRS.")
        raw_cube = src.read([1, 2, 3, 4, 5], masked=True)
        cube = np.asarray(raw_cube.filled(np.nan), dtype=np.float64)
        scl_masked = src.read(6, masked=True)
        scl = np.asarray(scl_masked.filled(-9999))
        valid = (np.all(np.isfinite(cube), axis=0)
                 & ~np.any(np.ma.getmaskarray(raw_cube), axis=0)
                 & ~np.ma.getmaskarray(scl_masked)
                 & np.isin(scl, RETAINED_SCL))
        target_geometry = {
            "type": "Polygon",
            "coordinates": [[[target_bbox[0], target_bbox[1]], [target_bbox[2], target_bbox[1]],
                             [target_bbox[2], target_bbox[3]], [target_bbox[0], target_bbox[3]],
                             [target_bbox[0], target_bbox[1]]]]
        }
        target_geometry = transform_geom("EPSG:4326", src.crs, target_geometry)
        target_mask = geometry_mask([target_geometry], out_shape=(src.height, src.width),
                                    transform=src.transform, invert=True)
        target_valid = valid & target_mask
        rows, cols = valid.shape
        flat_indices = np.flatnonzero(valid.ravel())
        samples = cube.reshape(5, -1)[:, flat_indices].T
        minimum_samples = max(MIN_BACKGROUND_SAMPLES, cube.shape[0] * MIN_SAMPLES_PER_FEATURE)
        if samples.shape[0] < minimum_samples:
            result = fit_models(samples, samples, rows, cols, flat_indices)
        else:
            z, center, scale = robust_scale(samples)
            result = fit_models(samples, z, rows, cols, flat_indices)
        summary = {
            "method_version": "multispectral-unsupervised-surface-anomaly-v1",
            "input_sensor": "Sentinel-2 MSI L2A",
            "input_bands": ["B02", "B03", "B04", "B08", "B11"],
            "cloud_shadow_mask": {"source": "SCL", "retained_classes": list(RETAINED_SCL)},
            "target_valid_pixel_count": int(target_valid.sum()),
            "target_sampling_status": classify_target_sampling(target_valid.sum()),
            "minimum_target_pixels": MIN_TARGET_PIXELS,
            "target_sampling_floor_note": "Internal workflow gate, not a universal remote-sensing law or a claim of cavity detectability.",
            "valid_background_pixel_count": int(valid.sum()),
            "normalization": "per-scene robust median and MAD; standard-deviation fallback for near-zero MAD",
            "algorithms": {},
            "scientific_guardrails": [
                "All outputs are unsupervised surface spectral anomaly or cluster descriptors only.",
                "No anomaly score is a cavity probability, depth estimate, or confirmed underground feature.",
                "PCA/RX/IF/LOF/One-Class SVM scores are algorithm-specific and are not directly comparable or fused.",
                "K-means and DBSCAN labels are scene-relative partitions, not geological classes.",
                "LISA values are descriptive local spatial association; no permutation significance test is calculated.",
                "The sample floors and hyperparameters are software heuristics, not calibrated detection thresholds.",
                "A sub-pixel target remains not_observable even if surrounding context has enough samples."
            ]
        }
        if result["status"] == "not_observable":
            summary["status"] = "not_observable"
            summary["reason"] = result["reason"]
            summary["valid_background_pixel_count"] = result["valid_background_samples"]
        else:
            summary["status"] = "context_surface_anomaly_screened"
            maps = result.pop("maps")
            target_score_summaries = {}
            if target_valid.sum() >= MIN_TARGET_PIXELS:
                for name, values in maps.items():
                    if values.dtype.kind == "f":
                        target_values = values[target_valid & np.isfinite(values)]
                        if target_values.size:
                            target_score_summaries[name] = {
                                "valid_target_pixels": int(target_values.size),
                                "median": float(np.median(target_values)),
                                "p95": float(np.percentile(target_values, 95))
                            }
            summary["target_score_summaries"] = target_score_summaries
            for name, values in maps.items():
                out_path = str(output_prefix) + "-" + name + ".tif"
                profile = src.profile.copy()
                profile.update(count=1, dtype="float32" if values.dtype.kind == "f" else "int16",
                               nodata=np.nan if values.dtype.kind == "f" else -9999,
                               compress="deflate")
                with rasterio.open(out_path, "w", **profile) as dst:
                    dst.write(values.astype(profile["dtype"]), 1)
                summary["algorithms"][name] = {"map": out_path}
            for key in ("pca_components", "pca_explained_variance_ratio", "rx_covariance_ridge",
                        "isolation_forest", "lof", "one_class_svm", "kmeans", "dbscan", "lisa"):
                summary["algorithms"][key] = result.get(key)
        summary["target_interpretation"] = (
            "At least nine valid native pixels are available for an internal surface-statistics summary only; this does not establish underground observability."
            if target_valid.sum() >= MIN_TARGET_PIXELS else
            (f"Only {int(target_valid.sum())} valid native target pixel(s) are available. This is retained as limited context evidence, but is insufficient for a multi-pixel target summary or a target-detection claim."
             if target_valid.sum() > 0 else
             "No valid native pixel intersects the target. Context anomaly maps must not be interpreted as target detection.")
        )
    output_json = str(output_prefix) + "-summary.json"
    Path(output_json).write_text(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--target-bbox", required=True, help="west,south,east,north in WGS84")
    parser.add_argument("--output-prefix", required=True)
    args = parser.parse_args()
    try:
        bbox = validate_bbox(args.target_bbox.split(","))
        result = run(args.input, bbox, args.output_prefix)
        print(json.dumps({"ok": True, "status": result["status"],
                          "target_sampling_status": result["target_sampling_status"],
                          "summary": str(args.output_prefix) + "-summary.json"}))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
