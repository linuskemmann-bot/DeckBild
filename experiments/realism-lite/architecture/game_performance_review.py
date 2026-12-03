"""Counterordered, local Lab gameplay comparison. No new measurement stage.
Reuses exact fixed-report encoding. Reported frametimes are not model GPU
timestamps; operator declarations are not independent device/route proof.
"""
import argparse,json,math,statistics,hashlib
from pathlib import Path
from comparison_campaign import require,fields,canonical_hash,digest,integer,token
from alpha_campaign_gate import manifest
SCHEMA="deckbild-game-performance-v1"
ORDER=("off","on","on","off")
LIMIT=4*1024*1024
SENSORS=("gpu_busy_pct","gpu_temp_c","gpu_power_w","gpu_clock_mhz","ram_used_mib","vram_used_mib","gtt_used_mib")
def freeze(m,settings,device,scene,duration=120):
    manifest(m)
    require(digest(settings) and digest(device) and token(scene) and integer(duration,30,300),"performance plan")
    return {"schema":SCHEMA,"candidate_sha256":canonical_hash(m),"settings_sha256":settings,
            "device_sha256":device,"scene":scene,"extent":m["extent"],"fg_mode":"off",
            "duration_s":duration,"duration_tolerance_s":5,"order":list(ORDER)}
def template(p,m):
    require(p==freeze(m,p["settings_sha256"],p["device_sha256"],p["scene"],p["duration_s"]),"plan mismatch")
    return {"schema":SCHEMA,"plan_sha256":canonical_hash(p),"rows":[
        {"step":i+1,"mode":mode,"status":"not_run","report_sha256":None,"settings_sha256":None,
        "device_sha256":None,"actual_mode_confirmed":None,"fg_off_confirmed":None,
        "scene_conditions_matched":None,"frame_source":None} for i,mode in enumerate(ORDER)]}
def read_report(path,expected,encode):
    require(digest(expected) and path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=LIMIT,"report file")
    with path.open("rb") as f:raw=f.read(LIMIT+1)
    require(len(raw)<=LIMIT and hashlib.sha256(raw).hexdigest()==expected,"report hash")
    r=json.loads(raw);require(encode(r)==raw,"canonical Lab report required")
    return r
def stats(r,p):
    g=r["stages"]["gameplay"]["data"]
    e=r["stages"]["environment"]["data"]
    if not g or not e or r["stages"]["environment"]["status"]!="passed":return None,"missing_environment_or_gameplay"
    seg=g["segments"]
    if g["performance_status"]!="passed" or len(seg)!=g["segments_total"] or not seg:return None,"incomplete_performance"
    if abs(g["duration_s"]-p["duration_s"])>p["duration_tolerance_s"]:return None,"duration_mismatch"
    if any(s["sample_count"]<=0 or not s["mean_frametime_ms"] or s["mean_frametime_ms"]<=0 for s in seg):return None,"missing_timing"
    n=sum(s["sample_count"] for s in seg)
    # A session may include gaps or non-rendering intervals; reject large
    # coverage discrepancy rather than quietly normalizing away missing data.
    total=sum(s["sample_count"]*s["mean_frametime_ms"] for s in seg)
    if not .85<=total/(g["duration_s"]*1000)<=1.15:return None,"timing_coverage_mismatch"
    mean=total/n
    hardware={}
    for k in SENSORS:
        a=[s["hardware"][k] for s in seg if k in s["hardware"]]
        if a:hardware[k]={"mean":sum(v["n"]*v["mean"] for v in a)/sum(v["n"] for v in a),"max":max(v["max"] for v in a),"samples":sum(v["n"] for v in a)}
    return {"lab_version":e["lab_version"],"requested_profile":e["requested_profile"],"duration_s":g["duration_s"],
            "frames":n,"mean_frametime_ms":mean,"fps_from_mean":1000/mean,
            "over_33ms_pct":100*sum(s["over_33ms"] for s in seg)/n,
            "over_50ms_pct":100*sum(s["over_50ms"] for s in seg)/n,
            "segment_quantile_upper_bins_ms":[{"frames":s["sample_count"],"p95":s["p95_ms_upper_bin"],"p99":s["p99_ms_upper_bin"]} for s in seg],
            "hardware":hardware},None
