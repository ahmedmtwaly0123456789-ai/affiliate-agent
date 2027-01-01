#!/usr/bin/env python3
"""Conservative quality gates for comparing satellite surface observations."""
import argparse, json, math, sys
from datetime import datetime

def finite(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)

def parse_time(v):
    if not isinstance(v,str) or not v.strip(): raise ValueError("missing acquisition timestamp")
    d=datetime.fromisoformat(v.replace("Z","+00:00"))
    if d.tzinfo is None: raise ValueError("timestamp must include timezone")
    return d

def axes(v):
    if finite(v) and v>0: return float(v),float(v)
    if isinstance(v,(list,tuple)) and len(v)==2 and all(finite(x) and x>0 for x in v): return float(v[0]),float(v[1])
    if isinstance(v,dict):
        a,b=v.get("axis_1_m"),v.get("axis_2_m")
        if finite(a) and finite(b) and a>0 and b>0: return float(a),float(b)
    raise ValueError("native effective resolution is missing or invalid")

def spatial(obs,minimum):
    side=obs.get("target_side_m")
    if not finite(side) or side<=0: return "insufficient_evidence","missing_or_invalid_target_side"
    try: a,b=axes(obs.get("effective_resolution_m"))
    except ValueError: return "insufficient_evidence","missing_or_invalid_native_effective_resolution"
    count=[side/a,side/b]
    if min(count)<minimum: return "not_observable",{"resolution_elements_per_axis":count}
    return "pass",{"resolution_elements_per_axis":count}

def assess_pair(left,right,temporal_window_hours,minimum_elements_per_axis=3.0):
    if not isinstance(left,dict) or not isinstance(right,dict): raise ValueError("left and right must be objects")
    if not finite(temporal_window_hours) or temporal_window_hours<0: raise ValueError("temporal window must be nonnegative and finite")
    if not finite(minimum_elements_per_axis) or minimum_elements_per_axis<=0: raise ValueError("minimum elements must be positive and finite")
    out={"method_version":"cross-sensor-comparability-v1","status":None,"comparison_permitted":False,"gates":{},"interpretation":"Satellite surface comparison quality control only; not subsurface confirmation."}
    spatial_results=[]
    for label,obs in (("left",left),("right",right)):
        state,detail=spatial(obs,minimum_elements_per_axis)
        out["gates"][label+"_spatial_support"]={"status":state,"detail":detail}
        spatial_results.append((label,state,detail))
    # Evaluate both observations before deciding: the verdict must not depend on pair order.
    failed=[(label,detail) for label,state,detail in spatial_results if state=="not_observable"]
    if failed:
        label,detail=failed[0]
        out.update(status="not_observable",reason=label+":target_below_declared_native_resolution_support")
        return out
    missing=[(label,detail) for label,state,detail in spatial_results if state!="pass"]
    if missing:
        label,detail=missing[0]
        out.update(status="insufficient_evidence",reason=label+":"+str(detail))
        return out
    left_family,right_family=left.get("sensor_family"),right.get("sensor_family")
    if left_family and right_family and left_family==right_family:
        out.update(status="not_comparable",reason="observations_share_sensor_family_not_independent_cross_sensor_evidence")
        out["gates"]["sensor_family_independence"]={"status":"fail","sensor_family":left_family}
        return out
    left_group,right_group=left.get("dependency_group"),right.get("dependency_group")
    if left_group and right_group and left_group==right_group:
        out.update(status="not_comparable",reason="observations_share_dependency_group")
        out["gates"]["acquisition_dependency"]={"status":"fail","dependency_group":left_group}
        return out
    try: delta=abs((parse_time(left.get("acquired_at"))-parse_time(right.get("acquired_at"))).total_seconds())/3600
    except (ValueError,TypeError) as e: out.update(status="not_comparable",reason="invalid_acquisition_time:"+str(e)); return out
    out["gates"]["temporal_alignment"]={"status":"pass" if delta<=temporal_window_hours else "fail","absolute_difference_hours":delta,"declared_window_hours":float(temporal_window_hours)}
    if delta>temporal_window_hours: out.update(status="not_comparable",reason="acquisitions_outside_declared_temporal_window"); return out
    for obs in (left,right):
        for k in ("registration_error_m","registration_tolerance_m"):
            if not finite(obs.get(k)) or obs[k]<0: out.update(status="not_comparable",reason="missing_or_invalid_"+k); return out
    error=max(left["registration_error_m"],right["registration_error_m"])
    tolerance=min(left["registration_tolerance_m"],right["registration_tolerance_m"])
    out["gates"]["co_registration"]={"status":"pass" if error<=tolerance else "fail","max_estimated_error_m":error,"strictest_declared_tolerance_m":tolerance}
    if error>tolerance: out.update(status="not_comparable",reason="co_registration_error_exceeds_declared_tolerance"); return out
    for field in ("processing_consistent","radiometric_consistent"):
        ok=left.get(field) is True and right.get(field) is True
        out["gates"][field]={"status":"pass" if ok else "fail"}
        if not ok: out.update(status="not_comparable",reason=field+"_not_verified"); return out
    if left.get("quality_status")!="adequate" or right.get("quality_status")!="adequate":
        out.update(status="insufficient_evidence",reason="data_quality_not_adequate"); return out
    out["gates"]["data_quality"]={"status":"pass"}
    if left.get("uncertainty_bounded") is not True or right.get("uncertainty_bounded") is not True:
        out.update(status="insufficient_evidence",reason="uncertainty_not_bounded"); return out
    out["gates"]["uncertainty"]={"status":"pass"}
    key=left.get("comparison_key")
    if not isinstance(key,str) or not key or key!=right.get("comparison_key"):
        out.update(status="not_comparable",reason="comparison_key_missing_or_mismatched"); return out
    a,b=left.get("normalized_signal"),right.get("normalized_signal")
    if not finite(a) or not finite(b): out.update(status="insufficient_evidence",reason="normalized_signal_missing_or_invalid"); return out
    out.update(comparison_key=key,comparison_permitted=True,normalized_signal_difference=float(a-b))
    out["status"]="concordant_surface_only" if ((a == 0 and b == 0) or (a > 0 and b > 0) or (a < 0 and b < 0)) else "discordant_surface_only"
    out["caveat"]="Agreement is descriptive only, not independent subsurface confirmation. Do not assign the same comparison key to physically different indicators."
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",required=True); p.add_argument("--output",default="-")
    p.add_argument("--minimum-elements-per-axis",type=float,default=3.0,help="Internal conservative heuristic, not a universal sensor threshold.")
    a=p.parse_args()
    try:
        payload=json.load(open(a.input,encoding="utf-8"))
        result=assess_pair(payload["left"],payload["right"],payload["temporal_window_hours"],a.minimum_elements_per_axis)
        rendered=json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)
        if a.output=="-": print(rendered)
        else: open(a.output,"w",encoding="utf-8").write(rendered+"\n")
        return 0
    except Exception as e:
        print(json.dumps({"status":"invalid_input","error":str(e)},ensure_ascii=False),file=sys.stderr); return 2
if __name__=="__main__": raise SystemExit(main())
