#!/usr/bin/env python3
"""Summarize regional terrain context from a Copernicus DEM raster."""
import argparse,json,math,sys
import numpy as np
import rasterio
from rasterio.mask import mask
from rasterio.warp import transform_geom
def polygon(b):
 w,s,e,n=b
 return {"type":"Polygon","coordinates":[[[w,s],[e,s],[e,n],[w,n],[w,s]]]}
def summarize(a):
 v=a[np.isfinite(a)]
 if not v.size:return {"valid_pixels":0}
 return {"valid_pixels":int(v.size),"min_m":float(v.min()),"median_m":float(np.median(v)),"max_m":float(v.max()),"std_m":float(v.std())}
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--input",required=True);p.add_argument("--context-bbox",required=True);p.add_argument("--target-bbox",required=True);p.add_argument("--output",default="dem-terrain.json");a=p.parse_args()
 try:
  cb=[float(x) for x in a.context_bbox.split(",")];tb=[float(x) for x in a.target_bbox.split(",")]
  with rasterio.open(a.input) as src:
   if src.crs is None:raise ValueError("DEM raster has no CRS.")
   geom=transform_geom("EPSG:4326",src.crs,polygon(cb));data,transform=mask(src,[geom],crop=True,filled=False)
   elev=data[0].astype("float32").filled(np.nan)
   if data.shape[0]>1:elev[data[1].filled(0)<=0]=np.nan
   if src.nodata is not None:elev[data[0].data==src.nodata]=np.nan
   valid=np.isfinite(elev)
   if valid.sum()<9:terrain={"status":"insufficient_spatial_sampling","valid_pixels":int(valid.sum()),"elevation":summarize(elev)}
   else:
    if src.crs.is_geographic:
     lat=(cb[1]+cb[3])/2;dx=abs(transform.a)*111320*math.cos(math.radians(lat));dy=abs(transform.e)*111320
    else:dx=abs(transform.a);dy=abs(transform.e)
    filled=np.where(valid,elev,np.nanmedian(elev));gy,gx=np.gradient(filled,dy,dx)
    slope=np.degrees(np.arctan(np.hypot(gx,gy)));rough=np.abs(np.gradient(gx,axis=1))+np.abs(np.gradient(gy,axis=0))
    terrain={"status":"regional_terrain_context","elevation":summarize(elev),"slope_degrees":summarize(np.where(valid,slope,np.nan)),"roughness_gradient":summarize(np.where(valid,rough,np.nan)),"pixel_spacing_approx_m":{"x":dx,"y":dy}}
   result={"source":"Copernicus DEM GLO-90","context_bbox_wgs84":cb,"target_bbox_wgs84":tb,"terrain":terrain,"interpretation":"Regional surface topography only; not a cavity detector."}
  with open(a.output,"w") as f:json.dump(result,f,indent=2)
  print(json.dumps(result,indent=2))
 except Exception as e:print(json.dumps({"ok":False,"error":str(e)}),file=sys.stderr);return 2
 return 0
if __name__=="__main__":raise SystemExit(main())
