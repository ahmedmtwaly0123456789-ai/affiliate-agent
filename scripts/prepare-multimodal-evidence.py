#!/usr/bin/env python3
"""Adapt temporal reports and optional completed HyP3 summaries to the evidence ledger.

HyP3 product inventories are retained as processing provenance only. This adapter
does not infer LOS displacement, acquisition timestamps, or calibrated signals.
"""
import argparse, json, sys


def band_resolution(metadata, band):
    value = (metadata.get("native_resolution_by_band_m") or {}).get(band)
    if isinstance(value, (int, float)) and value > 0:
        return value
    return None


def load_insar_product(path):
    with open(path, encoding="utf-8") as handle:
        result = json.load(handle)
    if not isinstance(result, dict):
        raise ValueError("InSAR results must be a JSON object: " + path)
    if result.get("method_version") != "hyp3-insar-results-v1":
        raise ValueError("Unsupported InSAR result method_version: " + path)
    if result.get("status") != "downloaded_and_summarized" or result.get("download_performed") is not True:
        raise ValueError("Only explicitly downloaded and summarized HyP3 products can be inventoried: " + path)
    if not isinstance(result.get("job_id"), str) or not result["job_id"].strip():
        raise ValueError("HyP3 result is missing job_id: " + path)
    summary = result.get("product_summary")
    if not isinstance(summary, dict) or not isinstance(summary.get("rasters"), list):
        raise ValueError("HyP3 result is missing product_summary.rasters: " + path)
    # Keep source summary intact. A product inventory is not a measured deformation signal.
    return {
        "method_version": result["method_version"],
        "job_id": result["job_id"],
        "job_status": result.get("job_status"),
        "download_performed": True,
        "downloaded_file_count": result.get("downloaded_file_count"),
        "downloaded_files": result.get("downloaded_files"),
        "product_summary": summary,
        "scientific_guardrails": result.get("scientific_guardrails", []),
        "source_file": path,
        "interpretation": "Processing provenance only; no LOS displacement value, exact acquisition timestamp, cavity label, or depth is inferred."
    }


def load_insar_stack_validation(path):
    with open(path, encoding="utf-8") as handle:
        result = json.load(handle)
    if not isinstance(result, dict) or result.get("method_version") != "hyp3-insar-los-stack-validation-v1":
        raise ValueError("Unsupported InSAR LOS stack validation report: " + path)
    if result.get("time_series_inversion_performed") is not False:
        raise ValueError("Only validation-only InSAR stack reports are accepted: " + path)
    if result.get("status") not in (
        "eligible_for_context_time_series_only",
        "eligible_for_target_and_context_time_series",
        "not_eligible_for_time_series_inversion"
    ):
        raise ValueError("Invalid InSAR LOS stack validation status: " + path)
    return {
        "method_version": result["method_version"],
        "status": result["status"],
        "pair_count": result.get("pair_count"),
        "rejected_pair_count": result.get("rejected_pair_count"),
        "unique_acquisition_count": result.get("unique_acquisition_count"),
        "network_connected": result.get("network_connected"),
        "effective_resolution_m": result.get("effective_resolution_m"),
        "target_scale_observable": result.get("target_scale_observable"),
        "pass_direction": result.get("pass_direction"),
        "reference_point": result.get("reference_point"),
        "time_series_inversion_performed": False,
        "scientific_guardrails": result.get("scientific_guardrails", []),
        "source_file": path,
        "evidence_vote_count": 0,
        "interpretation": "Stack compatibility validation only; no time-series inversion or cavity/depth evidence."
    }


