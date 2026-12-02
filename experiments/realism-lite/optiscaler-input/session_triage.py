"""Offline triage of the allowlisted v2 clipboard report.
Never produces permission to inject, and never joins independent sample clocks.
Run: python session_triage.py report.json
"""
import collections,json,math,sys
from pathlib import Path
from session_observation import STAGES,BACKEND,DETAILS,BINDINGS,SUBMISSION,LIFECYCLE,MAX_SAMPLES,BOOL,INT,SIZES,parse,ZERO

MAX_REPORT=2*1024*1024
TOP={"schema","observed_only","runtime_approved","actual_game_route","execution","malformed","truncated","sample_counts","missing_stages","full_sample_coverage","samples"}

def demand(v,msg):
    if not v:raise ValueError(msg)
def validate(r):
    demand(type(r) is dict and set(r)==TOP,"report schema fields")
    demand(r["schema"]=="deckbild-game-observation-v2" and r["observed_only"] is True,"schema")
    demand(all(r[k] is False for k in ("runtime_approved","actual_game_route","execution")),"unexpected approval")
    demand(type(r["malformed"]) is int and 0<=r["malformed"]<=2**32-1,"malformed count")
    demand(type(r["truncated"]) is bool and type(r["full_sample_coverage"]) is bool,"coverage types")
    rows=r["samples"];counts=r["sample_counts"]
    demand(type(rows) is dict and type(counts) is dict and set(rows)==set(counts)==STAGES,"stage set")
    for stage in STAGES:
        rs=rows[stage];n=counts[stage]
        demand(type(rs) is list and type(n) is int and 0<=len(rs)<=MAX_SAMPLES and len(rs)<=n<=2**32-1,"sample bounds")
        demand(len(rs)==min(n,MAX_SAMPLES),"retained count")
        for row in rs:
            demand(type(row) is dict and row.get("stage")==stage,"row stage")
            keys={"stage","feature_frame",*BOOL[stage],*INT[stage]}
            if stage==BACKEND:keys.update((*SIZES,"pre_exposure","motion_scale","jitter"))
            if stage==DETAILS:keys.update(("provider","camera","color_shape","depth_shape","motion_shape","output_shape"))
            if stage==LIFECYCLE:keys.add("event")
            demand(set(row)==keys,"unexpected row field")
            # Reuse the exact strict log allowlist, including all range checks.
            fields=[]
            for k,v in row.items():
                if k in BOOL[stage]:
                    demand(type(v) is bool,"bool type");v=int(v)
                elif k in INT[stage] or k=="feature_frame":
                    demand(type(v) is int,"int type")
                elif type(v) is list:
                    demand(all(type(x) in (int,float) and math.isfinite(x) for x in v),"array value")
                    sep="x" if k in SIZES else "." if k=="provider" else ","
                    v=sep.join(map(str,v))
                elif k in ("stage","event"):demand(type(v) is str and v.isascii(),"enum type")
                else:demand(type(v) in (int,float) and math.isfinite(v),"scalar type")
                fields.append(f"{k}={v}")
            fields.extend(k+"=0" for k in ZERO[stage])
            demand(parse("DeckBild Realism report: "+" ".join(fields))==row,"invalid row")
    missing=sorted(s for s in STAGES if counts[s]==0)
    demand(r["missing_stages"]==missing,"missing stages")
    demand(r["truncated"]==any(n>MAX_SAMPLES for n in counts.values()),"truncated coverage")
    demand(r["full_sample_coverage"]==(not r["malformed"] and not r["truncated"] and not missing),"coverage flag")
    return rows

# Exact constants from SDK 7539ae8, ffx_upscale.h and ffx_api_types.h.
COLOR={2:"RGBA32_FLOAT",10:"RGBA16_FLOAT"}
DEPTH={41:"R32_FLOAT"}
MOTION={16:"RG32_FLOAT",34:"RG16_FLOAT"}
READ=4;UAV=2;DISPLAY_MV=2;JITTER_MV=4;REVERSED=8;INFINITE=16;NONLINEAR=256

