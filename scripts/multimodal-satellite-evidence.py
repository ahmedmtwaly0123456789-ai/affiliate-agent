#!/usr/bin/env python3
"""Build a traceable, conservative multimodal satellite surface-evidence ledger."""
import argparse, hashlib, importlib.util, json, math, sys
from collections import defaultdict
from datetime import datetime

FAMILIES=("optical","sar_backscatter","insar_deformation")
SENSOR_FAMILY_BY_EVIDENCE={"optical":"sentinel-2","sar_backscatter":"sentinel-1","insar_deformation":"sentinel-1"}

def finite(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)

def valid_time(x):
    if not isinstance(x,str): return False
    try: return datetime.fromisoformat(x.replace("Z","+00:00")).tzinfo is not None
    except ValueError: return False

def valid_resolution(x):
    if finite(x): return x>0
    if isinstance(x,(list,tuple)) and len(x)==2: return all(finite(v) and v>0 for v in x)
    if isinstance(x,dict): return all(finite(x.get(k)) and x[k]>0 for k in ("axis_1_m","axis_2_m"))
    return False

def assess_item(item):
    required=("sensor","indicator","target_side_m")
    missing=[k for k in required if item.get(k) is None]
    if missing: return False,"missing_core_fields:"+",".join(missing)
    if not isinstance(item["sensor"],str) or not item["sensor"].strip(): return False,"invalid_sensor"
    if not isinstance(item["indicator"],str) or not item["indicator"].strip(): return False,"invalid_indicator"
    if not finite(item["target_side_m"]) or item["target_side_m"]<=0: return False,"invalid_target_side_m"
    gaps=[]
    if not valid_resolution(item.get("effective_resolution_m")): gaps.append("missing_or_invalid_native_effective_resolution")
    if not valid_time(item.get("acquired_at")): gaps.append("exact_acquisition_timestamp_unavailable")
    for k in ("registration_error_m","registration_tolerance_m"):
        if not finite(item.get(k)) or item[k]<0: gaps.append("missing_or_invalid_"+k)
    for k in ("processing_consistent","radiometric_consistent"):
        if item.get(k) is not True: gaps.append(k+"_not_verified")
    if item.get("quality_status")!="adequate": gaps.append("data_quality_not_adequate")
    if item.get("uncertainty_bounded") is not True: gaps.append("uncertainty_not_bounded")
    return True,gaps

def temporal_summary(t):
    if not isinstance(t,dict): return {"status":"not_provided","recurring_indicators":[]}
    return {"status":t.get("status","unknown"),"period_count":t.get("period_count"),
      "assessable_indicator_count":t.get("assessable_indicator_count"),
      "not_observable_indicator_count":t.get("not_observable_indicator_count"),
      "recurring_indicators":t.get("recurring_surface_contrasts",[]),
      "interpretation":"Temporal recurrence is repeated surface evidence, not an independent sensor or cavity label."}

def deep_summary(m):
    if m is None: return {"status":"not_provided"}
    if not isinstance(m,dict): return {"status":"rejected","reason":"model_metadata_must_be_object"}
    if m.get("model_role")!="feature_extractor" or m.get("output_type") not in ("embedding","feature_map"):
        return {"status":"rejected","reason":"Only documented feature-extractor embeddings/feature maps are accepted; unvalidated predictions are not fusion evidence."}
    required=("model_id","checkpoint_id","input_sensor","pretraining_domain")
    missing=[k for k in required if not m.get(k)]
    if missing: return {"status":"insufficient_metadata","missing_fields":missing}
    return {"status":"representation_only","model_id":m["model_id"],"checkpoint_id":m["checkpoint_id"],
      "input_sensor":m["input_sensor"],"pretraining_domain":m["pretraining_domain"],
      "validation_domain":m.get("validation_domain"),"validation_status":m.get("validation_status","not_independently_validated_for_project_target"),
      "interpretation":"Contextual representation only; not cavity detection or depth estimation."}

def insar_processing_summary(records):
    if records is None: records=[]
    if not isinstance(records,list): raise ValueError("insar_processing_products must be an array.")
    accepted=[]; rejected=[]
    for i,item in enumerate(records):
        if not isinstance(item,dict):
            rejected.append({"index":i,"reason":"product_record_not_object"}); continue
        summary=item.get("product_summary")
        if item.get("method_version")!="hyp3-insar-results-v1":
            rejected.append({"index":i,"reason":"unsupported_method_version"}); continue
        if item.get("download_performed") is not True or not isinstance(item.get("job_id"),str) or not item["job_id"].strip():
            rejected.append({"index":i,"reason":"missing_verified_download_or_job_id"}); continue
        if not isinstance(summary,dict) or not isinstance(summary.get("rasters"),list):
            rejected.append({"index":i,"reason":"missing_product_summary_or_rasters"}); continue
        accepted.append({
            "method_version":item["method_version"],"job_id":item["job_id"],
            "job_status":item.get("job_status"),"download_performed":True,
            "downloaded_file_count":item.get("downloaded_file_count"),
            "downloaded_files":item.get("downloaded_files"),
            "product_summary":summary,"scientific_guardrails":item.get("scientific_guardrails",[]),
            "source_file":item.get("source_file"),
            "interpretation":"Processing provenance only; not a measured LOS displacement observation, independent evidence vote, cavity label, or depth estimate."
        })
    return {"status":"provenance_available" if accepted else "not_provided",
            "product_count":len(accepted),"products":accepted,"rejected_records":rejected,
            "evidence_vote_count":0,
            "interpretation":"HyP3 product inventory is retained separately. Raster inventory and coherence metadata are not converted into deformation measurements."}


