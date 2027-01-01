#!/usr/bin/env python3
"""Detect descriptive multi-date urban surface change on co-registered Sentinel-2 rasters.

Both rasters must share CRS, transform, dimensions, band mapping and comparable
season/processing. This does not identify construction causes or subsurface targets.
"""
import argparse,json,sys
from pathlib import Path
import numpy as np
import rasterio
from urban_context_builder import classify

def derive(src,mapping):
    bands={k:src.read(i,masked=True).astype("float32").filled(np.nan) for k,i in mapping.items() if k in ("B02","B03","B04","B08","B11")}
    if set(bands)!={"B02","B03","B04","B08","B11"}: raise ValueError("Required bands B02,B03,B04,B08,B11.")
    valid=np.ones((src.height,src.width),bool)
    for a in bands.values():valid &= np.isfinite(a)
    if "SCL" in mapping: valid &= np.isin(src.read(mapping["SCL"],masked=True).filled(0),[2,4,5,6])
    classes,indices,masks=classify(bands,valid)
    return classes,indices,valid

def analyze(before,after,mapping,threshold=0.15):
    with rasterio.open(before) as a,rasterio.open(after) as b:
        if a.crs!=b.crs or a.transform!=b.transform or a.width!=b.width or a.height!=b.height:
            raise ValueError("Images must be exactly co-registered with identical CRS, transform and dimensions.")
        ca,ia,va=derive(a,mapping); cb,ib,vb=derive(b,mapping)
        common=va&vb; changed=common&(ca!=cb)
        index_change={}
        for key in ("NDVI","NDWI","NDBI","BSI"):
            d=ib[key]-ia[key]; valid=common&np.isfinite(d)
            index_change[key]={"valid_pixels":int(valid.sum()),"median_delta":float(np.median(d[valid])) if valid.any() else None,
              "changed_pixels_abs_delta_gt_threshold":int((valid&(np.abs(d)>threshold)).sum())}
        transitions={}
        for x,y in zip(ca[changed].tolist(),cb[changed].tolist()):
            k=f"{int(x)}->{int(y)}";transitions[k]=transitions.get(k,0)+1
        n=int(common.sum())
        return {"schema_version":"1.0","module":"historical-urban-change-v1","before":str(before),"after":str(after),
          "common_valid_pixels":n,"class_changed_pixels":int(changed.sum()),"class_change_fraction":float(changed.sum()/n) if n else None,
          "class_transitions":transitions,"index_change":index_change,"change_threshold":threshold,
          "interpretation":"Observed optical surface-class/index change only; construction, demolition, moisture, season, illumination and registration errors are competing explanations.",
          "limitations":["No change is not evidence of no buried target.","Class transitions are rule-based and may reflect season, moisture or mixed pixels.","This module requires exact grid alignment; it does not silently resample.","Historical imagery is surface context, not subsurface imaging.","No cavity identity, metal identity or depth is inferred."]}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--before",required=True);p.add_argument("--after",required=True);p.add_argument("--band-map",default="B02=1,B03=2,B04=3,B08=4,B11=5");p.add_argument("--threshold",type=float,default=.15);p.add_argument("--output",default="historical-urban-change.json");a=p.parse_args()
    try:
        m={k:int(v) for k,v in (x.split("=",1) for x in a.band_map.split(","))}
        if a.threshold<=0:raise ValueError("threshold must be positive")
        result=analyze(a.before,a.after,m,a.threshold);Path(a.output).write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8");print(json.dumps(result,indent=2,allow_nan=False));return 0
    except Exception as e:print(json.dumps({"status":"invalid_input","error":str(e)}),file=sys.stderr);return 2
if __name__=="__main__":raise SystemExit(main())
