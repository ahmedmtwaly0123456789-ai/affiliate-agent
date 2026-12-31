#!/usr/bin/env python3
"""Build quarterly multi-temporal Sentinel-1/2 surface-indicator comparisons."""
import argparse, calendar, json, math, os, subprocess, sys
from datetime import date, datetime, timezone

def add_months(value, months):
    m0=value.month-1+months
    year=value.year+m0//12
    month=m0%12+1
    return date(year,month,min(value.day,calendar.monthrange(year,month)[1]))

def periods(start,end,interval):
    cursor=start; out=[]
    while cursor<=end:
        nxt=add_months(cursor,interval)
        last=min(end,date.fromordinal(nxt.toordinal()-1))
        out.append((cursor,last)); cursor=nxt
    return out

def run(cmd,env=None): subprocess.run(cmd,check=True,env=env)
def read_json(path):
    with open(path,encoding="utf-8") as f: return json.load(f)
def bbox_arg(v): return ",".join(str(x) for x in v)
def delta(a,b): return None if a is None or b is None else float(a)-float(b)
def make_bbox(lat,lon,side):
 half=side/2;dy=half/111320;dx=half/(111320*math.cos(math.radians(lat)))
 return [lon-dx,lat-dy,lon+dx,lat+dy]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--center-lat",type=float,required=True); p.add_argument("--center-lon",type=float,required=True)
    p.add_argument("--side-meters",type=float,default=10); p.add_argument("--buffer-meters",type=float,default=100)
    p.add_argument("--start-date",required=True); p.add_argument("--end-date",required=True)
    p.add_argument("--interval-months",type=int,default=3,choices=[1,2,3,6])
    p.add_argument("--max-periods",type=int,default=12); p.add_argument("--output",default="temporal-report.json")
    p.add_argument("--plan-only",action="store_true"); a=p.parse_args()
    try:
        start,end=date.fromisoformat(a.start_date),date.fromisoformat(a.end_date)
        if start>end: raise ValueError("START_DATE must not be after END_DATE.")
        if not (-90<=a.center_lat<=90 and -180<=a.center_lon<=180): raise ValueError("Invalid WGS84 center.")
        if not (1<=a.side_meters<=10 and 0<=a.buffer_meters<=1000): raise ValueError("Target side must be 1–10 m (maximum 100 m²); buffer 0–1000 m.")
        windows=periods(start,end,a.interval_months)
        if len(windows)<4: raise ValueError(f"At least 4 temporal periods are required for recurrence assessment; requested {len(windows)}. Expand the date range or shorten the interval.")
        if len(windows)>a.max_periods: raise ValueError(f"Requested {len(windows)} periods exceeds max-periods={a.max_periods}.")
        plan=[{"start_date":x.isoformat(),"end_date":y.isoformat()} for x,y in windows]
        if a.plan_only:
            print(json.dumps({"ok":True,"period_count":len(plan),"interval_months":a.interval_months,"periods":plan},indent=2)); return 0
        env=os.environ.copy(); env["SIDE_METERS"]=str(a.side_meters); env["BUFFER_METERS"]=str(a.buffer_meters)
        target_bbox=make_bbox(a.center_lat,a.center_lon,a.side_meters)
        context_bbox=make_bbox(a.center_lat,a.center_lon,a.side_meters+2*a.buffer_meters)
        run([sys.executable,"scripts/fetch-cop-dem-aoi.py","--center-lat",str(a.center_lat),"--center-lon",str(a.center_lon),"--side-meters",str(a.side_meters),"--buffer-meters",str(a.buffer_meters),"--output","copernicus-dem-glo90.tif"],env)
        run([sys.executable,"scripts/analyze-dem-raster.py","--input","copernicus-dem-glo90.tif","--context-bbox",bbox_arg(context_bbox),"--target-bbox",bbox_arg(target_bbox),"--output","dem-terrain.json"],env)
        run([sys.executable,"scripts/discover-landsat-aoi.py","--bbox",bbox_arg(context_bbox),"--start-date",a.start_date,"--end-date",a.end_date,"--output","landsat-catalog.json"],env)
        ancillary={"dem_metadata":read_json("copernicus-dem-glo90.tif.json"),"terrain":read_json("dem-terrain.json"),"landsat_catalog":read_json("landsat-catalog.json")}
        results=[]
        for i,(ps,pe) in enumerate(windows,1):
            tag=f"p{i:02d}-{ps.isoformat()}-{pe.isoformat()}"
            s2=f"{tag}-sentinel2.tif"; s1=f"{tag}-sentinel1.tif"
            common=["--center-lat",str(a.center_lat),"--center-lon",str(a.center_lon),"--side-meters",str(a.side_meters),"--buffer-meters",str(a.buffer_meters),"--start-date",ps.isoformat(),"--end-date",pe.isoformat()]
            run([sys.executable,"scripts/fetch-sentinel2-aoi.py",*common,"--output",s2],env)
            run([sys.executable,"scripts/fetch-sentinel1-aoi.py",*common,"--output",s1],env)
            m2=read_json(s2+".json"); m1=read_json(s1+".json")
            if m2["target_bbox_wgs84"]!=m1["target_bbox_wgs84"]: raise ValueError(f"Sentinel AOI mismatch in {tag}.")
            optical=f"{tag}-optical.json"; radar=f"{tag}-radar.json"
            run([sys.executable,"scripts/analyze-optical-raster.py","--input",s2,"--bbox",bbox_arg(m2["context_bbox_wgs84"]),"--target-bbox",bbox_arg(m2["target_bbox_wgs84"]),"--output",optical],env)
            run([sys.executable,"scripts/analyze-sar-raster.py","--input",s1,"--context-bbox",bbox_arg(m1["context_bbox_wgs84"]),"--target-bbox",bbox_arg(m1["target_bbox_wgs84"]),"--output",radar],env)
            results.append({"period":{"start":ps.isoformat(),"end":pe.isoformat()},"period_id":tag,"sentinel2_metadata":m2,"sentinel1_metadata":m1,"optical":read_json(optical),"radar":read_json(radar)})
        changes=[]
        for prev,cur in zip(results,results[1:]):
            oi={}
            for key in ("NDVI","NDWI","NDBI","BSI"):
                before=prev["optical"].get("target_indices",{}).get(key,{}).get("median")
                after=cur["optical"].get("target_indices",{}).get(key,{}).get("median")
                oi[key]={"previous_target_median":before,"current_target_median":after,"delta":delta(after,before)}
            ri={}
            for key in ("VV_dB","VH_dB","VH_VV_ratio"):
                before=prev["radar"].get("target_stats",{}).get(key,{}).get("median")
                after=cur["radar"].get("target_stats",{}).get(key,{}).get("median")
                ri[key]={"previous_target_median":before,"current_target_median":after,"delta":delta(after,before)}
            changes.append({"from_period":prev["period"],"to_period":cur["period"],"optical_target_change":oi,"radar_target_change":ri})
        report={"report_type":"multi_temporal_surface_indicator_screening","method_version":"quarterly-s1-s2-change-screen-v1","created_at_utc":datetime.now(timezone.utc).isoformat(),
          "aoi":{"center_latitude":a.center_lat,"center_longitude":a.center_lon,"target_side_meters":a.side_meters,"context_buffer_meters":a.buffer_meters,"target_bbox_wgs84":results[0]["sentinel2_metadata"]["target_bbox_wgs84"],"context_bbox_wgs84":results[0]["sentinel2_metadata"]["context_bbox_wgs84"]},
          "temporal_design":{"interval_months":a.interval_months,"period_count":len(results),"periods":plan,"compositing":"One least-cloud Sentinel-2 composite and one Sentinel-1 period product per interval; not a per-scene time series."},
          "period_results":results,"between_period_changes":changes,"ancillary_sources":ancillary,
          "quality_and_interpretation":{"status":"exploratory_surface_change_screening","limitations":[
            "Surface reflectance and radar backscatter changes only; no direct subsurface observation.",
            "Rainfall, soil moisture, vegetation seasonality, cultivation, construction, sensor geometry and processing can cause changes unrelated to cavities.",
            "Output spacing is not native sensor resolution; a very small target may be sub-pixel.",
            "Sentinel-2 SCL classes are masked when the six-band SCL-enabled product is present; legacy five-band rasters remain unmasked and are explicitly flagged.",
            "Copernicus DEM GLO-90 has approximately 90 m native resolution and is regional context only.",
            "Landsat discovery is best-effort metadata only; unavailable catalogue queries are recorded and do not stop Sentinel processing.",
            "No cavity probability or depth estimate is produced."],
            "validation_required":"Compare known positive and negative reference sites; use geographic holdout testing and independent field/geophysical evidence."}}
        with open(a.output,"w",encoding="utf-8") as f: json.dump(report,f,indent=2,ensure_ascii=False)
        print(json.dumps({"ok":True,"periods_processed":len(results),"changes_computed":len(changes),"output":a.output,"status":report["quality_and_interpretation"]["status"]},indent=2)); return 0
    except Exception as exc:
        print(json.dumps({"ok":False,"error":str(exc)},ensure_ascii=False),file=sys.stderr); return 2

if __name__=="__main__": raise SystemExit(main())