def insar_stack_validation_summary(item):
    if item is None: return {"status":"not_provided","evidence_vote_count":0,"time_series_inversion_performed":False}
    if not isinstance(item,dict) or item.get("method_version")!="hyp3-insar-los-stack-validation-v1":
        return {"status":"rejected_invalid_report","evidence_vote_count":0,"time_series_inversion_performed":False}
    if item.get("time_series_inversion_performed") is not False:
        return {"status":"rejected_non_validation_report","evidence_vote_count":0,"time_series_inversion_performed":False}
    return {
        "status":item.get("status"),
        "pair_count":item.get("pair_count"),
        "rejected_pair_count":item.get("rejected_pair_count"),
        "unique_acquisition_count":item.get("unique_acquisition_count"),
        "network_connected":item.get("network_connected"),
        "effective_resolution_m":item.get("effective_resolution_m"),
        "target_scale_observable":item.get("target_scale_observable"),
        "pass_direction":item.get("pass_direction"),
        "reference_point":item.get("reference_point"),
        "scientific_guardrails":item.get("scientific_guardrails",[]),
        "source_file":item.get("source_file"),
        "evidence_vote_count":0,
        "time_series_inversion_performed":False,
        "interpretation":"Stack compatibility validation only; no deformation trend, cavity probability, or depth is computed."
    }


