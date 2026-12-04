"""Offline readiness gate for the final *device* receipt, not a producer or an uploader.
A supplied report is evidence, not cryptographic device authentication or alpha approval.
No legacy backend gate is required when the new direct and readback protocols prove inputs.
"""
import argparse,json,math,re
from pathlib import Path
from direct_input_schema import canonical as canonical_direct
from live_readback_schema import canonical as canonical_live,summarize
EXPECTED={(1280,800),(1120,1080),(1600,900)}
def finite(v):return type(v) in (int,float) and math.isfinite(v)
def positive(v):return finite(v) and v>0
def timing_ok(f):
    cases=f["timing"]["cases"]
    if {tuple(c["output_extent"]) for c in cases}!=EXPECTED or len(cases)!=3:return False
    return all(
        c["modes"].get(mode) and all(positive(x["frequency"]) and positive(x["fsr_ticks"])
          and (mode=="bypass" or positive(x["model_ticks"])) for x in c["modes"][mode])
        for c in cases for mode in ("bypass","same-on"))
def temporal_ok(r):
    return (all(finite(x) for x in r["jitter"]+r["motion_scale"])
       and positive(r["pre_exposure"]) and positive(r["camera_near"])
       and positive(r["camera_far"]) and r["camera_far"]>r["camera_near"]
       and positive(r["vertical_fov"]))
def matches(r,d):
    return (d["route"]==3 and d["depth_fmt"]==28 and d["motion_fmt"]==18 and
      d["depth_state"]==d["motion_state"]==4 and not d["reset"] and
      d["render"]==r["render"] and d["depth_size"]==r["depth"] and d["motion_size"]==r["motion"]
      and all(math.isclose(a,b,rel_tol=1e-6,abs_tol=1e-6) for a,b in zip(d["motion_scale"],r["scale"])))
def evaluate(report,lab_version="0.4.51"):
    checks={}
    def test(name,fn):
        try:checks[name]=bool(fn())
        except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError):checks[name]=False
    try:
        run=report["run_id"];st=report["stages"];e=st["environment"]["data"];f=st["fsr"]["data"];h=st["hardware"]["data"];g=st["gameplay"]["data"]
    except (KeyError,TypeError):
        return {"report_ready":False,"checks":{"report_structure":False},"not_proven_by_report":["private delivery provenance","profile cleanup","alpha/runtime approval"]}
    test("report_structure",lambda:report["schema"]=="deckbild-fixed-measurement-v1" and isinstance(run,str) and re.fullmatch(r"[a-f0-9]{32}",run) and report["execution"] is False and report["runtime_approved"] is False)
    test("lab_version_profile",lambda:e["lab_version"]==lab_version and e["requested_profile"]["app_id"]==292030 and e["requested_profile"]["scale"]=="fsr3" and e["requested_profile"]["fg"]=="off")
    test("physical_isolated_gpu",lambda:all(st[k]["status"]=="passed" for k in ("environment","hardware","fsr")) and h["complete"] is True and h["software_test"] is False and f["physical_device_reported"] is True and f["adapter"][:2]==[4098,5173])
    test("three_resolution_gpu_timings",lambda:timing_ok(f))
    test("isolated_reference_parity",lambda:len(f["parity"])>=6 and all(x["off_vs_bypass_max"]==0 and x["same_vs_two_list_max"]==0 for x in f["parity"]))
    test("live_performance",lambda:g["duration_s"]>=120 and g["performance_status"]=="passed" and any(s["sample_count"]>0 and positive(s["fps_from_mean"]) and positive(s["mean_frametime_ms"]) and positive(s["hardware"]["gpu_busy_pct"]["n"]) and finite(s["hardware"]["gpu_busy_pct"]["mean"]) and positive(s["hardware"]["vram_total_mib"]["mean"]) and finite(s["hardware"]["gtt_used_mib"]["mean"]) for s in g["segments"]))
    test("live_dx12_proxy",lambda:g["observer_route_status"]=="reported" and g["observer_route_evidence"]["run_id"]==run and g["observer_route_evidence"]["dx12_proxy_polls"]>0 and g["observer_route_evidence"]["proxy_gate_exact_polls"]>0)
    direct=live=None
    try:direct=canonical_direct(g["direct_input_evidence"],run)
    except (KeyError,ValueError,TypeError,AttributeError):pass
    try:live=canonical_live(g["live_readback_evidence"],run)
    except (KeyError,ValueError,TypeError,AttributeError):pass
    test("direct_game_and_provider_resources",lambda:g["direct_input_status"]=="reported" and direct["malformed"]==0 and {1,3}<= {r["route"] for r in direct["rows"]})
    test("temporal_camera_parameters",lambda:any(r["route"]==1 and temporal_ok(r) for r in direct["rows"]) and any(r["route"]==3 and temporal_ok(r) for r in direct["rows"]))
    test("completed_same_run_gpu_readbacks",lambda:g["live_readback_status"]=="reported" and live["malformed"]==0 and len(live["rows"])>=3)
    test("readback_descriptor_agreement",lambda:live["rows"] and all(any(matches(r,d) for d in direct["rows"]) for r in live["rows"]))
    # Three repeated nonempty paired reads show usable contents. Variation is
    # a separate meaningful-scene criterion, not assumed from descriptors.
    stats=[summarize(r["counters"]) for r in live["rows"]] if live else []
    test("repeated_valid_depth_and_motion",lambda:sum(s["paired_valid_fraction"]>0 for s in stats)>=3)
    test("spatial_depth_variation",lambda:any(s["depth_min"] is not None and s["depth_max"]>s["depth_min"] for s in stats))
    test("nonzero_game_motion",lambda:any(s["motion_max_px"] is not None and s["motion_max_px"]>0 for s in stats))
    test("no_raw_export_or_model_execution",lambda:live["raw_buffer_exported"] is False and live["model_execution"] is False)
    return {"report_ready":all(checks.values()),"checks":checks,"live_readbacks":len(stats),
            "minimum_paired_valid_fraction":min((s["paired_valid_fraction"] for s in stats),default=None),
            "not_proven_by_report":["private delivery provenance","profile cleanup after receipt","exact installed host version","alpha/runtime approval","spatially aligned training pairs"]}
def main():
    p=argparse.ArgumentParser();p.add_argument("report",type=Path);p.add_argument("--lab-version",default="0.4.51");a=p.parse_args()
    result=evaluate(json.loads(a.report.read_text()),a.lab_version);print(json.dumps(result,indent=2));return 0 if result["report_ready"] else 1
if __name__=="__main__":raise SystemExit(main())
