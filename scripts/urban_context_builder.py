#!/usr/bin/env python3
"""Build conservative satellite-derived urban surface-context classes from Sentinel-2.

Rule-based context mapping only. Thresholds are screening defaults, not trained
land-cover labels and never evidence of an underground target.
"""
import argparse, json, math, sys
from pathlib import Path
import numpy as np
import rasterio
from rasterio.mask import mask
from rasterio.warp import transform_geom


REQUIRED_BANDS = ("B02", "B03", "B04", "B08", "B11")


def validate_calibration(calibration):
    """Validate per-band DN-to-reflectance coefficients and their provenance."""
    if not isinstance(calibration, dict):
        raise ValueError("calibration_manifest_must_be_object")
    for key in ("source_product", "processing_baseline", "quantification_value", "bands"):
        if key not in calibration:
            raise ValueError("calibration_manifest_missing_" + key)
    if not isinstance(calibration["source_product"], str) or not calibration["source_product"].strip():
        raise ValueError("calibration_source_product_required")
    if not isinstance(calibration["processing_baseline"], str) or not calibration["processing_baseline"].strip():
        raise ValueError("calibration_processing_baseline_required")
    try:
        quantification = float(calibration["quantification_value"])
    except (TypeError, ValueError, OverflowError):
        raise ValueError("calibration_quantification_value_invalid")
    if not math.isfinite(quantification) or quantification <= 0:
        raise ValueError("calibration_quantification_value_invalid")
    bands = calibration["bands"]
    if not isinstance(bands, dict):
        raise ValueError("calibration_bands_must_be_object")
    normalized = {}
    for band in REQUIRED_BANDS:
        item = bands.get(band)
        if not isinstance(item, dict):
            raise ValueError("calibration_missing_" + band)
        for key in ("scale", "offset", "scale_source", "offset_source"):
            if key not in item:
                raise ValueError("calibration_" + band + "_missing_" + key)
        try:
            scale, offset = float(item["scale"]), float(item["offset"])
        except (TypeError, ValueError, OverflowError):
            raise ValueError("calibration_" + band + "_coefficients_invalid")
        if not math.isfinite(scale) or not 0 < scale <= 1:
            raise ValueError("calibration_" + band + "_scale_invalid")
        if not math.isfinite(offset) or not -1 <= offset <= 1:
            raise ValueError("calibration_" + band + "_offset_invalid")
        if not all(isinstance(item[k], str) and item[k].strip() for k in ("scale_source", "offset_source")):
            raise ValueError("calibration_" + band + "_coefficient_provenance_required")
        normalized[band] = {"scale": scale, "offset": offset,
            "scale_source": item["scale_source"].strip(), "offset_source": item["offset_source"].strip()}
    return {"source_product": calibration["source_product"].strip(),
        "processing_baseline": calibration["processing_baseline"].strip(),
        "quantification_value": quantification, "bands": normalized,
        "formula": "surface_reflectance = DN * scale + offset",
        "nodata_rule": "Sentinel-2 L2A DN=0 is NoData and is masked before calibration."}


def prepare_surface_reflectance(arrays, input_units, calibration=None, reflectance_provenance=None):
    """Never guess whether input pixels are DN or already calibrated reflectance."""
    if input_units == "reflectance":
        if not isinstance(reflectance_provenance, str) or not reflectance_provenance.strip():
            raise ValueError("reflectance_provenance_required")
        return {k: np.asarray(v, dtype=np.float32) for k, v in arrays.items()}, {
            "input_units": "surface_reflectance", "calibration_applied": False,
            "provenance": reflectance_provenance.strip(),
            "interpretation": "Input asserted to be calibrated surface reflectance; no second scaling applied."}
    if input_units != "dn":
        raise ValueError("input_units_must_be_dn_or_reflectance")
    coefficients = validate_calibration(calibration)
    calibrated = {}
    for band in REQUIRED_BANDS:
        raw = np.asarray(arrays[band], dtype=np.float32)
        valid = np.isfinite(raw) & (raw != 0)
        output = np.full(raw.shape, np.nan, dtype=np.float32)
        item = coefficients["bands"][band]
        output[valid] = raw[valid] * item["scale"] + item["offset"]
        calibrated[band] = output
    return calibrated, {"input_units": "digital_number", "calibration_applied": True,
        "source_product": coefficients["source_product"],
        "processing_baseline": coefficients["processing_baseline"],
        "quantification_value": coefficients["quantification_value"],
        "per_band": coefficients["bands"], "formula": coefficients["formula"],
        "nodata_rule": coefficients["nodata_rule"]}


def safe_ratio(a,b):
    den=a+b
    out=np.full(a.shape,np.nan,dtype=np.float32)
    valid=np.isfinite(a)&np.isfinite(b)&(np.abs(den)>1e-8)
    out[valid]=(a[valid]-b[valid])/den[valid]
    return out

