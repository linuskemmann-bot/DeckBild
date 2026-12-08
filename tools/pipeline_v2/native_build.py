"""V2 native qualification matrix: reuse verified V11 recipe, immutable reference and caller.

The migration deliberately supports the existing FP32 ABI only. A changed
architecture/weight set requires an independent quality/export contract.
"""
import argparse,hashlib,json,os,re,shutil,subprocess,sys,zipfile
from pathlib import Path
from prepare_native import apply,require,sha,ROOT,SRC,FILES
PLAN=Path(__file__).with_name("native-build-plan.json")
def plan_digest():
    """Hash the committed plan bytes; allow only checkout line-ending conversion."""
    revision=subprocess.check_output(["git","-C",str(ROOT),"rev-parse","HEAD"],text=True,timeout=10).strip()
    require(revision==os.environ.get("GITHUB_SHA",revision),"plan checkout revision")
    path=PLAN.relative_to(ROOT).as_posix()
    committed=subprocess.check_output(["git","-C",str(ROOT),"show",revision+":"+path],timeout=10)
    checkout=PLAN.read_bytes()
    require(checkout.replace(b"\r\n",b"\n")==committed.replace(b"\r\n",b"\n"),"plan worktree drift")
    return hashlib.sha256(committed).hexdigest()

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
        elif "adapter" in v:
            require(v["id"]=="pack-stem-tile" and v["adapter"]=="padded-800p-v1","explicit bounded adapter")
            expected.add("adapter")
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
    extra_files=()
    if not reference and v.get("adapter")=="padded-800p-v1":
        from padded_adapter import apply_padded
        adapter=apply_padded(root)
        (build/"padded-adapter.json").write_text(json.dumps(adapter,sort_keys=True,indent=2)+"\n")
        extra_files=("runway-ffx-input.h","runway-alpha-session.h","alpha-device-format-fixture.cpp")
    for n in FILES+extra_files:shutil.copyfile(root/n,SRC/n)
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
    if v.get("adapter")=="padded-800p-v1":
        adapter=json.loads((b/"padded-adapter.json").read_bytes())
        require(adapter["schema"]=="deckbild-padded-fixture-input-v1" and adapter["logical"]==[853,533] and adapter["allocation"]==[936,584] and adapter["runtime_approved"] is False and adapter["physical_game_approved"] is False,"adapter identity")
        for n in ("runway-ffx-input.h","runway-host-recorder.h","runway-alpha-session.h"):
            require(sha(b/n)==adapter["after"][n],"compiled adapter source "+n)
        require(sha(b/"alpha-device-format-fixture.cpp")==adapter["after"]["alpha-device-format-fixture.cpp"],"compiled fixture source")
    print("V2_NATIVE_INPUTS_AND_SHADER_SCOPE_PASS",v["id"],"historical="+str(int(historical)),flush=True)
