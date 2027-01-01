#!/usr/bin/env python3
"""Summarize urban surface masks on one exact, affine-georeferenced grid; no subsurface inference."""
import argparse, json, os, sys
from math import hypot
from pathlib import Path
import numpy as np
import rasterio
from affine import Affine

LAYER_NAMES=("building","road","impervious","vegetation","water","construction_change")
AFFINE_TAGS={"ModelTiepointTag","ModelPixelScaleTag","ModelTransformationTag"}

def _read_mask(path,band=1):
    with rasterio.open(path) as src:
        if src.crs is None: raise ValueError(f"Mask has no CRS: {path}")
        if band<1 or band>src.count: raise ValueError(f"Band {band} outside raster band count for {path}")
        transform=src.transform
        if transform.almost_equals(Affine.identity()) and not AFFINE_TAGS.intersection(src.tags(ns="TIFF")):
            raise ValueError(f"Mask has no explicit affine georeferencing: {path}")
        arr=src.read(band,masked=True); valid=~np.ma.getmaskarray(arr)
        membership=(np.asarray(arr.data)!=0)&valid
        return membership,valid,{"path":str(path),"crs":str(src.crs),"transform":tuple(transform),
            "width":src.width,"height":src.height,"band":band,"dtype":str(src.dtypes[band-1]),
            "valid_pixels":int(valid.sum()),"total_pixels":int(valid.size)}

def _assert_same_grid(ref,candidate,name):
    keys=("crs","transform","width","height")
    mismatch=[k for k in keys if ref[k]!=candidate[k]]
    if mismatch: raise ValueError(f"{name} mask must exactly match target/context grid; mismatch: {', '.join(mismatch)}")

def _fraction(layer,valid,region):
    observed=region&valid; n=int(observed.sum()); positive=int((observed&layer).sum())
    return {"region_pixels":int(region.sum()),"valid_pixels":n,"positive_pixels":positive,
        "fraction":float(positive/n) if n else None,
        "coverage_fraction":float(n/region.sum()) if region.any() else None}

def summarize(target,context,layers,grid_metadata,layer_validity=None):
    if target.shape!=context.shape: raise ValueError("Target and context masks must have identical shapes.")
    if np.any(target&context): raise ValueError("Target and context masks must not overlap.")
    if not target.any(): raise ValueError("Target mask contains no pixels.")
    if not context.any(): raise ValueError("Context mask contains no pixels.")
    validity=layer_validity or {k:np.ones_like(v,dtype=bool) for k,v in layers.items()}
    results={}
    for name,layer in layers.items():
        if name not in LAYER_NAMES: raise ValueError(f"Unsupported urban context layer: {name}")
        if layer.shape!=target.shape or validity[name].shape!=target.shape: raise ValueError(f"{name} layer shape/validity mismatch.")
        t=_fraction(layer,validity[name],target); c=_fraction(layer,validity[name],context)
        computable=t["fraction"] is not None and c["fraction"] is not None
        results[name]={"target":t,"context":c,
            "target_minus_context_fraction":t["fraction"]-c["fraction"] if computable else None,
            "contrast_status":"computed_from_observed_pixels" if computable else "insufficient_valid_observations",
            "interpretation":"Descriptive surface-context contrast only; not evidence of a subsurface target."}
    return {"schema_version":"1.1","module":"urban-context-support-metrics-v1","status":"surface_context_summary",
        "grid":grid_metadata,"target_pixels":int(target.sum()),"context_pixels":int(context.sum()),"layers":results,
        "limitations":["Exact affine grid required; no reprojection/resampling.","Thematic NoData is excluded from denominators and reported as coverage.",
        "Target/context geometry masks must be fully observed.","Surface masks do not identify buried utilities, cavities, metals or depth.",
        "Context extent does not improve native target resolution."],
        "required_provenance":"Record source product, acquisition date, native resolution, classification method, license and accuracy for each mask."}

def run(target_path,context_path,layer_paths):
    target,tvalid,tm=_read_mask(target_path); context,cvalid,cm=_read_mask(context_path)
    if not tvalid.all() or not cvalid.all(): raise ValueError("Target and context geometry masks must not contain NoData pixels.")
    _assert_same_grid(tm,cm,"Context")
    layers,validity,sources={},{},{"target":tm,"context":cm}
    for name,path in layer_paths.items():
        if name not in LAYER_NAMES: raise ValueError(f"Unsupported urban context layer: {name}")
        layer,valid,meta=_read_mask(path); _assert_same_grid(tm,meta,name)
        layers[name]=layer; validity[name]=valid; sources[name]=meta
    grid={"crs":tm["crs"],"width":tm["width"],"height":tm["height"],"transform":list(tm["transform"]),
        "pixel_spacing_crs_units":[hypot(tm["transform"][0],tm["transform"][3]),hypot(tm["transform"][1],tm["transform"][4])],"sources":sources}
    return summarize(target,context,layers,grid,validity)

def _same_path(a,b):
    pa,pb=Path(a),Path(b)
    try:
        if pa.exists() and pb.exists() and os.path.samefile(pa,pb): return True
    except OSError: pass
    return pa.resolve()==pb.resolve()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--target-mask",required=True); p.add_argument("--context-mask",required=True)
    for name in LAYER_NAMES: p.add_argument(f"--{name.replace('_','-')}-mask")
    p.add_argument("--output",default="urban-context-support.json"); args=p.parse_args()
    try:
        paths={n:getattr(args,f"{n}_mask") for n in LAYER_NAMES}; paths={n:v for n,v in paths.items() if v}
        inputs=[args.target_mask,args.context_mask,*paths.values()]
        if any(_same_path(x,args.output) for x in inputs): raise ValueError("Output path must not identify or alias any input mask.")
        result=run(args.target_mask,args.context_mask,paths)
        Path(args.output).write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
        print(json.dumps(result,indent=2,allow_nan=False)); return 0
    except Exception as exc:
        print(json.dumps({"status":"invalid_input","error":str(exc)}),file=sys.stderr); return 2
if __name__=="__main__": raise SystemExit(main())
