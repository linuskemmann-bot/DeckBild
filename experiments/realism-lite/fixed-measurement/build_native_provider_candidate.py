"""Lease-bound GPU readback review binary -> package, CI only.
Exact old package and actual upstream review artifact independently SHA-pinned.
No game access or auto-publication; candidate supports gated GPU sampling, not model execution.
"""
import json,re,struct,sys,zipfile,copy
from pathlib import Path
from build_fixed_pair import pack,check,sha,manifest,entries
base,review,out=map(Path,sys.argv[1:])
check(sha(base.read_bytes())=="5e7a2a23c507dd96c618b625602d2c94869d8ac6c1dfb0e4929adec72a59e09a","base")
check(sha(review.read_bytes())=="03084913c6090364fb3e0ed755066207e258278559a2e6e84bf051d3da232f1a","review")
OLD_DLL="c6624bf815fc52a424c425ddcbdaf4d988b27c82e2f1a61b718bacb7a7c27cf2"
OLD_HOST="47af9992f5f90d3f0adafca611c05ccbd6a24ce7"
OLD_ORIGIN="https://github.com/linuskemmann-bot/DeckBild/actions/runs/47502736591"
HOST="163d06ecba04ce2ab8a5d5bd757f08815f4aa35f"
ORIGIN="https://github.com/linuskemmann-bot/DeckBild/actions/runs/47515484644"
root="DeckBild/"
here=Path(__file__).resolve().parent
def once(s,a,b):
    check(s.count(a)==1,"pin anchor "+str(a)[:80]);return s.replace(a,b)
with zipfile.ZipFile(review) as z:
    names=z.namelist()
    check(len(names)==len(set(names)) and all("/" not in n and "\\" not in n and n not in (".","..") for n in names),"review files")
    e=json.loads(z.read("evidence.json").decode("utf-8-sig"))
    check(e["purpose"]=="experimental_live_readback_lease_review_only" and e["host_commit"]==HOST and e["upstream"]=="90d9568d576d93ebb2d6c1c207596d21e9900651" and e["actual_game_route"] is False and e["runtime_approved"] is False,"review provenance")
    dll=z.read("OptiScaler.dll");digest=sha(dll)
    check(digest==z.read("OptiScaler.sha256").decode("ascii").strip() and digest!=OLD_DLL and dll[:2]==b"MZ","binary")
    check(b"stage=live_readback_identity run=%s build="+HOST.encode("ascii") in dll,"identity literal")
    check(b"DeckBild Realism native provider version:" in dll and b"AuditNativeUpscaleProvider" in z.read("upstream.patch"),"native provider identity audit")
    off=struct.unpack_from("<I",dll,60)[0]
    check(64<=off<=1024**2 and dll[off:off+4]==b"PE\0\0" and struct.unpack_from("<H",dll,off+4)[0]==0x8664,"PE x64")
    check(struct.unpack_from("<II",dll,off+24+32)==(4096,4096),"aligned PE")
    check(all(k in dll for k in (b"stage=game_ffx_input",b"actual_fsr_before_dispatch",b"DeckBild Realism game input",b"stage=live_depth_motion",b"DBLIVE1 ",b"native_depth_format=%u depth_row_pitch=%u",b"stage=live_readback_admission revision=2")),"new hooks")
    check(b"DeckBildLiveReadback::permit" in z.read("upstream.patch") and b"DeckBildLiveReadback::state().Record" in z.read("upstream.patch"),"source patch")
    old_id="realism-0.9.5-"+OLD_DLL[:12];new_id="realism-0.9.5-"+digest[:12]
    changes={}
    with zipfile.ZipFile(base) as old:
        check(sha(old.read(root+"realism/OptiScaler.dll"))==OLD_DLL,"old DLL")
        for path in ("py_modules/realism_pin.py","py_modules/deckyscaler/domain/library.py","py_modules/deckyscaler/application/patcher.py"):
            key=root+path;b=old.read(key)
            b=once(b,old_id.encode(),new_id.encode())
            b=once(b,OLD_DLL.encode(),digest.encode())
            if not path.endswith("patcher.py"):b=once(b,OLD_ORIGIN.encode(),ORIGIN.encode())
            changes[key]=b
        candidate=json.loads(old.read(root+"realism/candidate.json"))
        check(candidate["component_id"]==old_id and candidate["experiment_commit"]==OLD_HOST and all(candidate[k] is False for k in ("default_enabled","actual_game_route","runtime_approved","model_execution","installation_approved")),"candidate")
        candidate.update(component_id=new_id,dll_sha256=digest,experiment_commit=HOST)
        changes[root+"realism/candidate.json"]=json.dumps(candidate,indent=2).encode()
        changes[root+"realism/OptiScaler.dll"]=dll
        changes[root+"realism/README.txt"]=b"Experimental FFX GPU native depth-plane and sparse motion readback, only during a fresh Lab lease and verified resource/list state. No model execution. Not physically game-qualified.\n"
        changes[root+"py_modules/measurement_bridge.py"]=(here/"measurement_bridge_checkpoint.py").read_bytes()
        for name in ("package.json","plugin.json"):
            changes[root+name]=manifest(old.read(root+name),"0.3.88","0.3.93")
    out.mkdir(parents=True,exist_ok=False)
    dest=out/"DeckBild-0.3.93.zip"
    for n in ("live_readback_schema.py","live_readback_parser.py"):
        changes[root+"py_modules/"+n]=(here/n).read_bytes()
    additions={root+"py_modules/"+n:(here/n).read_bytes() for n in ("live_readback_identity.py","live_module_identity.py")}
    additions[root+"py_modules/live_identity_pin.py"]=(f"BUILD_REVISION={HOST!r}\nDLL_SHA256={digest!r}\n").encode("ascii")
    pack(base,dest,"DeckBild",changes,additions)
    with zipfile.ZipFile(out/"OptiScaler-corresponding-source-patch.zip","w",zipfile.ZIP_DEFLATED) as source:
        for name in names:
            if name!="OptiScaler.dll":source.writestr(name,z.read(name))
        inp=here.parent/"optiscaler-input"
        for name in ("instrument-submit-observe.py","instrument-list-lifecycle.py","instrument-binding-observe.py","instrument-session-details.py","instrument-direct-inputs.py","direct-input-test.cpp","instrument-live-readback.py","align-release-pe.py","instrument-provider-identity.py","live-readback-fixture.cpp"):
            if name not in names:source.writestr(name,(inp/name).read_bytes())
        source.writestr("native-provider-version-contract.yml",(here.parents[2]/".github/workflows/native-provider-version-contract.yml").read_bytes())
    (out/"SHA256SUMS").write_text("".join(sha((out/n).read_bytes())+"  "+n+"\n" for n in ("DeckBild-0.3.93.zip","OptiScaler-corresponding-source-patch.zip")))
    print("PASS exact live-readback candidate, lease-gated DLL",digest)
