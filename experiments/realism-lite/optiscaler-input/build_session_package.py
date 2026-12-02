"""Overlay only the passive diagnostic components on exact tested 0.3.74.

Inputs are a previously qualified package and a separately verified successful
Windows review artifact. No game access or installation. Pin hashes supplied
by the operator from the GitHub run/artifact API, not the contents of the ZIP.
"""
import argparse,ast,copy,hashlib,json,re,stat,struct,zipfile
from pathlib import Path,PurePosixPath
BASE_SHA="929521a25d000d518dfcd683b66e820f26ab1800af69d9b211f28ce6fb8aa254"
OLD_DLL="77414193de2312223d62f003782cd338b85669fadf650182eaddfe67bd1c48b7"
OLD_HOST="78f6e2aa6cbcafa3eb6068f12ce20a832c81af16"
UPSTREAM="90d9568d576d93ebb2d6c1c207596d21e9900651"
OLD_ORIGIN="https://github.com/linuskemmann-bot/DeckBild/actions/runs/46920950725"
VERSION="0.3.75"
ROOT="DeckBild/"
HERE=Path(__file__).resolve().parent

def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,why):
    if not ok:raise ValueError(why)
def once(b,a,v):
    require(b.count(a)==1,"unexpected pinned overlay anchor")
    return b.replace(a,v)
def entries(z,prefix=None):
    seen={};total=0
    for i in z.infolist():
        p=PurePosixPath(i.filename)
        require(not p.is_absolute() and ".." not in p.parts and "\\" not in i.filename
                and p.parts and (not prefix or p.parts[0]==prefix) and not stat.S_ISLNK(i.external_attr>>16)
                and i.filename not in seen,"unsafe zip entry")
        total+=i.file_size
        require(total<=1024**3 and len(seen)<20000,"zip limit")
        seen[i.filename]=i
    require(z.testzip() is None,"zip CRC")
    return seen