def classify(bands, valid):
    blue,green,red,nir,swir=[np.asarray(bands[k],dtype=np.float32) for k in ("B02","B03","B04","B08","B11")]
    ndvi=safe_ratio(nir,red); ndwi=safe_ratio(green,nir); ndbi=safe_ratio(swir,nir)
    bsi=safe_ratio(swir+red,nir+blue)
    classes=np.zeros(valid.shape,dtype=np.uint8)
    # Priority is explicit; ambiguous pixels remain mixed/uncertain.
    water=valid & (ndwi>0.15) & (ndvi<0.25)
    vegetation=valid & ~water & (ndvi>=0.35)
    built=valid & ~water & ~vegetation & (ndbi>0.05) & (ndvi<0.25)
    bare=valid & ~water & ~vegetation & ~built & (bsi>0.05) & (ndvi<0.30)
    mixed=valid & ~(water|vegetation|built|bare)
    classes[water]=1; classes[vegetation]=2; classes[built]=3; classes[bare]=4; classes[mixed]=5
    return classes,{"NDVI":ndvi,"NDWI":ndwi,"NDBI":ndbi,"BSI":bsi},{"water":water,"vegetation":vegetation,"built_up_candidate":built,"bare_soil_candidate":bare,"mixed_or_uncertain":mixed}

def build(path, band_map, output_tif=None, output_json=None, input_units=None, calibration=None, reflectance_provenance=None):
    with rasterio.open(path) as src:
        if src.crs is None: raise ValueError("Input raster must have a CRS.")
        if any(i<1 or i>src.count for i in band_map.values()): raise ValueError("Band index outside raster band count.")
        arrays={k:src.read(i,masked=True).astype("float32").filled(np.nan) for k,i in band_map.items() if k in ("B02","B03","B04","B08","B11")}
        if set(arrays)!={"B02","B03","B04","B08","B11"}: raise ValueError("Required bands: B02,B03,B04,B08,B11.")
        if input_units not in ("dn", "reflectance"):
            raise ValueError("input_units_must_be_explicit_dn_or_reflectance")
        arrays, calibration_report = prepare_surface_reflectance(
            arrays, input_units, calibration, reflectance_provenance)
        valid=np.ones((src.height,src.width),dtype=bool)
        for a in arrays.values(): valid &= np.isfinite(a)
        if "SCL" in band_map:
            scl=src.read(band_map["SCL"],masked=True).filled(0)
            valid &= np.isin(scl,[2,4,5,6])
        classes,indices,masks=classify(arrays,valid)
        counts={name:int(mask.sum()) for name,mask in masks.items()}
        total=int(valid.sum())
        result={"schema_version":"1.0","module":"urban-context-builder-v1","input":str(path),"crs":str(src.crs),"shape":[src.height,src.width],
          "pixel_spacing_m_or_crs_units":[abs(src.transform.a),abs(src.transform.e)],"valid_pixels":total,"reflectance_calibration":calibration_report,
          "class_codes":{"0":"invalid_or_cloud_masked","1":"water","2":"vegetation","3":"built_up_candidate","4":"bare_soil_candidate","5":"mixed_or_uncertain"},
          "class_counts":counts,"class_fractions":{k:(v/total if total else None) for k,v in counts.items()},
          "thresholds":{"water":"NDWI > 0.15 and NDVI < 0.25","vegetation":"NDVI >= 0.35","built_up_candidate":"NDBI > 0.05 and NDVI < 0.25 after water/vegetation exclusion","bare_soil_candidate":"BSI > 0.05 and NDVI < 0.30 after other exclusions"},
          "limitations":["Rule-based preliminary surface classes; not a trained urban map.","Built-up candidates can include dry bare surfaces, concrete, roofs and mixed pixels.","No building footprint, road, utility or underground target is identified.","Native pixel support is unchanged; no resampling-based resolution claim.","Classes must be visually and locally validated before downstream interpretation."]}
        if output_tif:
            profile=src.profile.copy(); profile.update(count=1,dtype="uint8",nodata=0,compress="deflate")
            with rasterio.open(output_tif,"w",**profile) as dst: dst.write(classes,1); dst.set_band_description(1,"urban_surface_context_class")
        if output_json: Path(output_json).write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
        return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--input",required=True);p.add_argument("--band-map",default="B02=1,B03=2,B04=3,B08=4,B11=5");p.add_argument("--input-units",choices=("dn","reflectance"),required=True);p.add_argument("--calibration-json");p.add_argument("--reflectance-provenance");p.add_argument("--output-tif",default="urban-context-classes.tif");p.add_argument("--output-json",default="urban-context-summary.json");a=p.parse_args()
    try:
        mapping={k:int(v) for k,v in (part.split("=",1) for part in a.band_map.split(","))}
        calibration=json.loads(Path(a.calibration_json).read_text(encoding="utf-8")) if a.calibration_json else None
        print(json.dumps(build(a.input,mapping,a.output_tif,a.output_json,a.input_units,calibration,a.reflectance_provenance),indent=2,allow_nan=False));return 0
    except Exception as e: print(json.dumps({"status":"invalid_input","error":str(e)}),file=sys.stderr);return 2
if __name__=="__main__": raise SystemExit(main())
