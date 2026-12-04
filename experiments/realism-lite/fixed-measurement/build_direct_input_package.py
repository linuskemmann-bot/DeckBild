"""Direct game-input capture review binary -> package, CI only.
Exact old package and actual upstream review artifact independently SHA-pinned.
No GPU sampling/model execution, no game access or auto-publication.
"""
import json,re,struct,sys,zipfile,copy
from pathlib import Path
from build_fixed_pair import pack,check,sha,manifest,entries
base,review,out=map(Path,sys.argv[1:])
check(sha(base.read_bytes())=="88ec5490cbfae178968bf6af480616ad671a4088b5655412c9907107541aecb2","base")
check(sha(review.read_bytes())=="beeab107d94eb84152d0b59cf4ac6c3452cabc43439efc7dbc2ce33b6efe039f","review")
OLD_DLL="cdc3b747c7e791dff7e7dbb484abde31b1a2ef2190c54393ac877af7d04a7294"
OLD_HOST="1e4999d6a5ec333016d09e1ccd58ff79a1862f29"
OLD_ORIGIN="https://github.com/linuskemmann-bot/DeckBild/actions/runs/46934557404"
HOST="a9c2abe1517959be200e45b038d718d112229cff"
ORIGIN="https://github.com/linuskemmann-bot/DeckBild/actions/runs/47429294638"
root="DeckBild/"
here=Path(__file__).resolve().parent
def once(s,a,b):
    check(s.count(a)==1,"pin anchor "+str(a)[:80]);return s.replace(a,b)
with zipfile.ZipFile(review) as z:
    names=z.namelist()
    check(len(names)==len(set(names)) and all("/" not in n and "\\" not in n and n not in (".","..") for n in names),"review files")
    e=json.loads(z.read("evidence.json").decode("utf-8-sig"))
    check(e["purpose"]=="passive_review_only" and e["host_commit"]==HOST and e["upstream"]=="90d9568d576d93ebb2d6c1c207596d21e9900651" and e["actual_game_route"] is False and e["runtime_approved"] is False,"review provenance")
    dll=z.read("OptiScaler.dll");digest=sha(dll)
    check(digest==z.read("OptiScaler.sha256").decode("ascii").strip() and digest!=OLD_DLL and dll[:2]==b"MZ","binary")
    off=struct.unpack_from("<I",dll,60)[0]
    check(64<=off<=1024**2 and dll[off:off+4]==b"PE\0\0" and struct.unpack_from("<H",dll,off+4)[0]==0x8664,"PE x64")
    check(all(k in dll for k in (b"stage=game_ffx_input",b"actual_fsr_before_dispatch",b"DeckBild Realism game input")),"new hooks")
    check(b"DeckBildGameInput::Observe" in z.read("upstream.patch"),"source patch")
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
        changes[root+"realism/README.txt"]=b"Passive FFX game-input and provider descriptor observation. No GPU content sampling, no neural execution. Not physically game-qualified.\n"
        changes[root+"py_modules/measurement_bridge.py"]=(here/"measurement_bridge_checkpoint.py").read_bytes()
        for name in ("package.json","plugin.json"):
            changes[root+name]=manifest(old.read(root+name),"0.3.83","0.3.84")
    out.mkdir(parents=True,exist_ok=False)
    dest=out/"DeckBild-0.3.84.zip"
    pack(base,dest,"DeckBild",changes,{root+"py_modules/"+n:(here/n).read_bytes() for n in ("direct_input_schema.py","direct_input_parser.py")})
    with zipfile.ZipFile(out/"OptiScaler-corresponding-source-patch.zip","w",zipfile.ZIP_DEFLATED) as source:
        for name in names:
            if name!="OptiScaler.dll":source.writestr(name,z.read(name))
        inp=here.parent/"optiscaler-input"
        for name in ("instrument-submit-observe.py","instrument-list-lifecycle.py","instrument-binding-observe.py","instrument-session-details.py","instrument-direct-inputs.py","direct-input-test.cpp"):
            if name not in names:source.writestr(name,(inp/name).read_bytes())
        source.writestr("direct-render-inputs.yml",(here.parents[2]/".github/workflows/direct-render-inputs.yml").read_bytes())
    (out/"SHA256SUMS").write_text("".join(sha((out/n).read_bytes())+"  "+n+"\n" for n in ("DeckBild-0.3.84.zip","OptiScaler-corresponding-source-patch.zip")))
    print("PASS exact direct-input package, passive DLL",digest)