def build_ledger(payload):
    if not isinstance(payload,dict): raise ValueError("Input must be a JSON object.")
    observations=payload.get("observations",[])
    if not isinstance(observations,list): raise ValueError("observations must be an array.")
    groups=defaultdict(list); rejected=[]
    for i,item in enumerate(observations):
        if not isinstance(item,dict): rejected.append({"index":i,"reason":"observation_not_object"}); continue
        family=item.get("family")
        if family not in FAMILIES: rejected.append({"index":i,"reason":"unsupported_or_missing_family"}); continue
        ok,gaps=assess_item(item)
        if not ok: rejected.append({"index":i,"family":family,"reason":gaps}); continue
        signal=item.get("normalized_signal")
        if not finite(signal):
            gaps=list(gaps)+["normalized_signal_unavailable"]
        identity=item.get("observation_id")
        if not isinstance(identity,str) or not identity.strip():
            identity_source={
                "family":family,"sensor":item["sensor"],"indicator":item["indicator"],
                "source_product":item.get("source_product"),"source_uri":item.get("source_uri"),
                "acquired_at":item.get("acquired_at"),"acquisition_window":item.get("acquisition_window")
            }
            identity="obs-"+hashlib.sha256(json.dumps(identity_source,sort_keys=True,separators=(",",":"),default=str).encode()).hexdigest()[:16]
        sensor_family=item.get("sensor_family") or SENSOR_FAMILY_BY_EVIDENCE[family]
        dependency_group=item.get("dependency_group")
        if not dependency_group:
            dependency_basis=item.get("source_product") or item.get("acquired_at") or item.get("acquisition_window") or "unknown-acquisition"
            dependency_group=f"{sensor_family}:{dependency_basis}"
        groups[family].append({
          "observation_id":identity,
          "sensor":item["sensor"],"sensor_family":sensor_family,"dependency_group":dependency_group,
          "independence_class":"dependent_within_dependency_group",
          "indicator":item["indicator"],"acquired_at":item.get("acquired_at"),
          "acquisition_window":item.get("acquisition_window"),
          "target_side_m":item["target_side_m"],"effective_resolution_m":item["effective_resolution_m"],
          "pixel_spacing_m":item.get("pixel_spacing_m"),"quality_status":item.get("quality_status","unknown"),
          "uncertainty_bounded":item.get("uncertainty_bounded") is True,"comparison_key":item.get("comparison_key"),
          "normalized_signal":item.get("normalized_signal"),"source_product":item.get("source_product"),
          "source_uri":item.get("source_uri"),"registration_error_m":item.get("registration_error_m"),
          "registration_tolerance_m":item.get("registration_tolerance_m"),"processing_consistent":item.get("processing_consistent"),
          "radiometric_consistent":item.get("radiometric_consistent"),"quality_gaps":gaps,
          "assessability_status":"assessable_metadata_complete" if not gaps else "insufficient_metadata"
        })
    summary={}
    for family in FAMILIES:
        items=groups[family]
        complete=sum(x["assessability_status"]=="assessable_metadata_complete" for x in items)
        signal_count=sum(finite(x.get("normalized_signal")) for x in items)
        summary[family]={"status":("evidence_available" if signal_count and signal_count==len(items) and complete==len(items) else "evidence_available_with_quality_gaps") if signal_count else "not_available",
          "observation_count":len(items),"signal_available_observation_count":signal_count,"assessable_observation_count":complete,
          "indicators":sorted({x["indicator"] for x in items}),"sensors":sorted({x["sensor"] for x in items}),
          "observations":items,"independence_rule":"Indicators within one sensor family are correlated/contextual and count as one family, not independent votes."}
    comparisons=[]; keyed=defaultdict(list)
    for items in groups.values():
        for item in items:
            if item["comparison_key"] and finite(item["normalized_signal"]) and not item["quality_gaps"]:
                keyed[item["comparison_key"]].append(item)
    engine_path=__file__.replace("multimodal-satellite-evidence.py","cross-sensor-comparability.py")
    try:
        spec=importlib.util.spec_from_file_location("cross_sensor_comparability",engine_path)
        engine=importlib.util.module_from_spec(spec); spec.loader.exec_module(engine)
        for key,items in keyed.items():
            for i in range(len(items)):
                for j in range(i+1,len(items)):
                    if items[i]["sensor"]!=items[j]["sensor"]:
                        result=engine.assess_pair(items[i],items[j],payload.get("temporal_window_hours",72))
                        result["left_observation_id"]=items[i]["observation_id"]
                        result["right_observation_id"]=items[j]["observation_id"]
                        comparisons.append(result)
    except Exception as exc:
        comparisons.append({"status":"comparison_engine_unavailable","reason":str(exc)})
    available=[k for k,v in summary.items() if v["signal_available_observation_count"]>0]
    insar_products=insar_processing_summary(payload.get("insar_processing_products",[]))\n    insar_stack=insar_stack_validation_summary(payload.get("insar_los_stack_validation"))
    return {"method_version":"multimodal-satellite-evidence-ledger-v1","aoi":payload.get("aoi"),
      "scope":"Satellite-only surface evidence. HyP3 InSAR product provenance may be retained separately, but no LOS displacement signal is inferred by the ledger. No underground imaging or depth estimation.",
      "insar_processing_products":insar_products,"insar_los_stack_validation":insar_stack,
      "integration_status":"multi_family_surface_evidence_available" if len(available)>=2 else "single_family_surface_evidence" if available else "insufficient_satellite_evidence",
      "evidence_family_count":len(available),"evidence_families":summary,"temporal_assessment":temporal_summary(payload.get("temporal_assessment")),
      "deep_learning":deep_summary(payload.get("deep_learning")),"cross_sensor_comparisons":comparisons,"rejected_observations":rejected,
      "fusion_policy":{"numeric_fusion_score":None,"cavity_probability":None,"depth_estimate_m":None,"rules":[
        "Do not count NDVI, NDWI, NDBI and BSI as independent votes.",
        "Keep SAR backscatter and InSAR displacement separate; they are different observables.",
        "Temporal repeats are not independent sensors.",
        "Foundation-model embeddings are representations only without a separately validated target-specific model.",
        "Only compare observations with a shared physically justified comparison_key after all comparability gates pass.",
        "Missing metadata remains explicit; do not impute it.",
        "Observations without finite measured signal values remain in the ledger for traceability but do not count as available evidence."]},
      "scientific_guardrails":["Surface anomalies are not proof of an underground cavity.",
        "Satellite-only observations do not directly measure cavity depth at 20-25 m.",
        "A 1-10 m target is sub-pixel or inadequately sampled by current Sentinel-1/2 products.",
        "Resampling and extra indices do not create new spatial information.",
        "Synthetic tests are not ground truth or detection-performance evidence."],
      "required_validation":"Use independently labelled positive and negative sites with geographic and temporal holdouts before performance claims."}

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--input",required=True); p.add_argument("--output",default="-"); a=p.parse_args()
    try:
        with open(a.input,encoding="utf-8") as f: result=build_ledger(json.load(f))
        out=json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)
        if a.output=="-": print(out)
        else:
            with open(a.output,"w",encoding="utf-8") as f: f.write(out+"\n")
        return 0
    except Exception as e:
        print(json.dumps({"ok":False,"error":str(e)},ensure_ascii=False),file=sys.stderr); return 2
if __name__=="__main__": raise SystemExit(main())
