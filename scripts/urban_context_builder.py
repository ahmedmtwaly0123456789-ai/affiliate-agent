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

def build(path, band_map, output_tif=None, output_json=None):
    with rasterio.open(path) as src:
        if src.crs is None: raise ValueError("Input raster must have a CRS.")
        if any(i<1 or i>src.count for i in band_map.values()): raise ValueError("Band index outside raster band count.")
        arrays={k:src.read(i,masked=True).astype("float32").filled(np.nan) for k,i in band_map.items() if k in ("B02","B03","B04","B08","B11")}
        if set(arrays)!={"B02","B03","B04","B08","B11"}: raise ValueError("Required bands: B02,B03,B04,B08,B11.")
        valid=np.ones((src.height,src.width),dtype=bool)
        for a in arrays.values(): valid &= np.isfinite(a)
        if "SCL" in band_map:
            scl=src.read(band_map["SCL"],masked=True).filled(0)
            valid &= np.isin(scl,[2,4,5,6])
        classes,indices,masks=classify(arrays,valid)
        counts={name:int(mask.sum()) for name,mask in masks.items()}
        total=int(valid.sum())
        result={"schema_version":"1.0","module":"urban-context-builder-v1","input":str(path),"crs":str(src.crs),"shape":[src.height,src.width],
          "pixel_spacing_m_or_crs_units":[abs(src.transform.a),abs(src.transform.e)],"valid_pixels":total,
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
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--input",required=True);p.add_argument("--band-map",default="B02=1,B03=2,B04=3,B08=4,B11=5");p.add_argument("--output-tif",default="urban-context-classes.tif");p.add_argument("--output-json",default="urban-context-summary.json");a=p.parse_args()
    try:
        mapping={k:int(v) for k,v in (part.split("=",1) for part in a.band_map.split(","))}
        print(json.dumps(build(a.input,mapping,a.output_tif,a.output_json),indent=2,allow_nan=False));return 0
    except Exception as e: print(json.dumps({"status":"invalid_input","error":str(e)}),file=sys.stderr);return 2
if __name__=="__main__": raise SystemExit(main())
