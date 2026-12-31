#!/usr/bin/env python3
"""Discover Landsat 8/9 L2 scenes in the CDSE STAC catalogue (metadata only)."""
import argparse,json,sys,urllib.request,urllib.error
from datetime import date
ENDPOINT="https://stac.dataspace.copernicus.eu/v1/search"
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--bbox",required=True);p.add_argument("--start-date",required=True);p.add_argument("--end-date",required=True);p.add_argument("--output",default="landsat-catalog.json");p.add_argument("--limit",type=int,default=100);a=p.parse_args()
 try:
  box=[float(x) for x in a.bbox.split(",")]
  if len(box)!=4 or box[0]>=box[2] or box[1]>=box[3]:raise ValueError("Invalid WGS84 bbox.")
  start,end=date.fromisoformat(a.start_date),date.fromisoformat(a.end_date)
  if start>end:raise ValueError("Invalid date range.")
  body={"collections":["landsat-ot-l2"],"bbox":box,"datetime":start.isoformat()+"T00:00:00Z/"+end.isoformat()+"T23:59:59Z","limit":max(1,min(100,a.limit))}
  req=urllib.request.Request(ENDPOINT,data=json.dumps(body).encode(),headers={"Content-Type":"application/json","Accept":"application/geo+json"},method="POST")
  try:
   with urllib.request.urlopen(req,timeout=90) as r:payload=json.loads(r.read())
  except urllib.error.HTTPError as e:raise RuntimeError("CDSE STAC Landsat query failed: HTTP "+str(e.code)+": "+e.read(1000).decode(errors="replace")) from None
  scenes=[]
  for item in payload.get("features",[]):
   props=item.get("properties",{})
   scenes.append({"id":item.get("id"),"datetime":props.get("datetime"),"platform":props.get("platform"),"cloud_cover":props.get("eo:cloud_cover"),"collection":item.get("collection"),"assets":list((item.get("assets") or {}).keys()),"license":item.get("license")})
  result={"source":"Copernicus Data Space STAC","collection":"landsat-ot-l2","query":{"bbox_wgs84":box,"start_date":start.isoformat(),"end_date":end.isoformat()},"scene_count_returned":len(scenes),"next_link_available":any(x.get("rel")=="next" for x in payload.get("links",[])),"scenes":scenes,"data_status":"catalog_metadata_only","limitations":["Metadata discovery only; Landsat pixels are not downloaded or processed.","Collection availability may be limited; check results per query.","Landsat multispectral pixels are typically 30 m and cannot resolve a 10 x 10 m target."]}
  with open(a.output,"w") as f:json.dump(result,f,indent=2)
  print(json.dumps({"ok":True,"scenes":len(scenes),"output":a.output,"next_link_available":result["next_link_available"]},indent=2))
 except Exception as e:print(json.dumps({"ok":False,"error":str(e)}),file=sys.stderr);return 2
 return 0
if __name__=="__main__":raise SystemExit(main())