def evaluate(p,m,r,root,encode):
    t=template(p,m)
    require(fields(r,"schema plan_sha256 rows") and r["schema"]==SCHEMA and r["plan_sha256"]==canonical_hash(p),"receipt identity")
    require(type(r["rows"]) is list and len(r["rows"])==4,"receipt slots")
    seen=set();rows=[];last_finish=0
    for a,b in zip(r["rows"],t["rows"]):
        require(type(a) is dict and set(a)==set(b) and type(a["step"]) is int and a["step"]==b["step"] and a["mode"]==b["mode"],"receipt order")
        require(a["status"] in ("complete","not_run","failed","unsupported"),"receipt status")
        item={"step":a["step"],"mode":a["mode"],"status":a["status"],"stats":None,"reason":None}
        if a["status"]!="complete":
            require(all(a[k] is None for k in b if k not in ("step","mode","status")),"unexpected missing data")
            rows.append(item);continue
        require(a["settings_sha256"]==p["settings_sha256"] and a["device_sha256"]==p["device_sha256"],"different device/settings")
        require(all(type(a[k]) is bool for k in ("actual_mode_confirmed","fg_off_confirmed","scene_conditions_matched")) and a["frame_source"] in ("native_confirmed","presentation_only","unknown"),"frame declarations")
        require(digest(a["report_sha256"]),"report identity")
        report=read_report(root/(str(a["step"])+".json"),a["report_sha256"],encode)
        require(report["run_id"] not in seen and report["started_unix"]>=last_finish,"duplicate or out-of-order Lab run")
        seen.add(report["run_id"]);last_finish=report["finished_unix"]
        v,reason=stats(report,p)
        item.update(stats=v,reason=reason,report_sha256=a["report_sha256"],frame_source=a["frame_source"])
        if not all(a[k] for k in ("actual_mode_confirmed","fg_off_confirmed","scene_conditions_matched")):
            item["reason"]="conditions_or_mode_not_confirmed"
        if a["frame_source"]!="native_confirmed":item["reason"]="native_frame_identity_not_confirmed"
        if item["reason"]:item["status"]="partial"
        rows.append(item)
    comparable=all(x["status"]=="complete" for x in rows)
    reason=None
    if comparable:
        a=rows[0]["stats"]
        comparable=all(x["stats"]["lab_version"]==a["lab_version"] and x["stats"]["requested_profile"]==a["requested_profile"] for x in rows)
        if not comparable:reason="lab_version_or_profile_mismatch"
        if a["requested_profile"]["fg"] not in ("off","unknown"):comparable=False;reason="reported_fg_not_off"
    summary=None
    if comparable:
        def combine(mode):
            v=[x["stats"] for x in rows if x["mode"]==mode]
            return {"mean_of_run_mean_ms":statistics.mean(x["mean_frametime_ms"] for x in v),
                    "mean_of_run_fps":statistics.mean(x["fps_from_mean"] for x in v),
                    "mean_over_50ms_pct":statistics.mean(x["over_50ms_pct"] for x in v)}
        a,b=combine("off"),combine("on")
        summary={"off":a,"on":b,"on_minus_off_mean_ms":b["mean_of_run_mean_ms"]-a["mean_of_run_mean_ms"],
                 "on_vs_off_mean_fps_pct":100*(b["mean_of_run_fps"]/a["mean_of_run_fps"]-1),
                 "off_repeat_delta_ms":rows[3]["stats"]["mean_frametime_ms"]-rows[0]["stats"]["mean_frametime_ms"],
                 "on_repeat_delta_ms":rows[2]["stats"]["mean_frametime_ms"]-rows[1]["stats"]["mean_frametime_ms"]}
    return {"schema":"deckbild-game-performance-review-v1","plan_sha256":canonical_hash(p),"candidate_sha256":canonical_hash(m),
            "status":"complete" if comparable else "partial","comparison_reason":reason,
            "rows":rows,"comparison":summary,"operator_declared_conditions":True,
            "independent_native_frame_identity_verified":False,"pooled_percentile_computed":False,
            "model_gpu_cost_measured":False,"runtime_approved":False}
def from_local(p,m,r,root):
    from fixed_report import encode
    return evaluate(p,m,r,root,encode)
if __name__=="__main__":
    from comparison_run import load,write
    a=argparse.ArgumentParser(description=__doc__);sub=a.add_subparsers(dest="command",required=True)
    s=sub.add_parser("prepare")
    s.add_argument("candidate",type=Path);s.add_argument("settings_sha256");s.add_argument("device_sha256");s.add_argument("scene");s.add_argument("out",type=Path);s.add_argument("--duration",type=int,default=120)
    s=sub.add_parser("evaluate")
    for k in ("candidate","plan","receipt","reports","out"):s.add_argument(k,type=Path)
    s.add_argument("--lab-modules",required=True,type=Path)
    x=a.parse_args();m=load(x.candidate)
    if x.command=="prepare":
        p=freeze(m,x.settings_sha256,x.device_sha256,x.scene,x.duration)
        x.out.mkdir(parents=True,exist_ok=False);write(x.out/"plan.json",p);write(x.out/"receipt-template.json",template(p,m))
    else:
        import sys
        require(x.lab_modules.is_dir(),"trusted Lab modules required");sys.path.insert(0,str(x.lab_modules.resolve()))
        result=from_local(load(x.plan),m,load(x.receipt),x.reports)
        with x.out.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,allow_nan=False)