def triage(r):
    rows=validate(r)
    issues=collections.Counter()
    formats=collections.Counter()
    sizes=collections.Counter()
    providers=collections.Counter()
    def mark(k,condition):
        if condition:issues[k]+=1
    for a in rows[BACKEND]:
        w,h=a["render"];tw,th=a["target"]
        sizes[(w,h,tw,th)]+=1
        formats[(a["color_fmt"],a["depth_fmt"],a["motion_fmt"],a["output_fmt"])]+=1
        mark("render_outside_budget",not(4<=w<=1600 and 4<=h<=1080 and w*h<=1024000))
        mark("target_outside_budget",not(w<=tw<=1600 and h<=th<=1080))
        for k,mapping in (("color",COLOR),("depth",DEPTH),("motion",MOTION)):
            mark(k+"_format_not_supported",a[k+"_fmt"] not in mapping)
            mark(k+"_extent_mismatch",a[k+"_size"]!=a["render"])
            mark(k+"_declared_state_not_compute_read",a[k+"_state"]!=READ)
        mark("output_extent_mismatch",a["output_size"]!=a["target"])
        mark("output_declared_state_not_uav",a["output_state"]!=UAV)
        mark("declared_read_missing",not a["declared_read"])
        mark("direct_list_missing",not a["direct_list"])
        mark("device_not_healthy",not a["device_ok"])
        mark("fg_config_not_off",not a["fg_config_off"])
        mark("extension_chain_present",a["extension_chain"])
        mark("pre_exposure_outside_range",not(1/1024<=a["pre_exposure"]<=1024))
        mark("zero_motion_scale",any(v==0 for v in a["motion_scale"]))
    for d in rows[DETAILS]:
        providers[tuple(d["provider"])]+=1
        flags=d["context_flags"];dispatch=d["dispatch_flags"]
        n,f,fov,scale=d["camera"]
        mark("provider_not_qualified_3_1_6",d["provider"]!=[3,1,6])
        mark("display_resolution_motion",bool(flags&DISPLAY_MV))
        mark("jittered_motion_needs_convention",bool(flags&JITTER_MV))
        mark("nonlinear_input_declared",bool(flags&NONLINEAR or dispatch&6))
        mark("debug_view",bool(dispatch&1))
        mark("camera_nonfinite",not d["camera_finite"])
        mark("world_unit_scale_missing_or_invalid",scale<=0)
        mark("reversed_near_far_order",bool(flags&REVERSED) and n>f)
        mark("camera_near_invalid_for_current_adapter",n<=0)
        mark("finite_far_invalid_for_current_adapter",not(flags&INFINITE) and f<=n)
        mark("camera_fov_invalid",not(0<fov<math.pi))
        for k in ("color","depth","motion"):
            mark(k+"_shape_not_supported",d[k+"_shape"]!=[1,1,1,3])
        mark("output_shape_not_supported",d["output_shape"][:3]!=[1,1,1] or not(d["output_shape"][3]&1))
        mark("post_scaling_possible",d["output_scaling"])
        mark("custom_exposure_possible",d["custom_exposure"])
        mark("sharpening_possible",d["sharpening"])
        mark("overlay_possible",d["overlay_possible"])
    for a in rows[BINDINGS]:
        mark("reset_not_observed",not a["reset_observed"])
        mark("bindings_not_known",not a["bindings_known"])
    for a in rows[SUBMISSION]:
        for k in ("list_matched","direct_queue","same_device","close_observed"):
            mark("submission_"+k+"_missing",not a[k])
    events=collections.Counter(a["event"] for a in rows[LIFECYCLE])
    return {"schema":"deckbild-session-triage-v1","observed_only":True,"runtime_approved":False,
            "execution":False,"actual_game_route":False,
            "retained":{s:len(rows[s]) for s in sorted(STAGES)},
            "total_samples":r["sample_counts"],"missing_stages":r["missing_stages"],
            "malformed":r["malformed"],"truncated":r["truncated"],
            "geometries":[{"render":[w,h],"target":[tw,th],"samples":n} for (w,h,tw,th),n in sorted(sizes.items())],
            "formats":[{"color":c,"depth":d,"motion":m,"output":o,"samples":n} for (c,d,m,o),n in sorted(formats.items())],
            "providers":[{"version":list(v),"samples":n} for v,n in sorted(providers.items())],
            "issue_sample_counts":dict(sorted(issues.items())),"lifecycle_events":dict(sorted(events.items())),
            "unproven":["actual_resource_states","native_frame_identity","pre_ui_semantics","color_encoding_and_projection_conventions","owner_and_resource_lifetime","complete_final_binding_restore","actual_gpu_fence_retirement"],
            "note":"Counts concern retained independent streams, not correlated frames. Zero issues is not runtime admission."}

if __name__=="__main__":
    if len(sys.argv)!=2:raise SystemExit("usage: session_triage.py REPORT.json")
    with Path(sys.argv[1]).open("rb") as f:raw=f.read(MAX_REPORT+1)
    demand(len(raw)<=MAX_REPORT,"report too large")
    def unique(pairs):
        d={}
        for k,v in pairs:
            demand(k not in d,"duplicate JSON key");d[k]=v
        return d
    print(json.dumps(triage(json.loads(raw,object_pairs_hook=unique)),allow_nan=False,indent=2))
