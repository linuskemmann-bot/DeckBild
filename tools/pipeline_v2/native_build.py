"""V2 native qualification matrix: reuse verified V11 recipe, immutable reference and caller.

The migration deliberately supports the existing FP32 ABI only. A changed
architecture/weight set requires an independent quality/export contract.
"""
import argparse,hashlib,json,os,re,shutil,subprocess,sys,zipfile
from pathlib import Path
from prepare_native import apply,require,sha,ROOT,SRC,FILES
PLAN=Path(__file__).with_name("native-build-plan.json")
SHADERS=("compose50","compose51","read50","read51","cnn50","cnn51","pack50","pack51")
VARIANTS={"pack-stem":("pack-stem",("pack50","pack51")),"tile":("residual-tile",("cnn50","cnn51")),
          "pack-stem-tile":(["pack-stem","residual-tile"],("pack50","pack51","cnn50","cnn51"))}
PROFILES={"800p":(853,533,1280,800),"glasses":(747,720,1120,1080),"900p":(1067,600,1600,900)}
def pin(p,extra=()):
    require(set(p)=={"run","revision","artifact","sha256",*extra},"pin fields")
    require(type(p["run"]) is int and p["run"]>0 and type(p["artifact"]) is int and p["artifact"]>0,"pin IDs")
    require(re.fullmatch(r"[a-f0-9]{40}",p["revision"]) and all(re.fullmatch(r"[a-f0-9]{64}",p[k]) for k in ("sha256",*extra)),"pin digest")
def plan():
    m=json.loads(PLAN.read_bytes())
    require(set(m)=={"schema","contract","mode","model","compiler_revision","upstream_revision","sdk_revision","reference","caller","variants","runtime_approved","physical_game_approved"} and m["schema"]=="deckbild-native-build-plan-v2" and m["contract"]=="v11-fp32-11x16-dilation-1-4" and m["mode"] in ("review-only","fresh-review"),"plan")
    require(m["runtime_approved"] is False and m["physical_game_approved"] is False,"approval")
    pin(m["model"]);pin(m["reference"],("dll_sha256",));pin(m["caller"],("exe_sha256",))
    for k in ("compiler_revision","upstream_revision","sdk_revision"):require(re.fullmatch("[a-f0-9]{40}",m[k]),"dependency revision")
    seen=set()
    for v in m["variants"]:
        expected={"id","transform","changed_shaders"}
        if m["mode"]=="review-only":expected|={"software_run","software_revision","historical_build"}
        require(set(v)==expected and v["id"] in VARIANTS and v["id"] not in seen,"variant")
        t,s=VARIANTS[v["id"]];require(v["transform"]==t and tuple(v["changed_shaders"])==s,"variant recipe")
        if m["mode"]=="review-only":
            require(type(v["software_run"]) is int and v["software_run"]>0 and re.fullmatch("[a-f0-9]{40}",v["software_revision"]),"software evidence")
            pin(v["historical_build"])
        seen.add(v["id"])
    require(bool(seen),"empty matrix")
    return m
def api(path):
    return json.loads(subprocess.check_output(["gh","api","repos/linuskemmann-bot/DeckBild/"+path],timeout=45))
def run_ok(run,revision):
    r=api("actions/runs/"+str(run))
    require(r["id"]==run and r["head_sha"]==revision and r["status"]=="completed" and r["conclusion"]=="success","run proof")
    j=api("actions/runs/"+str(run)+"/jobs?per_page=100")
    require(j["total_count"]==len(j["jobs"]) and len(j["jobs"])>0 and all(x["conclusion"]=="success" for x in j["jobs"]),"jobs proof")
def fetch(p,out):
    run_ok(p["run"],p["revision"])
    a=api("actions/artifacts/"+str(p["artifact"]))
    require(a["expired"] is False and a["digest"]=="sha256:"+p["sha256"] and a["workflow_run"]["id"]==p["run"],"artifact proof")
    with out.open("xb") as f:subprocess.run(["gh","api","repos/linuskemmann-bot/DeckBild/actions/artifacts/"+str(p["artifact"])+"/zip"],stdout=f,check=True,timeout=180)
    require(sha(out)==p["sha256"],"artifact bytes")
def selected(m,key):
    return next(v for v in m["variants"] if v["id"]==key)
def matrix(m):
    return {"include":[{"id":v["id"]} for v in m["variants"]]}
def assemble(m,v,compiler,reference=False):
    require(subprocess.check_output(["git","-C",str(compiler.parent),"rev-parse","HEAD"],text=True).strip()==m["compiler_revision"],"compiler checkout")
    for folder,key in ((("ffx-headers","sdk_revision"),) if reference else (("upstream","upstream_revision"),("ffx-headers","sdk_revision"))):
        require(subprocess.check_output(["git","-C",folder,"rev-parse","HEAD"],text=True).strip()==m[key],"dependency checkout")
    model=Path("v11.zip").resolve();fetch(m["model"],model)
    work=Path("assembled").resolve()
    root,cc=apply(model,compiler.resolve(),work,{"extra":None if reference else v["transform"]})
    build=Path("build");build.mkdir()
    for n in FILES:shutil.copyfile(root/n,SRC/n)
    shutil.copyfile(cc,build/"fused-compile.cpp")
    shutil.copyfile(work/"model.json",build/"model.json")
    print("V2_BUILD_ASSEMBLED",v["id"],flush=True)
