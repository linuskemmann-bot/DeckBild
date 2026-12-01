"""Independent INT8 study of DeckBild's ORIGINAL v054 weights, not NVIDIA.
Separate deterministic synthetic calibration/evaluation images. No perceptual
or hardware claim. Compare per-output-row W8A8 first layer with FP32 head,
and fully integer second-layer dot with dynamic per-patch activation scale.
"""
import argparse, hashlib, json
from pathlib import Path
import numpy as np

def patches(rgb):
    f=np.lib.stride_tricks.sliding_window_view(np.pad(rgb,((1,1),(1,1),(0,0)),mode="edge"),(3,3),axis=(0,1))
    return f.transpose(0,1,3,4,2).reshape(-1,27).astype(np.float32)-.5

def scene(kind,seed,h=96,w=128):
    rng=np.random.default_rng(seed)
    y,x=np.mgrid[:h,:w].astype(np.float32);x/=w-1;y/=h-1
    if kind=="smooth":
        rgb=np.stack([.15+.7*x,.25+.6*y,.5+.18*np.sin(x*11+y*3)],-1)
    elif kind=="edges":
        rgb=np.stack([np.where(x>.47,.85,.05),np.where(y>.5,.75,.2),np.where((x+y)>.9,.95,.1)],-1)
    elif kind=="texture":
        rgb=np.stack([.5+.32*np.sin(91*x)*np.sin(53*y),.5+.27*np.cos(71*x+19*y),.5+.3*np.sin(21*x-57*y)],-1)
    elif kind=="dark":
        rgb=np.stack([.012+.085*x,.015+.07*y,.02+.11*x*y],-1)
    elif kind=="highlight":
        rgb=np.stack([.89+.11*x,.92+.08*y,.88+.12*x*y],-1)
    else:
        rgb=rng.random((h,w,3),dtype=np.float32)
    rgb=rgb+rng.normal(0,.003,rgb.shape)
    return np.clip(rgb,0,1).astype(np.float32)

def quantize_rows(w):
    scale=np.maximum(np.max(np.abs(w),axis=1),1e-12)/127
    return np.clip(np.rint(w/scale[:,None]),-127,127).astype(np.int32),scale.astype(np.float32)

def eval_model(w):
    W=w[:324].reshape(12,27);b=w[324:336]
    V=w[336:372].reshape(3,12);c=w[372:]
    qw,sw=quantize_rows(W);qv,sv=quantize_rows(V)
    # Full SDR input bound [-.5,.5], no fit to held-out inputs.
    sx=np.float32(.5/127)
    # Calibration is disjoint from test seeds. Hidden activation range is
    # calibrated with a margin; evaluate saturation on separate images.
    calib=np.concatenate([patches(scene(k,110+i)) for i,k in enumerate(["smooth","edges","texture","dark","highlight","noise"])])
    hc=np.maximum(calib@W.T+b,0)
    sh=np.maximum(np.quantile(hc,.9999,axis=0)*1.15,1e-8).astype(np.float32)/127
    # Per-channel calibrated activation scale can be folded into head weights.
    qv_cal,sv_cal=quantize_rows(V*sh[None,:])
    assert 27*127*127<2**31 and 12*127*127<2**31
    results={}
    for i,k in enumerate(["smooth","edges","texture","dark","highlight","noise"]):
        rgb=scene(k,900+i);f=patches(rgb);src=rgb.reshape(-1,3)
        h=np.maximum(f@W.T+b,0);base=np.clip(h@V.T+c,-.15,.15)
        qx=np.clip(np.rint(f/sx),-127,127).astype(np.int32)
        hq=np.maximum((qx@qw.T).astype(np.float32)*(sx*sw)+b,0)
        mixed=np.clip(hq@V.T+c,-.15,.15)
        # Dynamic W8A8 head: one scale per patch, avoids calibration clipping.
        sd=np.maximum(np.max(hq,axis=1,keepdims=True),1e-12)/127
        qh=np.clip(np.rint(hq/sd),0,127).astype(np.int32)
        dynamic=np.clip((qh@qv.T).astype(np.float32)*sd*sv+c,-.15,.15)
        # Static channel-scaled head, independent calibration set.
        qs=np.clip(np.rint(hq/sh),0,127).astype(np.int32)
        static=np.clip((qs@qv_cal.T).astype(np.float32)*sv_cal+c,-.15,.15)
        target=np.clip(src+base,0,1)
        out={}
        for name,delta in [("mixed",mixed),("dynamic",dynamic),("static",static)]:
            pred=np.clip(src+delta,0,1);diff=np.abs(pred-target)
            edit=target-src;actual=pred-src;den=float(np.sum(edit*edit))
            out[name]=dict(mae=float(diff.mean()),p99=float(np.quantile(diff,.99)),max=float(diff.max()),
                edit_projection=float(np.sum(actual*edit)/max(den,1e-12)),finite=bool(np.isfinite(pred).all()))
        out["static_saturation_fraction"]=float(np.mean(hq/sh>127))
        results[k]=out
    # Quality bound relative only to own frozen reference; no runtime promotion.
    gates={name:all(v[name]["finite"] and v[name]["mae"]<=.003 and v[name]["p99"]<=.015 and
                    .9<=v[name]["edit_projection"]<=1.1 for v in results.values())
           for name in ["mixed","dynamic","static"]}
    return dict(model="DeckBild v054",parameters=375,weight_sha256=hashlib.sha256(w.astype("<f4").tobytes()).hexdigest(),
        calibration_seeds=list(range(110,116)),evaluation_seeds=list(range(900,906)),
        synthetic_pixels=6*96*128,results=results,quality_gates=gates,
        storage_bytes=dict(fp32=375*4,mixed=324+12*4+(12+36+3)*4,
            dynamic=324+36+(12+3+12+3)*4,static=324+36+(12+3+12+3+12)*4),
        actual_gpu_timing=False,nvidia_weights_used=False,runtime_approved=False)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("model",type=Path);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    w=np.asarray(json.loads(a.model.read_text())["weights"],dtype=np.float32)
    if w.shape!=(375,) or not np.isfinite(w).all():raise ValueError("invalid original model")
    result=eval_model(w)
    with a.output.open("x") as f:json.dump(result,f,indent=2,allow_nan=False)
    print("original_quantization_json="+json.dumps(result,allow_nan=False))
    if not result["quality_gates"]["mixed"]:raise RuntimeError("mixed candidate exceeds synthetic quality gate")
