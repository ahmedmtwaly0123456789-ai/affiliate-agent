#!/usr/bin/env python3
"""Extract contextual Prithvi-EO-2.0 tiny-TL embeddings from four aligned HLS V2 scenes.

Requires four chronological native 30 m HLS GeoTIFFs with six bands in
B02,B03,B04,B05,B06,B07 order and checkpoint-compatible scaled reflectance.
This produces contextual representations only, never a cavity or depth result.
"""
import argparse, datetime as dt, json, math, os, re, sys
import numpy as np
import rasterio
import torch
from rasterio.windows import Window
from terratorch.registry import BACKBONE_REGISTRY

BANDS=["B02","B03","B04","B05","B06","B07"]
MEAN=np.array([1087.,1342.,1433.,2734.,1958.,1363.],dtype=np.float32)
STD=np.array([2248.,2179.,2178.,1850.,1242.,1049.],dtype=np.float32)
PATCH=224
DATE_RE=re.compile(r"\.(\d{7})T\d{6}\.",re.IGNORECASE)

def acquisition_date(path):
    m=DATE_RE.search(os.path.basename(path))
    if not m: raise ValueError(f"Cannot read HLS acquisition date from filename: {os.path.basename(path)}")
    return dt.datetime.strptime(m.group(1),"%Y%j").date()

def validate_file(path):
    if "HLS" not in os.path.basename(path).upper(): raise ValueError(f"Not an identifiable NASA HLS product: {path}")
    with rasterio.open(path) as src:
        if src.count!=6: raise ValueError(f"{path}: expected six HLS bands, got {src.count}")
        if src.crs is None: raise ValueError(f"{path}: missing CRS")
        if not (math.isclose(abs(src.res[0]),30,abs_tol=1) and math.isclose(abs(src.res[1]),30,abs_tol=1)):
            raise ValueError(f"{path}: expected native 30 m pixels, got {src.res}")
        if src.width<PATCH or src.height<PATCH: raise ValueError(f"{path}: at least {PATCH}x{PATCH} pixels required")
        desc=[x.upper() if x else "" for x in src.descriptions]
        if any(desc) and desc!=BANDS: raise ValueError(f"{path}: band descriptions must be {BANDS}, got {desc}")
        return {"path":path,"width":src.width,"height":src.height,"crs":str(src.crs),
                "transform":tuple(src.transform),"nodata":src.nodata,"band_descriptions":desc}

def validate_stack(paths):
    if len(paths)!=4: raise ValueError("Exactly four HLS frames are required by this checkpoint configuration")
    dates=[acquisition_date(p) for p in paths]
    if dates!=sorted(dates) or len(set(dates))!=4: raise ValueError("HLS scenes must be unique and chronological")
    meta=[validate_file(p) for p in paths]
    first=meta[0]
    for item in meta[1:]:
        if any(item[k]!=first[k] for k in ("width","height","crs","transform")):
            raise ValueError("All four HLS scenes must share exactly the same grid, CRS and dimensions")
    return dates,meta

def read_context(path,row,col):
    with rasterio.open(path) as src:
        top=row-PATCH//2; left=col-PATCH//2
        if top<0 or left<0 or top+PATCH>src.height or left+PATCH>src.width:
            raise ValueError(f"{path}: centre lacks a complete 224x224 context window")
        window=Window(left,top,PATCH,PATCH)
        raw=src.read(window=window).astype(np.float32)
        valid=np.all(np.isfinite(raw),axis=0)
        if src.nodata is not None: valid &= np.all(raw!=src.nodata,axis=0)
        valid &= np.all(raw>=0,axis=0)
        fraction=float(valid.mean())
        if fraction<0.95: raise ValueError(f"{path}: valid context coverage {fraction:.1%}; 95% required")
        p99=float(np.percentile(raw[:,valid],99))
        if p99<100 or p99>15000:
            raise ValueError(f"{path}: expected HLS scaled reflectance, p99={p99:.1f}")
        norm=(raw-MEAN[:,None,None])/STD[:,None,None]
        norm[:,~valid]=0.0
        return norm,fraction,p99,tuple(src.window_transform(window))