def shader(raw,n):
    r=re.search(rb'static const unsigned char deckbild_'+n.encode()+rb'\[\]=\{[^}]+\};',raw)
    require(r is not None,"shader missing "+n);return r.group(0)
def verify_inputs(m,v):
    historical=m["mode"]=="review-only"
    pins=[("reference",m["reference"]),("caller",m["caller"])]
    if historical:
        run_ok(v["software_run"],v["software_revision"])
        pins.append(("historical",v["historical_build"]))
    for k,p in pins:
        fetch(p,Path(k+".zip"))
        # Exact trusted archives, still reject paths and excessive expansion.
        with zipfile.ZipFile(k+".zip") as z:
            require(len(z.infolist())<=512 and sum(i.file_size for i in z.infolist())<=256*1024*1024,"archive size")
            require(all(not i.filename.startswith("/") and ".." not in Path(i.filename).parts and "\\" not in i.filename and ":" not in i.filename for i in z.infolist()),"archive paths")
            z.extractall(k)
    a,b,h=map(Path,("reference","review","historical"))
    require(sha(a/"OptiScaler.dll")==m["reference"]["dll_sha256"] and sha(Path("caller/alpha-native-owner.exe"))==m["caller"]["exe_sha256"],"reference/caller bytes")
    require(Path("caller/Caller.revision").read_text().strip()==m["caller"]["revision"],"caller revision")
    shutil.copyfile("caller/alpha-native-owner.exe",a/"alpha-native-owner.exe")
    require(sha(b/"OptiScaler.dll")== (b/"OptiScaler.sha256").read_text().strip(),"new DLL hash")
    identities=[(a,m["reference"]["revision"]),(b,os.environ["GITHUB_SHA"])]
    if historical:identities.append((h,v["historical_build"]["revision"]))
    for p,rev in identities:
        e=json.loads((p/"evidence.json").read_text(encoding="utf-8-sig"))
        require(e["host_commit"]==rev and e["actual_game_route"] is False and e["runtime_approved"] is False,"binary evidence")
    for n in ("alpha-native-review-abi.h","deckbild-qualified-weights.h"):
        require(all((p/n).read_bytes()==(b/n).read_bytes() for p,_ in identities),"ABI/weight drift")
    for p,_ in identities:require(json.loads((p/"model.json").read_bytes())==json.loads((b/"model.json").read_bytes()),"model identity")
    aa,bb=[(p/"deckbild-precompiled.h").read_bytes() for p in (a,b)]
    hh=(h/"deckbild-precompiled.h").read_bytes() if historical else None
    for n in SHADERS:
        if historical:require(shader(bb,n)==shader(hh,n),"historical bytecode changed: "+n)
        require((shader(aa,n)!=shader(bb,n))==(n in v["changed_shaders"]),"unrelated or missing change: "+n)
    rec=(b/"runway-host-recorder.h").read_bytes()
    if historical:require(rec.replace(b"\r\n",b"\n")== (h/"runway-host-recorder.h").read_bytes().replace(b"\r\n",b"\n"),"recorder differs")
    require(b"dispatch(4," not in rec and b"dispatch(5,0,1,dep,off,size)" in rec and b"dispatch(5,dep,4,0,off,size)" in rec,"recorder route")
    print("V2_NATIVE_INPUTS_AND_SHADER_SCOPE_PASS",v["id"],"historical="+str(int(historical)),flush=True)
def finish(m,v):
    r=json.loads(Path("fusion-comparison.json").read_bytes())
    require(r["status"]=="passed" and len(r["comparisons"])==9 and all(c["bit_exact"] is True for c in r["comparisons"]) and r["runtime_approved"] is False and r["physical_game_approved"] is False and r["physical_hardware_attested"] is False,"native result")
    out=dict(schema="deckbild-native-build-receipt-v2",variant=v["id"],run_id=os.environ["GITHUB_RUN_ID"],revision=os.environ["GITHUB_SHA"],plan_sha256=sha(PLAN),dll_sha256=sha(Path("review/OptiScaler.dll")),historical_shader_identity=m["mode"]=="review-only",frames=18,exact_pairs=9,fixture_only=True,runtime_approved=False,physical_game_approved=False)
    Path("native-receipt.json").write_text(json.dumps(out,indent=2,sort_keys=True)+"\n")
    print("V2_NATIVE_BUILD_QUALIFIED",v["id"],flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("stage",choices=("matrix","profile-matrix","assemble","assemble-reference","verify","finish"));p.add_argument("variant",nargs="?");p.add_argument("--compiler",type=Path);a=p.parse_args();m=plan()
    if a.stage=="matrix":print(json.dumps(matrix(m),separators=(",",":")))
    elif a.stage=="profile-matrix":
        print(json.dumps({"include":[{"id":v["id"],"profile":k,"size":" ".join(map(str,dim))} for v in m["variants"] for k,dim in PROFILES.items()]},separators=(",",":")))
    elif a.stage=="assemble-reference":assemble(m,{"id":"reference"},a.compiler,reference=True)
    else:
        v=selected(m,a.variant)
        if a.stage=="assemble":assemble(m,v,a.compiler)
        elif a.stage=="verify":verify_inputs(m,v)
        else:finish(m,v)
