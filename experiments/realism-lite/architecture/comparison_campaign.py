"""Provider-neutral campaign contract, local-only, no execution or release.
Adapts already captured outputs. Separate display-proxy, scene-linear and
in-game lanes; an attestation is not independent proof of alignment.
"""
import hashlib,json,math,re
from pathlib import Path
SCHEMA="deckbild-comparison-v1"
KINDS={"identity","deckbild","official_nvidia","community_port","unofficial_nvidia_client","conventional","synthetic_control"}
LANES={"static_srgb8","temporal_proxy_fp32","temporal_scene_linear_fp32","game_capture"}
STAGES={"pre_ui","post_ui","unknown"}
def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(p):
    require(p.is_file() and not p.is_symlink(),"missing/unsafe file")
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def digest(s):return isinstance(s,str) and re.fullmatch(r"[a-f0-9]{64}",s) is not None
def token(s):return isinstance(s,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,80}",s) is not None
def integer(x,lo,hi):return type(x) is int and lo<=x<=hi
def extent(x):return type(x) is list and len(x)==2 and all(integer(v,2,8192) for v in x)
def fields(d,k):return type(d) is dict and set(d)==set(k.split())
def text(x):return isinstance(x,str) and 0<len(x.strip())<=500
def plan(p):
    require(fields(p,"schema lane stage cases"),"plan fields")
    require(p["schema"]==SCHEMA and p["lane"] in LANES and p["stage"] in STAGES,"plan identity")
    require(type(p["cases"]) is list and 1<=len(p["cases"])<=128,"case count")
    ids=set();families={}
    for c in p["cases"]:
        require(fields(c,"id family split input_sha256 render_extent output_extent frames reset_indices warmup_frames settings_sha256"),"case fields")
        require(token(c["id"]) and c["id"] not in ids and token(c["family"]) and c["split"] in ("development","holdout"),"case identity")
        ids.add(c["id"]);require(families.setdefault(c["family"],c["split"])==c["split"],"family split leakage")
        require(digest(c["input_sha256"]) and digest(c["settings_sha256"]) and extent(c["render_extent"]) and extent(c["output_extent"]),"input identity")
        require(integer(c["frames"],1,600) and integer(c["warmup_frames"],0,c["frames"]-1),"frame count")
        r=c["reset_indices"];require(type(r) is list and bool(r) and r[0]==0 and all(integer(x,0,c["frames"]-1) for x in r) and r==sorted(set(r)),"resets")
        if p["lane"]=="static_srgb8":require(c["frames"]==1 and r==[0],"static not temporal")
    return p
def canonical_hash(d):return hashlib.sha256(json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def receipt(p,r):
    plan(p)
    require(fields(r,"schema plan_sha256 provider runs"),"receipt fields")
    require(r["schema"]==SCHEMA and r["plan_sha256"]==canonical_hash(p),"plan mismatch")
    v=r["provider"]
    require(fields(v,"kind name version binary_sha256 model_sha256 hardware driver precision license_basis route input_features"),"provider fields")
    require(v["kind"] in KINDS and digest(v["binary_sha256"]) and (v["model_sha256"] is None or digest(v["model_sha256"])),"provider identity")
    require(all(text(v[k]) for k in ("name","version","hardware","driver","precision","license_basis","route")),"provider provenance")
    f=v["input_features"]
    require(type(f) is list and f==sorted(set(f)) and set(f)<={"color","depth","motion","validity","exposure","history","jitter","reset","material","normal","scene"} and ("color" in f or (v["kind"]=="conventional" and f==["scene"])),"feature declaration")
    require(type(r["runs"]) is list and len(r["runs"])==len(p["cases"]),"missing cases")
    for c,a in zip(p["cases"],r["runs"]):
        require(fields(a,"id input_sha256 settings_sha256 output_sha256 output_extent frames reset_indices aligned status"),"run fields")
        require(all(a[k]==c[k] for k in ("id","input_sha256","settings_sha256","output_extent","frames","reset_indices")),"run alignment")
        require(type(a["aligned"]) is bool and a["status"] in ("complete","unsupported","failed","not_run"),"run status")
        if a["status"]=="complete":require(digest(a["output_sha256"]) and a["aligned"] is True,"unverified output")
        else:require(a["output_sha256"] is None and a["aligned"] is False,"invalid missing output")
    return r
def pair(p,a,b):
    receipt(p,a);receipt(p,b)
    require(a["provider"]["kind"]!=b["provider"]["kind"] or a["provider"]!=b["provider"],"duplicate provider")
    common=[x["id"] for x,y in zip(a["runs"],b["runs"]) if x["status"]==y["status"]=="complete"]
    return {"plan_sha256":canonical_hash(p),"lane":p["lane"],"stage":p["stage"],"providers":[a["provider"],b["provider"]],
            "matched_cases":common,"missing_cases":[c["id"] for c in p["cases"] if c["id"] not in common],
            "same_declared_input_features":a["provider"]["input_features"]==b["provider"]["input_features"],
            "same_declared_hardware_driver":all(a["provider"][k]==b["provider"][k] for k in ("hardware","driver")),
            "alignment_operator_declared":True,"performance_comparison":False,"runtime_approved":False}
def performance(p,a,b,ta,tb):
    """Separate timing scope, exact protocol/device/config; no cross-device FPS winner."""
    compare=pair(p,a,b)
    keys="plan_sha256 provider_sha256 scope device_sha256 protocol_sha256 settings_sha256 warmup repetitions samples_ms"
    for r,t in ((a,ta),(b,tb)):
        require(fields(t,keys),"timing fields")
        require(t["plan_sha256"]==canonical_hash(p) and t["provider_sha256"]==canonical_hash(r["provider"]),"timing identity")
        require(t["scope"] in ("correction_gpu","end_to_end_game","offline_pipeline"),"timing scope")
        require(all(digest(t[k]) for k in ("device_sha256","protocol_sha256","settings_sha256")),"timing context")
        require(integer(t["warmup"],1,10000) and integer(t["repetitions"],10,10000),"timing repetitions")
        require(type(t["samples_ms"]) is list and len(t["samples_ms"])==t["repetitions"] and all(type(x) in (float,int) and math.isfinite(x) and 0<x<=60000 for x in t["samples_ms"]),"timing samples")
    match=compare["same_declared_hardware_driver"] and not compare["missing_cases"] and all(ta[k]==tb[k] for k in ("scope","device_sha256","protocol_sha256","settings_sha256","warmup","repetitions"))
    if not match:return {"comparable":False,"reason":"scope_device_workload_or_coverage_mismatch"}
    def stat(t):
        import statistics
        x=sorted(t["samples_ms"]);return {"mean_ms":statistics.mean(x),"median_ms":statistics.median(x),"p95_ms":x[math.ceil(.95*len(x))-1],"p99_ms":x[math.ceil(.99*len(x))-1],"max_ms":x[-1],"n":len(x)}
    a_stats,b_stats=stat(ta),stat(tb)
    return {"comparable":True,"scope":ta["scope"],"a":a_stats,"b":b_stats,"b_minus_a_ms":{k:b_stats[k]-a_stats[k] for k in ("mean_ms","median_ms","p95_ms","p99_ms","max_ms")},"provenance_declared":True}