def build(report, quality, insar_results=None, insar_stack_validation=None):
    observations = []
    for period in report.get("period_results", []):
        optical = period.get("optical", {})
        radar = period.get("radar", {})
        s2meta = period.get("sentinel2_metadata", {})
        s1meta = period.get("sentinel1_metadata", {})
        side = report.get("aoi", {}).get("target_side_meters")
        window = s2meta.get("acquisition_window") or period.get("period", {})
        # Exact scene timestamps are intentionally not inferred from date windows.
        for indicator, bands in (("NDVI", ["B08", "B04"]), ("NDWI", ["B03", "B08"]),
                                 ("NDBI", ["B11", "B08"]), ("BSI", ["B11", "B04", "B08", "B02"])):
            values = [band_resolution(s2meta, band) for band in bands]
            resolution = max(values) if values and all(v is not None for v in values) else None
            metric = optical.get("target_vs_context", {}).get(indicator, {})
            observations.append({
                "family": "optical", "sensor": "Sentinel-2 MSI L2A", "sensor_family": "sentinel-2",
                "dependency_group": f"sentinel-2:{period.get('period_id', 'unknown-period')}:{s2meta.get('acquired_at') or window}",
                "indicator": indicator,
                "acquired_at": s2meta.get("acquired_at"), "acquisition_window": window,
                "target_side_m": side, "effective_resolution_m": resolution,
                "pixel_spacing_m": s2meta.get("approximate_output_pixel_spacing_m"),
                "quality_status": "adequate" if optical.get("target_sampling_status") == "adequate_for_within_target_summary" else "insufficient",
                "registration_error_m": None, "registration_tolerance_m": None,
                "processing_consistent": None, "radiometric_consistent": None,
                "uncertainty_bounded": False, "comparison_key": "optical_" + indicator.lower() + "_contrast_direction",
                "normalized_signal": metric.get("robust_z"), "source_product": period.get("period_id"),
                "source_uri": None
            })
        native = s1meta.get("native_resolution_range_azimuth_m") or {}
        range_m, azimuth_m = native.get("range"), native.get("azimuth")
        radar_resolution = [max(range_m), max(azimuth_m)] if isinstance(range_m, list) and isinstance(azimuth_m, list) and range_m and azimuth_m else None
        for indicator in ("VV_dB", "VH_dB", "VH_VV_ratio"):
            metric = radar.get("target_vs_context", {}).get(indicator, {})
            observations.append({
                "family": "sar_backscatter", "sensor": "Sentinel-1 IW GRD", "sensor_family": "sentinel-1",
                "dependency_group": f"sentinel-1:{period.get('period_id', 'unknown-period')}:{s1meta.get('acquired_at') or s1meta.get('acquisition_window') or period.get('period')}",
                "indicator": indicator,
                "acquired_at": s1meta.get("acquired_at"), "acquisition_window": s1meta.get("acquisition_window") or period.get("period", {}),
                "target_side_m": side, "effective_resolution_m": radar_resolution,
                "pixel_spacing_m": s1meta.get("requested_output_spacing_m"),
                "quality_status": "adequate" if radar.get("target_sampling_status") == "adequate_for_within_target_summary" else "insufficient",
                "registration_error_m": None, "registration_tolerance_m": None,
                "processing_consistent": None, "radiometric_consistent": None,
                "uncertainty_bounded": False, "comparison_key": "sar_" + indicator.lower() + "_contrast_direction",
                "normalized_signal": metric.get("robust_z"), "source_product": period.get("period_id"),
                "source_uri": None
            })
    products = [load_insar_product(path) for path in (insar_results or [])]
    stack_validation = load_insar_stack_validation(insar_stack_validation) if insar_stack_validation else None
    return {
        "aoi": report.get("aoi"),
        "observations": observations,
        "insar_processing_products": products,\n        "insar_los_stack_validation": stack_validation,
        "temporal_assessment": quality,
        "deep_learning": None,
        "temporal_window_hours": 72,
        "adapter_notes": [
            "Exact scene acquisition timestamps are not present in the current temporal report; acquisition windows are retained but not substituted for timestamps.",
            "Co-registration error and product-specific tolerance are not yet measured by the current pipeline.",
            "Processing/radiometric consistency and bounded uncertainty remain unverified unless supplied by a future upstream processor.",
            "HyP3 InSAR products are retained separately as processing provenance; no deformation signal or exact acquisition time is inferred from raster filenames or job IDs.",
            "InSAR processing provenance is not counted as a separate evidence vote and is not a cavity or depth observation."
        ]
    }


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report",default="temporal-report.json")
    p.add_argument("--quality",default="temporal-evidence-quality.json")
    p.add_argument("--insar-results",action="append",default=[],help="Optional completed hyp3-insar-results.json; may be repeated.")\n    p.add_argument("--insar-stack-validation",help="Optional validation-only report from validate-hyp3-los-stack.py.")
    p.add_argument("--output",default="multimodal-evidence-input.json")
    a=p.parse_args()
    try:
        with open(a.report,encoding="utf-8") as f: report=json.load(f)
        with open(a.quality,encoding="utf-8") as f: quality=json.load(f)
        result=build(report,quality,a.insar_results,a.insar_stack_validation)
        with open(a.output,"w",encoding="utf-8") as f: json.dump(result,f,ensure_ascii=False,indent=2,allow_nan=False); f.write("\n")
        print(json.dumps({"ok":True,"observations":len(result["observations"]),"insar_processing_products":len(result["insar_processing_products"]),"insar_stack_validation":bool(result["insar_los_stack_validation"]),"output":a.output}))
        return 0
    except Exception as e:
        print(json.dumps({"ok":False,"error":str(e)},ensure_ascii=False),file=sys.stderr); return 2
if __name__=="__main__": raise SystemExit(main())
