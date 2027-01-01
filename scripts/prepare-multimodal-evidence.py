#!/usr/bin/env python3
"""Adapt the current multi-temporal Sentinel report to the multimodal evidence ledger.

The current acquisition workflow records date windows, not exact scene acquisition
timestamps or co-registration error. The adapter deliberately preserves those gaps.
"""
import argparse, json, sys


def band_resolution(metadata, band):
    value = (metadata.get("native_resolution_by_band_m") or {}).get(band)
    if isinstance(value, (int, float)) and value > 0:
        return value
    return None


def build(report, quality):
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
    return {
        "aoi": report.get("aoi"),
        "observations": observations,
        "temporal_assessment": quality,
        "deep_learning": None,
        "temporal_window_hours": 72,
        "adapter_notes": [
            "Exact scene acquisition timestamps are not present in the current temporal report; acquisition windows are retained but not substituted for timestamps.",
            "Co-registration error and product-specific tolerance are not yet measured by the current pipeline.",
            "Processing/radiometric consistency and bounded uncertainty remain unverified unless supplied by a future upstream processor.",
            "This adapter does not create InSAR deformation observations; current operational radar output is Sentinel-1 IW GRD backscatter."
        ]
    }


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report",default="temporal-report.json")
    p.add_argument("--quality",default="temporal-evidence-quality.json")
    p.add_argument("--output",default="multimodal-evidence-input.json")
    a=p.parse_args()
    try:
        with open(a.report,encoding="utf-8") as f: report=json.load(f)
        with open(a.quality,encoding="utf-8") as f: quality=json.load(f)
        result=build(report,quality)
        with open(a.output,"w",encoding="utf-8") as f: json.dump(result,f,ensure_ascii=False,indent=2,allow_nan=False); f.write("\n")
        print(json.dumps({"ok":True,"observations":len(result["observations"]),"output":a.output}))
        return 0
    except Exception as e:
        print(json.dumps({"ok":False,"error":str(e)},ensure_ascii=False),file=sys.stderr); return 2
if __name__=="__main__": raise SystemExit(main())