def fixture_receipt(m,key):
    """Bind the compiled WARP fixture to the same header used by native build."""
    p=Path("build")
    r=dict(schema="deckbild-v2-fixture-build-v1",variant=key,run_id=os.environ["GITHUB_RUN_ID"],revision=os.environ["GITHUB_SHA"],plan_sha256=plan_digest(),exe_sha256=sha(p/"alpha-fixture.exe"),header_sha256=sha(SRC/"deckbild-precompiled.h"),model_sha256=sha(SRC/"deckbild-qualified-weights.h"),recorder_sha256=sha(SRC/"runway-host-recorder.h"),runtime_approved=False)
    if key=="reference":
        fetch(m["reference"],Path("reference.zip"))
        with zipfile.ZipFile("reference.zip") as z:
            require(hashlib.sha256(z.read("OptiScaler.dll")).hexdigest()==m["reference"]["dll_sha256"],"reference DLL")
            for n in ("deckbild-precompiled.h","deckbild-qualified-weights.h","runway-host-recorder.h"):
                require((SRC/n).read_bytes().replace(b"\r\n",b"\n")==z.read(n).replace(b"\r\n",b"\n"),"reference fixture source mismatch "+n)
        r["native_dll_sha256"]=m["reference"]["dll_sha256"]
    else:
        r["native_dll_sha256"]=sha(Path("review/OptiScaler.dll"))
        if selected(m,key).get("adapter")=="padded-800p-v1":
            r["padded_adapter_sha256"]=sha(p/"padded-adapter.json")
    (p/"fixture-receipt.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
    print("V2_FIXTURE_BUILD_BOUND",key,flush=True)
def read_fixture(path,key):
    r=json.loads((path/"fixture-receipt.json").read_bytes())
    fields={"schema","variant","run_id","revision","plan_sha256","exe_sha256","header_sha256","model_sha256","recorder_sha256","runtime_approved","native_dll_sha256"}
    if key!="reference" and selected(plan(),key).get("adapter")=="padded-800p-v1":
        fields.add("padded_adapter_sha256")
        require(re.fullmatch("[a-f0-9]{64}",r.get("padded_adapter_sha256","")),"adapter digest")
    require(set(r)==fields and r["schema"]=="deckbild-v2-fixture-build-v1" and r["variant"]==key and r["run_id"]==os.environ["GITHUB_RUN_ID"] and r["revision"]==os.environ["GITHUB_SHA"] and r["plan_sha256"]==plan_digest() and r["runtime_approved"] is False,"fixture receipt")
    require(sha(path/"alpha-fixture.exe")==r["exe_sha256"],"fixture executable")
    for k in ("exe_sha256","header_sha256","model_sha256","recorder_sha256","native_dll_sha256"):require(re.fullmatch("[a-f0-9]{64}",r[k]),"fixture digest")
    return r
def warp_finish(m,v,profile):
    require(profile in PROFILES,"profile")
    ref=read_fixture(Path("reference-fixture"),"reference");cand=read_fixture(Path("candidate-fixture"),v["id"])
    require(ref["native_dll_sha256"]==m["reference"]["dll_sha256"] and ref["model_sha256"]==cand["model_sha256"],"fixture reference/model")
    r=json.loads(Path("evidence/report.json").read_bytes());dim=PROFILES[profile]
    require(r["schema"]=="v2-fp32-candidate-v1" and r["candidate"]==v["id"] and r["status"]=="passed" and r["fixture_only"] is True and r["runtime_approved"] is False and r["physical_game_approved"] is False and r["render"]==list(dim[:2]) and r["output"]==list(dim[2:]),"WARP result identity")
    require(len(r["runs"])==6 and all(len(x)==3 for x in r["runs"].values()) and len(r["comparisons"])==3 and all(x["active_bit_exact"] is True and x["control_bit_exact"] is True for x in r["comparisons"]),"WARP parity")
    out=dict(schema="deckbild-v2-warp-receipt-v1",variant=v["id"],profile=profile,run_id=os.environ["GITHUB_RUN_ID"],revision=os.environ["GITHUB_SHA"],plan_sha256=plan_digest(),dll_sha256=cand["native_dll_sha256"],fixture_sha256=cand["exe_sha256"],reference_fixture_sha256=ref["exe_sha256"],frames=18,exact_active_pairs=3,runtime_approved=False)
    if v.get("adapter")=="padded-800p-v1" and profile=="800p":
        path=Path("padded-evidence/report.json");q=json.loads(path.read_bytes())
        require(q["schema"]=="deckbild-padded-owner-fixture-v1" and q["status"]=="passed" and q["fixture_only"] is True and q["runtime_approved"] is False and q["physical_game_approved"] is False and q["logical"]==[853,533] and q["allocation"]==[936,584] and q["output"]==[1280,800] and q["fixture_sha256"]==cand["exe_sha256"],"padded report identity")
        require(set(q["runs"])=={"bypass","off","on"} and all(len(x)==3 for x in q["runs"].values()) and len(q["comparisons"])==3 and all(x["control_bit_exact"] is True and x["active_changed"] is True for x in q["comparisons"]) and q["padding_checks"]=={"bypass":[],"off":[91975]*3,"on":[91975]*3},"padded acceptance")
        out["padded_adapter"]=dict(schema="deckbild-padded-adapter-review-v1",frames=9,control_pairs=3,padding_checks=6,pixels_per_check=91975,report_sha256=sha(path),adapter_sha256=cand["padded_adapter_sha256"],fixture_only=True,runtime_approved=False)
        shutil.copyfile(path,Path("evidence/padded-report.json"))
    Path("evidence/warp-receipt.json").write_text(json.dumps(out,sort_keys=True,indent=2)+"\n")
    print("V2_FRESH_WARP_QUALIFIED",v["id"],profile,flush=True)
def aggregate(m):
    rows=[]
    for v in m["variants"]:
        root=Path("receipts");key=v["id"];n=json.loads((root/("native-v2-"+key+"-comparison-evidence")/"native-receipt.json").read_bytes())
        identity=dict(run_id=os.environ["GITHUB_RUN_ID"],revision=os.environ["GITHUB_SHA"],plan_sha256=plan_digest(),variant=key)
        require(n["schema"]=="deckbild-native-build-receipt-v2" and all(n[k]==val for k,val in identity.items()) and n["frames"]==18 and n["exact_pairs"]==9 and n["runtime_approved"] is False and n["physical_game_approved"] is False,"native receipt")
        require(n["historical_shader_identity"]==(m["mode"]=="review-only"),"qualification mode")
        w=[]
        for profile in PROFILES:
            p=json.loads((root/("v2-warp-"+key+"-"+profile)/"warp-receipt.json").read_bytes())
            require(p["schema"]=="deckbild-v2-warp-receipt-v1" and all(p[k]==val for k,val in identity.items()) and p["profile"]==profile and p["dll_sha256"]==n["dll_sha256"] and p["frames"]==18 and p["exact_active_pairs"]==3 and p["runtime_approved"] is False,"WARP receipt")
            if v.get("adapter")=="padded-800p-v1" and profile=="800p":
                pad=p["padded_adapter"];raw=root/("v2-warp-"+key+"-"+profile)/"padded-report.json"
                require(pad["schema"]=="deckbild-padded-adapter-review-v1" and pad["frames"]==9 and pad["control_pairs"]==3 and pad["padding_checks"]==6 and pad["pixels_per_check"]==91975 and pad["runtime_approved"] is False and pad["fixture_only"] is True and pad["report_sha256"]==sha(raw),"padded aggregate")
            else:require("padded_adapter" not in p,"unexpected padded result")
            w.append(p)
        require(len({x["fixture_sha256"] for x in w})==1 and len({x["reference_fixture_sha256"] for x in w})==1,"fixture identity across profiles")
        rows.append(dict(native=n,warp=w))
    out=dict(schema="deckbild-v2-fresh-qualification-v1",status="passed",mode=m["mode"],variants=rows,fixture_only=True,runtime_approved=False,physical_game_approved=False,physical_hardware_attested=False)
    Path("qualification.json").write_text(json.dumps(out,sort_keys=True,indent=2)+"\n")
    print("V2_FRESH_QUALIFICATION_PASS",len(rows),sum(len(x["warp"]) for x in rows),flush=True)
def finish(m,v):
    r=json.loads(Path("fusion-comparison.json").read_bytes())
    require(r["status"]=="passed" and len(r["comparisons"])==9 and all(c["bit_exact"] is True for c in r["comparisons"]) and r["runtime_approved"] is False and r["physical_game_approved"] is False and r["physical_hardware_attested"] is False,"native result")
    out=dict(schema="deckbild-native-build-receipt-v2",variant=v["id"],run_id=os.environ["GITHUB_RUN_ID"],revision=os.environ["GITHUB_SHA"],plan_sha256=plan_digest(),dll_sha256=sha(Path("review/OptiScaler.dll")),historical_shader_identity=m["mode"]=="review-only",frames=18,exact_pairs=9,fixture_only=True,runtime_approved=False,physical_game_approved=False)
    Path("native-receipt.json").write_text(json.dumps(out,indent=2,sort_keys=True)+"\n")
    print("V2_NATIVE_BUILD_QUALIFIED",v["id"],flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("stage",choices=("matrix","profile-matrix","assemble","assemble-reference","verify","finish","fixture-receipt","warp-finish","aggregate"));p.add_argument("variant",nargs="?");p.add_argument("--compiler",type=Path);p.add_argument("--profile");a=p.parse_args();m=plan()
    if a.stage=="matrix":print(json.dumps(matrix(m),separators=(",",":")))
    elif a.stage=="profile-matrix":
        print(json.dumps({"include":[{"id":v["id"],"profile":k,"size":" ".join(map(str,dim))} for v in m["variants"] for k,dim in PROFILES.items()]},separators=(",",":")))
    elif a.stage=="assemble-reference":assemble(m,{"id":"reference"},a.compiler,reference=True)
    elif a.stage=="fixture-receipt":fixture_receipt(m,a.variant)
    elif a.stage=="aggregate":aggregate(m)
    else:
        v=selected(m,a.variant)
        if a.stage=="assemble":assemble(m,v,a.compiler)
        elif a.stage=="verify":verify_inputs(m,v)
        elif a.stage=="warp-finish":warp_finish(m,v,a.profile)
        else:finish(m,v)
