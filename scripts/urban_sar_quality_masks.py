#!/usr/bin/env python3
"""Generate conservative Sentinel-1 urban SAR quality masks.

Requires a calibrated VV/VH raster. Coherence, DEM and incidence-angle rasters
are optional and must be co-registered. Geometry masks are withheld unless all
required geometry inputs are supplied; backscatter alone cannot map layover/shadow.
"""
import argparse,json,sys
from pathlib import Path
import numpy as np
import rasterio

def assess(vv,vh,coherence=None,dem=None,incidence=None,look_azimuth_deg=None,coherence_min=.35):
    if vv.shape!=vh.shape:raise ValueError("VV and VH shapes must match.")
    try:
        coherence_min=float(coherence_min)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("coherence_min must be finite and between 0 and 1.")
    if not np.isfinite(coherence_min) or not 0 <= coherence_min <= 1:
        raise ValueError("coherence_min must be finite and between 0 and 1.")
    valid=np.isfinite(vv)&np.isfinite(vh)&(vv>0)&(vh>0)
    # Compute logarithms only on valid positive samples; avoid log10(0) warnings.
    vv_db=np.full(vv.shape,np.nan,dtype=np.float64)
    vh_db=np.full(vh.shape,np.nan,dtype=np.float64)
    vv_db[valid]=10*np.log10(vv[valid])
    vh_db[valid]=10*np.log10(vh[valid])
    low_signal=valid&((vv_db < -30)|(vh_db < -35))
    coherent=np.ones(vv.shape,bool)
    if coherence is not None:
        if coherence.shape!=vv.shape:raise ValueError("Coherence must be co-registered with VV/VH.")
        coherent=np.isfinite(coherence)&(coherence>=coherence_min)
    low_coherence=valid&~low_signal&~coherent
    geom_status="not_computed_missing_dem_incidence_or_look_azimuth"
    layover=np.zeros(vv.shape,bool);shadow=np.zeros(vv.shape,bool);local_incidence=None
    if dem is not None and incidence is not None and look_azimuth_deg is not None:
        if dem.shape!=vv.shape or incidence.shape!=vv.shape:raise ValueError("DEM and incidence rasters must match SAR grid.")
        # Gradient along horizontal radar look direction; positive means terrain rises toward sensor.
        gy,gx=np.gradient(dem.astype(float))
        az=np.deg2rad(float(look_azimuth_deg))
        slope_toward=np.arctan(gx*np.sin(az)+gy*np.cos(az))
        signed_local=np.deg2rad(incidence.astype(float))-slope_toward
        local_incidence=np.rad2deg(signed_local)
        layover=np.isfinite(local_incidence)&(local_incidence<=0)
        shadow=np.isfinite(local_incidence)&(local_incidence>=90)
        geom_status="approximate_dem_geometry_screen_not_full_radar_ray_tracing"
    accepted=valid&~low_signal&coherent&~layover&~shadow
    return {"valid":valid,"low_signal":low_signal,"low_coherence":low_coherence,"layover":layover,"shadow":shadow,"accepted":accepted,
      "geometry_status":geom_status,"local_incidence_deg":local_incidence,
      "counts":{"valid_backscatter":int(valid.sum()),"low_signal":int(low_signal.sum()),"low_coherence":int(low_coherence.sum()),"layover":int(layover.sum()),"shadow":int(shadow.sum()),"accepted":int(accepted.sum())}}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--input",required=True);p.add_argument("--vv-band",type=int,default=1);p.add_argument("--vh-band",type=int,default=2);p.add_argument("--coherence");p.add_argument("--coherence-band",type=int,default=1);p.add_argument("--coherence-min",type=float,default=.35);p.add_argument("--output-tif",default="urban-sar-quality-mask.tif");p.add_argument("--output-json",default="urban-sar-quality-summary.json");a=p.parse_args()
    try:
        with rasterio.open(a.input) as src:
            if src.crs is None:raise ValueError("SAR raster needs a CRS.")
            vv=src.read(a.vv_band,masked=True).astype("float32").filled(np.nan);vh=src.read(a.vh_band,masked=True).astype("float32").filled(np.nan)
            coherence=None
            if a.coherence:
                with rasterio.open(a.coherence) as cs:
                    if cs.crs!=src.crs or cs.transform!=src.transform or cs.width!=src.width or cs.height!=src.height:raise ValueError("Coherence raster must exactly match SAR grid.")
                    coherence=cs.read(a.coherence_band,masked=True).astype("float32").filled(np.nan)
            r=assess(vv,vh,coherence=coherence,coherence_min=a.coherence_min)
            mask=np.zeros(vv.shape,dtype="uint8");mask[r["valid"]]=1;mask[r["low_signal"]]=2;mask[r["low_coherence"]]=3;mask[r["layover"]]=4;mask[r["shadow"]]=5;mask[r["accepted"]]=6
            profile=src.profile.copy();profile.update(count=1,dtype="uint8",nodata=0,compress="deflate")
            with rasterio.open(a.output_tif,"w",**profile) as dst:dst.write(mask,1);dst.set_band_description(1,"urban_sar_quality_code")
            result={"schema_version":"1.0","module":"urban-sar-quality-masks-v1","input":a.input,"coherence_input":a.coherence,
              "codes":{"0":"invalid","1":"valid_backscatter_not_yet_accepted","2":"low_signal","3":"low_coherence","4":"layover_approximation","5":"shadow_approximation","6":"accepted_for_surface_analysis"},
              "geometry_status":r["geometry_status"],"counts":r["counts"],"screening_thresholds":{"VV_low_signal_db":"< -30 (heuristic; not universal)","VH_low_signal_db":"< -35 (heuristic; not universal)","coherence_min":float(a.coherence_min),"coherence_threshold_applied":a.coherence is not None},"interpretation":"Quality screening for surface-scattering analysis only; thresholds are not a validated urban detector.","limitations":["VV/VH backscatter quality is not subsurface evidence.","GRD amplitude alone cannot generate InSAR coherence; supply a real co-registered coherence product.","Layover/shadow are not computed without DEM, incidence and look geometry; this CLI version deliberately reports them unavailable.","A future DEM geometry implementation must use acquisition-specific orbit/look geometry and be validated against processor masks.","Accepted means eligible for surface-scattering analysis only, not underground detection."]}
            Path(a.output_json).write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8");print(json.dumps(result,indent=2,allow_nan=False));return 0
    except Exception as e:print(json.dumps({"status":"invalid_input","error":str(e)}),file=sys.stderr);return 2
if __name__=="__main__":raise SystemExit(main())