def extract(paths,lat,lon,prefix):
    dates,meta=validate_stack(paths)
    frames=[]; coverage=[]; p99s=[]; transforms=[]; centers=[]
    for path in paths:
        with rasterio.open(path) as src: row,col=rasterio.transform.rowcol(src.transform,lon,lat)
        centers.append([int(row),int(col)])
        data,cov,p99,transform=read_context(path,row,col)
        frames.append(data); coverage.append(cov); p99s.append(p99); transforms.append(transform)
    if len(set(transforms))!=1: raise ValueError("HLS context windows do not align across dates")
    # Shape expected by Prithvi: batch, channels, time, height, width.
    array=np.stack(frames,axis=1)[None,...].astype(np.float32)
    device=torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model=BACKBONE_REGISTRY.build("prithvi_eo_v2_tiny_tl",pretrained=True,num_frames=4,
                                  coords_encoding=["time","location"])
    model.eval().to(device)
    image=torch.from_numpy(array).to(device)
    temporal=torch.tensor([[[d.year,d.timetuple().tm_yday-1] for d in dates],
                           ],dtype=torch.float32,device=device)
    location=torch.tensor([[lon,lat]],dtype=torch.float32,device=device)
    with torch.inference_mode(): features=model(image,temporal_coords=temporal,location_coords=location)
    if isinstance(features,(tuple,list)): features=features[-1]
    if not torch.is_tensor(features) or features.ndim!=3:
        raise RuntimeError("Expected TerraTorch backbone tokens with shape [batch,tokens,embedding_dim]")
    tokens=features[0].detach().float().cpu().numpy()
    spatial=tokens[1:] if tokens.shape[0]>1 else tokens
    pooled=spatial.mean(axis=0)
    np.savez_compressed(prefix+".npz",tokens=tokens.astype(np.float32),pooled_embedding=pooled.astype(np.float32))
    result={"status":"contextual_features_extracted","model":"ibm-nasa-geospatial/Prithvi-EO-2.0-tiny-TL",
      "model_variant":"prithvi_eo_v2_tiny_tl","device":str(device),"source":"NASA HLS V2",
      "band_order":BANDS,"source_pixel_size_m":30,"patch_pixels":[PATCH,PATCH],
      "patch_ground_footprint_m":[PATCH*30,PATCH*30],"dates":[d.isoformat() for d in dates],
      "center_latitude":lat,"center_longitude":lon,"center_pixels_per_scene":centers,
      "valid_pixel_fraction_per_scene":coverage,"reflectance_p99_per_scene":p99s,
      "token_shape":list(tokens.shape),"pooled_embedding_dimension":int(pooled.shape[0]),
      "outputs":{"features":prefix+".npz"},"input_files":meta,
      "interpretation":"Contextual representation only; not a cavity probability, underground detection, or depth estimate.",
      "limitations":["224x224 at 30 m covers about 6.72 km x 6.72 km.",
       "A 100 m2 target is far below this input's spatial support and cannot be resolved.",
       "The model is pretrained for general Earth observation, not underground cavity detection.",
       "Feature utility requires independent positive and negative reference sites."]}
    with open(prefix+".json","w",encoding="utf-8") as f: json.dump(result,f,ensure_ascii=False,indent=2)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-files",nargs=4,required=True,help="Four HLS V2 GeoTIFFs, oldest first")
    p.add_argument("--center-lat",type=float,required=True); p.add_argument("--center-lon",type=float,required=True)
    p.add_argument("--output-prefix",default="prithvi-context")
    a=p.parse_args()
    if not math.isfinite(a.center_lat) or not -90<=a.center_lat<=90: p.error("Invalid latitude")
    if not math.isfinite(a.center_lon) or not -180<=a.center_lon<=180: p.error("Invalid longitude")
    try: print(json.dumps(extract(a.data_files,a.center_lat,a.center_lon,a.output_prefix),ensure_ascii=False,indent=2)); return 0
    except Exception as e:
        print(json.dumps({"status":"not_run","error_type":type(e).__name__,"error":str(e)},ensure_ascii=False),file=sys.stderr); return 2
if __name__=="__main__": raise SystemExit(main())
