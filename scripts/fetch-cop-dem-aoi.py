#!/usr/bin/env python3
"""Fetch Copernicus DEM GLO-90 regional terrain context."""
import argparse,json,math,os,sys,urllib.parse,urllib.request,urllib.error
TOKEN_URL="https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
PROCESS_URL="https://sh.dataspace.copernicus.eu/process/v1"
EVALSCRIPT="""//VERSION=3
function setup(){return {input:[{bands:["DEM","dataMask"],units:"DN"}],output:{bands:2,sampleType:"FLOAT32"}};}
function evaluatePixel(s){return [s.DEM,s.dataMask];}
"""
def make_bbox(lat,lon,side,buffer):
 if not all(map(math.isfinite,[lat,lon,side,buffer])) or not -90<=lat<=90 or not -180<=lon<=180 or abs(lat)>=89.9 or side<=0 or buffer<0: raise ValueError("Invalid AOI parameters.")
 total=side+2*buffer; dy=total/2/111320; dx=total/2/(111320*math.cos(math.radians(lat)))
 return [lon-dx,lat-dy,lon+dx,lat+dy]
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--center-lat",type=float,required=True);p.add_argument("--center-lon",type=float,required=True);p.add_argument("--side-meters",type=float,default=10);p.add_argument("--buffer-meters",type=float,default=100);p.add_argument("--output",default="copernicus-dem-glo90.tif");a=p.parse_args()
 try:
  if a.side_meters>5000 or a.buffer_meters>10000: raise ValueError("AOI exceeds configured maximum.")
  context=make_bbox(a.center_lat,a.center_lon,a.side_meters,a.buffer_meters)
  client=os.getenv("CDSE_CLIENT_ID");secret=os.getenv("CDSE_CLIENT_SECRET")
  if not client or not secret: raise ValueError("CDSE_CLIENT_ID and CDSE_CLIENT_SECRET are required.")
  data=urllib.parse.urlencode({"grant_type":"client_credentials","client_id":client,"client_secret":secret}).encode()
  req=urllib.request.Request(TOKEN_URL,data=data,headers={"Content-Type":"application/x-www-form-urlencoded"},method="POST")
  try:
   with urllib.request.urlopen(req,timeout=45) as r: token=json.loads(r.read())["access_token"]
  except urllib.error.HTTPError as e: raise RuntimeError("Copernicus OAuth failed: HTTP "+str(e.code)) from None
  width=max(1,min(512,math.ceil((a.side_meters+2*a.buffer_meters)/90)))
  body={"input":{"bounds":{"bbox":context,"properties":{"crs":"http://www.opengis.net/def/crs/OGC/1.3/CRS84"}},"data":[{"type":"dem","dataFilter":{"demInstance":"COPERNICUS_90"},"processing":{"upsampling":"NEAREST","downsampling":"BILINEAR","egm":False}}]},"output":{"width":width,"height":width,"responses":[{"identifier":"default","format":{"type":"image/tiff"}}]},"evalscript":EVALSCRIPT}
  req=urllib.request.Request(PROCESS_URL,data=json.dumps(body).encode(),headers={"Authorization":"Bearer "+token,"Content-Type":"application/json","Accept":"image/tiff"},method="POST")
  try:
   with urllib.request.urlopen(req,timeout=120) as r: payload=r.read();ctype=r.headers.get("Content-Type","")
  except urllib.error.HTTPError as e: raise RuntimeError("DEM Process API failed: HTTP "+str(e.code)+": "+e.read(1000).decode(errors="replace")) from None
  if not(payload.startswith(b"II*\\x00") or payload.startswith(b"MM\\x00*")): raise RuntimeError("DEM request did not return a GeoTIFF.")
  with open(a.output,"wb") as f:f.write(payload)
  meta={"sensor":"Copernicus DEM GLO-90","dem_instance":"COPERNICUS_90","native_resolution_m":90,"requested_grid_spacing_approx_m":(a.side_meters+2*a.buffer_meters)/width,"context_bbox_wgs84":context,"raster":{"width":width,"height":width,"bytes":len(payload),"content_type":ctype},"limitations":["90 m terrain model is regional context only; it cannot resolve 10 x 10 m cavities.","Output grid spacing does not improve source resolution.","DEM is surface elevation, not subsurface imaging."]}
  with open(a.output+".json","w") as f:json.dump(meta,f,indent=2)
  print(json.dumps(meta,indent=2))
 except Exception as e:print(json.dumps({"ok":False,"error":str(e)}),file=sys.stderr);return 2
 return 0
if __name__=="__main__":raise SystemExit(main())
