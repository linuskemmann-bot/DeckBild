"""Phase 11: frozen qualified model, baseline vs compact vs pixel composition vs fused residual.
Actual Vulkan readbacks against independent PyTorch; optional serialized timestamps.
No runtime approval or physical performance inferred from software execution.
"""
import argparse,json,os,re,subprocess
from pathlib import Path
import numpy as np
import torch
from residual_context_train import restore
from robust_temporal import Guard
from sequence_dataset import sha

HASH="02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e"
def main():
    a=argparse.ArgumentParser()
    for n in ("factory","shader","exe","out"):a.add_argument(n,type=Path)
    p=a.parse_args();p.out.mkdir(parents=True,exist_ok=False)
    torch.set_num_threads(2)
    models=[f for f in p.factory.rglob("*.npz") if sha(f)==HASH]
    assert len(models)==1,models
    path=models[0];names=["stem.weight","stem.bias"]
    for i in range(2):names += [f"body.{i}.depth.weight",f"body.{i}.depth.bias",f"body.{i}.mix.weight",f"body.{i}.mix.bias"]
    names+=["out.weight","out.bias"]
    with np.load(path,allow_pickle=False) as z:k=np.concatenate([z[n].ravel() for n in names]).astype("<f4")
    assert k.size==1107
    wf=p.out/"weights.f32";k.tofile(wf);model=Guard(restore(path,(1,4)),.1,False);results=[]
    for h,w in ((7,9),(22,30),(24,32),(65,101),(160,256),(800,1280)):
        rng=np.random.default_rng(42);x=rng.uniform(.03,.85,(h,w,3)).astype("f4")
        f=rng.random((h,w,11),dtype=np.float32);x[0]=1;x[1]=0
        f[...,10]=1;f[:,0,10]=0;f[...,:3]=x
        tag=f"{h}x{w}";inp=p.out/(tag+"-input.f32")
        np.concatenate([f.ravel(),x.ravel()]).astype("<f4").tofile(inp)
        with torch.no_grad():ref=model(torch.from_numpy(f.transpose(2,0,1)[None].copy()),torch.from_numpy(x.transpose(2,0,1)[None].copy())).numpy()[0].transpose(1,2,0)
        protected=(f[...,10]==0)|(x.max(-1)>=.98)|(x.max(-1)<=.005)
        base=None;pixel_base=None;measurements={}
        for mode in (1,2,3,4):
            prefix=p.out/f"{tag}-mode{mode}"
            env=os.environ.copy();env.pop("DECKBILD_CNN_TIMING",None)
            if (h,w)==(800,1280):env["DECKBILD_CNN_TIMING"]="1"
            r=subprocess.run([str(p.exe.resolve()),str(p.shader.resolve()),str(inp),str(wf),str(prefix),str(w),str(h),"11","16","2","2","1","4",str(mode)],env=env,check=True,timeout=240,capture_output=True,text=True)
            print(r.stdout);print(r.stderr)
            assert not re.search(r"validation error|VUID-|UNASSIGNED-",r.stdout+r.stderr,re.I)
            on=np.fromfile(str(prefix)+"-on.f32","<f4").reshape(h,w,3);off=np.fromfile(str(prefix)+"-off.f32","<f4").reshape(h,w,3)
            error=float(np.max(np.abs(on-ref)))
            assert error<=2e-5 and np.array_equal(off,x) and np.array_equal(on[protected],x[protected])
            assert np.any(on[~protected]!=x[~protected])
            if mode==1:base=on.copy()
            diff=float(np.max(np.abs(on-base)))
            if mode==2:assert np.array_equal(on,base)
            if mode in (3,4):assert diff<=2e-6
            if mode==3:pixel_base=on.copy()
            if mode==4:assert float(np.max(np.abs(on-pixel_base)))<=2e-6
            logical=int(re.search(r"logical_buffer_bytes=(\d+)",r.stdout).group(1))
            lp=(w//2)*(h//2);expected=4*(w*h*17+1107+lp*16*(3 if mode==1 else 2))
            assert logical==expected
            invocation=int(re.search(r"compose_invocations=(\d+)",r.stdout).group(1))
            assert invocation==w*h*(1 if mode>=3 else 3)
            dispatches=int(re.search(r"active_dispatches=(\d+)",r.stdout).group(1))
            assert dispatches==(5 if mode==4 else 7)
            times=[float(v) for v in re.findall(r"cnn_timing_ms=([0-9.eE+-]+)",r.stdout)]
            if (h,w)==(800,1280):assert len(times)==20 and all(t>0 and np.isfinite(t) for t in times)
            measurements[str(mode)]={"cpu_max_error":error,"baseline_max_error":diff,"protected_exact":True,"off_exact":True,"logical_bytes":logical,"compose_invocations":invocation,"active_dispatches":dispatches,"timestamp_samples_ms":times,"median_ms":float(np.median(times)) if times else None,"p95_ms":float(np.percentile(times,95,method="higher")) if times else None}
        results.append({"shape":[h,w],"tail_lanes":((w//2)*(h//2)+7)//8*128-(w//2)*(h//2)*16,"protected_pixels":int(protected.sum()),"modes":measurements})
    report={"runtime_approved":False,"physical_gpu_measurement":False,"model_sha256":HASH,"full_feature_buffer_only":True,"cases":results}
    (p.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print("compact_vulkan_json="+json.dumps(report))
if __name__=="__main__":main()
