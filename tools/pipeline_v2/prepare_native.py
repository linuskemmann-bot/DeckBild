"""Shared source assembly for V11 FP32 native reviews.

The same recipe produces the reference and independently qualified candidates.
Transforms run in isolated copies, never mutate the original source checkout.
Historical replay compares the actual archived generated sources, NOT a new
native binary, physical measurement or runtime permission.
"""
import argparse,difflib,hashlib,json,re,shutil,subprocess,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
SRC=ROOT/"experiments/realism-lite/d3d12"
EXTRA={"reference":None,"pack-stem":"pack-stem","tile":"residual-tile"}
FILES=("runway-cnn.hlsl","runway-scene-pool.hlsl","runway-fused-compose-review.hlsl","runway-host-recorder.h","runway-fused-block-body.hlsli","runway-fused-block-globals.hlsli","deckbild-qualified-weights.h")
def require(ok,why):
    if not ok:raise ValueError(why)
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def load(p):
    m=json.loads(p.read_bytes())
    require(set(m)=={"schema","contract","model","compiler_revision","common","variants","runtime_approved"} and m["schema"]=="deckbild-native-source-plan-v2" and m["contract"]=="v11-fp32-11x16-dilation-1-4" and m["runtime_approved"] is False,"plan")
    require(m["common"]==["fused-block","parallel-pack","fixed-cnn"],"base recipe")
    require([v["id"] for v in m["variants"]]==list(EXTRA),"variant IDs")
    for v in m["variants"]:
        require(set(v)=={"id","extra","artifact","run","revision","sha256"} and v["extra"]==EXTRA[v["id"]] and re.fullmatch("[a-f0-9]{64}",v["sha256"]) and re.fullmatch("[a-f0-9]{40}",v["revision"]),"variant plan")
    return m
def apply(model,compiler,work,variant):
    require(not work.exists(),"isolated source destination")
    work.mkdir(parents=True);root=work/"d3d12";shutil.copytree(SRC,root)
    cc=work/"fused-compile.cpp";shutil.copyfile(compiler,cc)
    def run(name,*args):
        subprocess.run([sys.executable,str(root/name),*(str(x) for x in args)],check=True)
    run("prepare-alpha-v11.py",model,root/"deckbild-qualified-weights.h",work/"model.json")
    run("prepare-fused-block-review.py",root,cc)
    for transform in ("parallel-pack","fixed-cnn"):run("prepare-v11-specialization-review.py",root,transform)
    extra=variant["extra"]
    if isinstance(extra,str):extra=[extra]
    if extra is None:extra=[]
    require(extra in ([],["pack-stem"],["residual-tile"],["pack-stem","residual-tile"]),"ordered recipe")
    for step in extra:
        run({"pack-stem":"prepare-v11-pack-stem-review.py","residual-tile":"prepare-v11-residual-tile-review.py"}[step],root)
    return root,cc
def replay(model,compiler,archive_dir,work,plan):
    require(sha(model)==plan["model"]["sha256"],"model archive")
    rows=[]
    for v in plan["variants"]:
        archive=archive_dir/(v["id"]+".zip")
        require(sha(archive)==v["sha256"],"historical native artifact")
        w=work/v["id"];root,cc=apply(model,compiler,w,v)
        with zipfile.ZipFile(archive) as z:
            ev=json.loads(z.read("evidence.json").decode("utf-8-sig"))
            require(ev["host_commit"]==v["revision"] and ev["runtime_approved"] is False and ev["actual_game_route"] is False,"native artifact identity")
            # Text-only comparison across Linux and the original Windows build.
            def normalized(b):
                # Old Windows Python used its system code page for write_text.
                # Decode each line strictly, permitting CP1252 only if UTF-8
                # is invalid. No token, whitespace or comment content is ignored.
                lines=[]
                for line in b.replace(b"\r\n",b"\n").split(b"\n"):
                    try:lines.append(line.decode("utf-8"))
                    except UnicodeDecodeError:lines.append(line.decode("cp1252"))
                return "\n".join(lines)
            for n in FILES:
                actual,expected=normalized((root/n).read_bytes()),normalized(z.read(n))
                if actual!=expected:
                    print("V2_SOURCE_DIFF",v["id"],n,flush=True)
                    print("\n".join(list(difflib.unified_diff(expected.splitlines(),actual.splitlines(),fromfile="archived",tofile="generated",n=2))[:50]),flush=True)
                    raise ValueError("source mismatch: "+v["id"]+"/"+n)
            require(normalized(cc.read_bytes())==normalized(z.read("fused-compile.cpp")),"compiler source mismatch")
            require(json.loads((w/"model.json").read_bytes())==json.loads(z.read("model.json").decode("utf-8-sig")),"model receipt mismatch")
        rows.append(dict(variant=v["id"],normalized_text_files_equal=len(FILES)+1,model_receipt_equal=True,artifact=v["artifact"]))
        print("V2_NATIVE_SOURCE_REPLAY_PASS",v["id"],flush=True)
    return dict(schema="deckbild-native-source-replay-v2",variants=rows,compiled=False,physical_hardware_attested=False,runtime_approved=False,physical_game_approved=False)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("plan","model","compiler","archives","work","receipt"):p.add_argument(n,type=Path)
    a=p.parse_args();r=replay(a.model,a.compiler,a.archives,a.work,load(a.plan))
    a.receipt.write_text(json.dumps(r,sort_keys=True,indent=2,allow_nan=False)+"\n")
    print("V2_NATIVE_SHARED_RECIPE_PASS",len(r["variants"]),flush=True)
