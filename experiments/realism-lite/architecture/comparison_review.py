"""Local review of hash-pinned capture sequences. No external executables.
Uses existing raw replay arrays (T,H,W,3 FP32), preserves frame identity.
Display-proxy and scene-linear comparisons are never merged. PNG previews
are explicitly review images, not metrics inputs. No automatic upload.
"""
import argparse,json,html
from pathlib import Path
import numpy as np
from PIL import Image
from comparison_campaign import plan,receipt,pair,sha,require,canonical_hash

def read_frames(root,case,row,lane):
    p=root/(case["id"]+".npy")
    w,h=case["output_extent"];count=case["frames"]
    dtype=np.uint8 if lane=="static_srgb8" else np.float32
    # Bound before loading; no compressed archives or pickle.
    size=count*w*h*3*np.dtype(dtype).itemsize
    require(size<=512*1024*1024 and p.is_file() and not p.is_symlink() and size<=p.stat().st_size<=size+65536,"frame file size")
    require(sha(p)==row["output_sha256"],"frame digest")
    x=np.load(p,mmap_mode="r",allow_pickle=False)
    require(x.shape==(count,h,w,3) and x.dtype==dtype,"frame extent/type")
    return x
def frame(x,lane):
    y=np.asarray(x,dtype=np.float32)
    if lane=="static_srgb8":y=y/255
    require(np.isfinite(y).all() and (y>=0).all(),"invalid pixels")
    if lane!="temporal_scene_linear_fp32":require((y<=1).all(),"range")
    return y
def preview(x,lane):
    if lane=="temporal_scene_linear_fp32":
        # Fixed display-only tone mapping for review; no per-image exposure.
        x=x/(1+x);x=np.where(x<=.0031308,12.92*x,1.055*x**(1/2.4)-.055)
    return Image.fromarray(np.rint(np.clip(x,0,1)*255).astype("u1"),"RGB")
def metrics(a,b):
    d=np.abs(a.astype(np.float64)-b)
    l=np.array([.2126,.7152,.0722])
    return {"rgb_mae":float(d.mean()),"rgb_p95":float(np.quantile(d,.95)),
            "luma_mae":float(np.abs((a-b)@l).mean()),
            "gradient_mae":float((np.abs(np.diff(a@l,axis=0)-np.diff(b@l,axis=0)).mean()+np.abs(np.diff(a@l,axis=1)-np.diff(b@l,axis=1)).mean())/2)}
def evaluate(p,roots,receipts,out):
    plan(p);require(p["lane"]!="game_capture","game capture must first establish aligned frame provenance")
    require(2<=len(roots)==len(receipts)<=8,"provider count")
    for r in receipts:receipt(p,r)
    require(receipts[0]["provider"]["kind"]=="identity","first provider must be identity")
    comparisons=[pair(p,receipts[0],r) for r in receipts[1:]]
    require(len({canonical_hash(r["provider"]) for r in receipts})==len(receipts),"duplicate provider")
    out.mkdir(parents=True,exist_ok=False)
    rows=[];cards=[]
    for i,c in enumerate(p["cases"]):
        arrays=[read_frames(root,c,r["runs"][i],p["lane"]) if r["runs"][i]["status"]=="complete" else None for root,r in zip(roots,receipts)]
        available=[j for j,a in enumerate(arrays) if a is not None]
        if 0 not in available:continue
        # Compare every post-warmup frame; do not call change in consecutive
        # unwarped images flicker. Verified motion/visibility required separately.
        records=[]
        for t in range(c["warmup_frames"],c["frames"]):
            frames={j:frame(arrays[j][t],p["lane"]) for j in available}
            # All provider files have already passed independent digest/shape
            # checks, and this frame has passed pixel validation. Reuse only
            # an identical ordered pair of content digests within this frame.
            memo={}
            def compare(j,k):
                key=(receipts[j]["runs"][i]["output_sha256"],receipts[k]["runs"][i]["output_sha256"])
                if key not in memo:memo[key]=metrics(frames[j],frames[k])
                return memo[key]
            pairs=[]
            for j in available:
                if j==0:continue
                pairs.append({"provider_index":j,"vs_identity":compare(j,0)})
            # Reference similarity and conventional target error are separate.
            for j in available:
                if receipts[j]["provider"]["kind"]!="deckbild":continue
                pairs.append({"provider_index":j,"vs_references":[{"index":k,"kind":receipts[k]["provider"]["kind"],"metrics":compare(j,k)} for k in available if receipts[k]["provider"]["kind"] in ("official_nvidia","community_port","unofficial_nvidia_client","conventional","synthetic_control")]})
            records.append({"frame":t,"metrics":pairs})
            if t==c["warmup_frames"] or t==c["frames"]-1:
                images=[]
                for j,img in frames.items():
                    name=f"{c['id']}-{t:03d}-{j}.png";preview(img,p["lane"]).save(out/name)
                    images.append((j,name))
                cards.append((c["id"],t,images))
        rows.append({"case":c["id"],"split":c["split"],"frames":records,"missing_provider_indices":[j for j in range(len(receipts)) if j not in available]})
    data={"schema":"deckbild-review-v1","plan_sha256":canonical_hash(p),"lane":p["lane"],"stage":p["stage"],"providers":[r["provider"] for r in receipts],"comparisons":comparisons,"rows":rows,"temporal_reprojection_measured":False,"performance_measured":False,"runtime_approved":False}
    (out/"report.json").write_text(json.dumps(data,indent=2,allow_nan=False)+"\n")
    h=["<!doctype html><meta charset=utf-8><title>DeckBild review</title><style>body{font:16px system-ui;margin:24px;background:#15191e;color:#eef} section{margin:24px 0} .images{display:flex;flex-wrap:wrap;gap:12px}figure{margin:0;max-width:480px}img{width:100%;image-rendering:auto}figcaption{padding:8px}small{color:#bbb}</style><h1>DeckBild – matched capture review</h1>",
       "<p>Lane: "+html.escape(p["lane"])+" · stage: "+html.escape(p["stage"])+"</p><p>Operator-declared alignment. Display previews only. No temporal or performance claim.</p>"]
    for case,t,images in cards:
        h.append(f"<section><h2>{case} / frame {t}</h2><div class=images>")
        for j,name in images:
            v=receipts[j]["provider"];h.append(f'<figure><img src="{name}" alt="Frame {t}"><figcaption>{html.escape(v["name"])} <small>({html.escape(v["kind"])})</small></figcaption></figure>')
        h.append("</div></section>")
    (out/"review.html").write_text("\n".join(h),encoding="utf-8")
    return data
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("plan",type=Path);a.add_argument("out",type=Path);a.add_argument("captures",nargs="+",type=Path)
    x=a.parse_args();evaluate(json.loads(x.plan.read_text()),x.captures,[json.loads((d/"receipt.json").read_text()) for d in x.captures],x.out)