def build(base,review,out,run,host,review_sha):
    require(re.fullmatch(r"[0-9]{5,20}",run) and re.fullmatch(r"[0-9a-f]{40}",host)
            and re.fullmatch(r"[0-9a-f]{64}",review_sha),"invalid review pin")
    require(sha(base.read_bytes())==BASE_SHA,"base hash")
    require(sha(review.read_bytes())==review_sha,"review hash")
    origin="https://github.com/linuskemmann-bot/DeckBild/actions/runs/"+run
    with zipfile.ZipFile(review) as z:
        entries(z)
        e=json.loads(z.read("evidence.json").decode("utf-8-sig"))
        require(e.get("purpose")=="passive_review_only" and e.get("upstream")==UPSTREAM
                and e.get("host_commit")==host and e.get("actual_game_route") is False
                and e.get("runtime_approved") is False,"review provenance")
        require(b"stage=fsr_context_details" in z.read("RealismSessionDetails.h")
                and b"RealismSessionDetails::Inspect(params" in z.read("upstream.patch"),"missing extended observer")
        dll=z.read("OptiScaler.dll")
        digest=sha(dll)
        require(digest==z.read("OptiScaler.sha256").decode("ascii").strip() and digest!=OLD_DLL
                and len(dll)<=128*1024**2 and dll[:2]==b"MZ","DLL digest")
        off=struct.unpack_from("<I",dll,60)[0]
        require(64<=off<=1024**2 and dll[off:off+4]==b"PE\0\0"
                and struct.unpack_from("<H",dll,off+4)[0]==0x8664
                and struct.unpack_from("<H",dll,off+22)[0]&0x2000
                and struct.unpack_from("<H",dll,off+24)[0]==0x20b,"not x64 DLL")
        require(b"stage=fsr_context_details" in dll,"compiled new observer marker absent")
    old_id="realism-0.9.5-"+OLD_DLL[:12];new_id="realism-0.9.5-"+digest[:12]
    changes={}
    with zipfile.ZipFile(base) as old:
        original=entries(old,"DeckBild")
        require(sha(old.read(ROOT+"realism/OptiScaler.dll"))==OLD_DLL,"old DLL")
        for path in ("py_modules/realism_pin.py","py_modules/deckyscaler/domain/library.py","py_modules/deckyscaler/application/patcher.py"):
            key=ROOT+path;b=old.read(key)
            b=once(b,old_id.encode(),new_id.encode())
            b=once(b,OLD_DLL.encode(),digest.encode())
            if not path.endswith("patcher.py"):b=once(b,OLD_ORIGIN.encode(),origin.encode())
            changes[key]=b
        candidate=json.loads(old.read(ROOT+"realism/candidate.json"))
        require(candidate["component_id"]==old_id and candidate["experiment_commit"]==OLD_HOST and
                all(candidate[k] is False for k in ("default_enabled","actual_game_route","runtime_approved","model_execution","installation_approved")),
                "old candidate flags")
        candidate.update(component_id=new_id,dll_sha256=digest,experiment_commit=host,report_schema="deckbild-game-observation-v2")
        changes[ROOT+"realism/candidate.json"]=json.dumps(candidate,indent=2).encode()
        changes[ROOT+"realism/OptiScaler.dll"]=dll
        changes[ROOT+"realism/README.txt"]=(
            "Passive FSR session observation only; no neural rendering or new visual effect. "
            "Witcher 3 DX12, FSR 3.1/4, internal/external FG off, explicit opt-in. "
            "One session, collect backend descriptors, context/texture shape, host bindings, "
            "submission and lifecycle observations. Bounded allowlisted local report; no image capture "
            "or network upload. Export after full game exit, before disabling profile. "
            "Original profile transaction and normal Apply/reset remain available. "
            "Not a game-qualified or updater release.\n").encode()
        for name in ("package.json","plugin.json"):
            key=ROOT+name;meta=json.loads(old.read(key))
            if "version" not in meta and name=="plugin.json":continue
            require(meta["version"]=="0.3.74","base version")
            meta["version"]=VERSION
            changes[key]=(json.dumps(meta,indent=2)+"\n").encode()
        for module in ("observation","observation_export"):
            changes[ROOT+"py_modules/game_"+module+".py"]=(HERE/("session_"+module+".py")).read_bytes()
        ui=old.read(ROOT+"dist/index.js").decode()
        ui=once(ui,'button("FSR-Spielbericht kopieren"','button("FSR-Komplettbericht kopieren"')
        ui=once(ui,'setMessage("Strukturierter FSR-Spielbericht kopiert · keine Rohlogs oder Pfade.");',
            'setMessage(result.full_sample_coverage ? "FSR-Komplettbericht kopiert · fünf Messbereiche." : "FSR-Bericht kopiert · fehlende oder gekürzte Messbereiche sind gekennzeichnet.");')
        changes[ROOT+"dist/index.js"]=ui.encode()
        require(set(changes)<=set(original),"unexpected paths")
        out.mkdir(parents=True,exist_ok=False)
        target=out/("DeckBild-"+VERSION+"-FSR-Komplettdiagnose.zip")
        with zipfile.ZipFile(target,"w",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            for name,info in original.items():
                z.writestr(copy.copy(info),changes[name] if name in changes else old.read(info))
        with zipfile.ZipFile(target) as z:
            require(set(entries(z,"DeckBild"))==set(original),"archive paths")
            require({n for n in original if z.read(n)!=old.read(n)}==set(changes),"unexpected modifications")
            for n in z.namelist():
                if n.endswith(".py"):ast.parse(z.read(n).decode("utf-8-sig"))
            require(z.read(ROOT+"main.py")==old.read(ROOT+"main.py"),"profile transaction modified")
            require(sha(z.read(ROOT+"realism/OptiScaler.dll"))==digest,"packaged observer hash")
            z.extractall(out/"fixture")
        (out/"candidate.json").write_text(json.dumps(candidate,indent=2))
        (out/"SHA256SUMS").write_text(sha(target.read_bytes())+"  "+target.name+"\n")
    print("PASS passive extended package",target,"DLL",digest)
    return target

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for arg in ("base","review","out"):p.add_argument(arg,type=Path)
    p.add_argument("--run",required=True);p.add_argument("--host",required=True);p.add_argument("--review-sha",required=True)
    a=p.parse_args()
    build(a.base,a.review,a.out,a.run,a.host,a.review_sha)
