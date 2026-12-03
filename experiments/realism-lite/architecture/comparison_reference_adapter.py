"""Bridge the existing target-free reference replay to the common campaign.
Local import only; no provider execution, training, downloads or upload.
The provider's declaration is not independent proof of authenticity.
"""
import json,sys,shutil
from pathlib import Path
import numpy as np
from comparison_campaign import SCHEMA,plan,receipt,canonical_hash,require,sha,digest
from comparison_review import read_frames
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"teacher"))
import reference_replay as legacy
from sequence_dataset import validate

def replay_cases(p,dataset,replay):
    plan(p)
    require(p["lane"]=="temporal_proxy_fp32" and p["stage"]=="pre_ui","wrong replay lane")
    d=validate(dataset);r=legacy.check_replay(dataset,replay)
    require(r["motion"]=="current-to-previous pixels, x right y down" and r["depth"]=="orthographic camera distance in synthetic meters" and r["stage"]=="synthetic pre-UI" and r["native_provider_input"] is False and r["raw_linear_color_available"] is False,"replay convention")
    clips={c["clip_id"]:c for c in d["clips"]}
    inputs={c["clip_id"]:c for c in r["clips"]}
    for c in p["cases"]:
        n=c["id"];require(n in clips and n in inputs,"unknown replay clip")
        q=clips[n];v=inputs[n];t,h,w=q["shape"]
        settings={"encoding":r["encoding"],"motion":r["motion"],"depth":r["depth"],"stage":r["stage"],"extent":[w,h],"reset":[0],"fg":"off"}
        require(q["split"]=="test" and c["split"]=="holdout" and c["family"]==q["family"],"holdout family mismatch")
        require(c["input_sha256"]==v["sha256"] and c["settings_sha256"]==canonical_hash(settings) and c["frames"]==t and c["reset_indices"]==[0] and c["warmup_frames"]==0 and c["output_extent"]==c["render_extent"]==[w,h],"replay mismatch")
    return clips,r

def import_legacy(p,dataset,replay,external,out,features,authorized=False,binary_sha256=None,model_sha256=None):
    require(authorized is True,"explicit local reference comparison permission required")
    _,r=replay_cases(p,dataset,replay)
    # Bound legacy files before the old reader loads them. Trusted local
    # corpus; external capture files can be untrusted and may not be symlinks.
    total=0
    for c in r["clips"]:
        f=external/(c["clip_id"]+".npy");t,h,w=c["shape"];size=t*h*w*12
        total+=size;require(total<=1024*1024*1024,"reference corpus memory limit")
        require(f.is_file() and not f.is_symlink() and size<=512*1024*1024 and size<=f.stat().st_size<=size+65536,"reference file size")
    m,images=legacy.import_output(dataset,replay,external)
    if m["kind"]=="synthetic_control":
        binary_sha256=m["binary_or_model_sha256"]
    require(digest(binary_sha256) and (model_sha256 is None or digest(model_sha256)) and m["binary_or_model_sha256"] in (binary_sha256,model_sha256),"explicit binary/model provenance required")
    v={"kind":m["kind"],"name":m["implementation"],"version":m["version"],
       "binary_sha256":binary_sha256,"model_sha256":model_sha256,
       "hardware":m["hardware"],"driver":m["driver"],"precision":m["precision"],
       "license_basis":m["license_basis"],"route":"legacy proxy replay; declared conversion: "+m["input_conversion"],
       "input_features":sorted(features)}
    # Legacy field may identify a binary OR model. Do not claim it identifies
    # both. Record the original declaration alongside the converted receipt.
    rows=[]
    original_hashes={c["clip_id"]:c["sha256"] for c in m["clips"]}
    for c in p["cases"]:
        rows.append({**{k:c[k] for k in ("id","input_sha256","settings_sha256","output_extent","frames","reset_indices")},
                     "output_sha256":original_hashes[c["id"]],"aligned":True,"status":"complete"})
    converted={"schema":SCHEMA,"plan_sha256":canonical_hash(p),"provider":v,"runs":rows}
    receipt(p,converted)
    out.mkdir(parents=True,exist_ok=False)
    for c,row in zip(p["cases"],rows):
        src=external/(c["id"]+".npy");dst=out/src.name
        shutil.copyfile(src,dst);require(sha(dst)==row["output_sha256"],"copy changed")
        read_frames(out,c,row,p["lane"])
    (out/"receipt.json").write_text(json.dumps(converted,indent=2,allow_nan=False)+"\n")
    (out/"import-provenance.json").write_text(json.dumps({"legacy_receipt_sha256":sha(external/"reference.json"),"legacy_identity_kind":"binary_or_model_unspecified","source_replay_sha256":sha(replay/"replay.json"),"provider_kind":m["kind"],"operator_authorized":True,"provider_executed_by_tool":False,"provenance_independently_verified":False},indent=2)+"\n")
    return converted

def temporal_review(p,dataset,replay,roots,receipts):
    clips,_=replay_cases(p,dataset,replay)
    for r in receipts:receipt(p,r)
    require(len(roots)==len(receipts) and receipts[0]["provider"]["kind"]=="identity","identity required")
    rows=[]
    for i,c in enumerate(p["cases"]):
        with np.load(dataset/clips[c["id"]]["file"],allow_pickle=False) as z:
            # NPZ indexing decompresses the member on every access. Decode
            # each needed array once per clip, not once per provider/frame.
            arrays={k:z[k] for k in ("input","target","history","motion","object_index")}
            x=arrays["input"];target=arrays["target"];history=arrays["history"]
            a=[]
            for j,(root,r) in enumerate(zip(roots,receipts)):
                if r["runs"][i]["status"]!="complete":continue
                v=read_frames(root,c,r["runs"][i],p["lane"])
                require(np.isfinite(v).all() and (v>=0).all() and (v<=1).all(),"invalid replay pixels")
                kind=r["provider"]["kind"]
                if kind=="identity":require(np.array_equal(v,x),"identity is not original source")
                if kind=="conventional":require(np.array_equal(v,target),"conventional target is not paired render")
                a.append({"provider_index":j,"kind":kind,"metrics":legacy.metrics(v,arrays)})
            rows.append({"id":c["id"],"frames":c["frames"],"verified_history_pixels":int(history.sum()),"providers":a})
    return {"schema":"deckbild-temporal-review-v1","plan_sha256":canonical_hash(p),"motion":"integer backward pixels, validated visibility from paired original corpus",
            "metric_scope":"synthetic holdout only; target-relative temporal residual, not generic flicker","rows":rows,"runtime_approved":False}

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ("plan","dataset","replay","external","out"):parser.add_argument(k,type=Path)
    parser.add_argument("--features",nargs="+",required=True)
    parser.add_argument("--authorized-reference",action="store_true")
    parser.add_argument("--binary-sha256");parser.add_argument("--model-sha256")
    x=parser.parse_args()
    import_legacy(json.loads(x.plan.read_text()),x.dataset,x.replay,x.external,x.out,x.features,x.authorized_reference,x.binary_sha256,x.model_sha256)
