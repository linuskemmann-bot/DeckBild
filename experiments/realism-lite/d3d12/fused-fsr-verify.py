"""Actual official SDK FSR persistent sequences: compare the two final
reconstruction paths using identical source frames and frozen weights.
WARP research fixture, no real game integration or performance claim.
"""
import argparse,hashlib,json,subprocess
from pathlib import Path
import numpy as np
EXPECTED="02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    a=argparse.ArgumentParser()
    for n in ("weights","baseline","fused","loader","out"):a.add_argument(n,type=Path)
    p=a.parse_args();out=p.out.resolve();out.mkdir(parents=True,exist_ok=False)
    assert sha(p.weights)==EXPECTED
    with np.load(p.weights,allow_pickle=False) as z:
        names=['stem.weight','stem.bias']
        for i in range(2):names += [f'body.{i}.depth.weight',f'body.{i}.depth.bias',f'body.{i}.mix.weight',f'body.{i}.mix.bias']
        names+=['out.weight','out.bias'];assert set(names)==set(z.files)
        weights=np.concatenate([z[n].ravel() for n in names]).astype('<f4')
    assert len(weights)==1107
    wf=out/'weights.f32';weights.tofile(wf)
    W,H=96,64;yy,xx=np.indices((H,W),dtype='f4')
    for i in range(6):
        reset=i in (0,3);step=i%3;scene=i//3
        qx=(xx-step)/W
        rgb=np.stack([.12+.40*(.5+.5*np.sin(qx*18+scene*2)),.15+.28*(.5+.5*np.cos(yy/H*15+scene)),.08+.22*(.5+.5*np.sin((qx+yy/H)*10))],-1).astype('f4')
        rgb[:2]=0.;rgb[2:4]=4.
        z=np.where((xx-step)>W//2,5.,3.).astype('f4')
        depth=(-.1/(100-.1)+(.1*100/(100-.1))/z).astype('f4')
        mv=np.zeros((H,W,2),'f4')
        if not reset:mv[...,0]=.5
        raw=np.concatenate([rgb*2,np.ones((H,W,1),'f4')],-1)
        prefix=out/f'frame-{i}'
        for n,v in [('color',raw),('depth',depth),('motion',mv)]:
            v.astype('<f4').tofile(str(prefix)+'-'+n+'.f32')
        if i==0:
            np.concatenate([rgb*.5,np.ones((H,W,1),'f4')],-1).astype('<f4').tofile(str(prefix)+'-old-color.f32')
            depth.tofile(str(prefix)+'-old-depth.f32')
    report={"schema":"fused-fsr-sequence-v1","model_sha256":EXPECTED,"software_warp_only":True,"runtime_approved":False,"physical_performance_measured":False,"modes":{}}
    def invoke(exe,mode,label):
        prefix=out/(label+"-"+mode)
        weight=out/"absent.f32" if mode=="bypass" else wf
        r=subprocess.run([str(exe.resolve()),str(out/"frame"),str(weight),str(prefix),str(W),str(H),"1","pooled","1","4","guard-compact-texture-queued",str(p.loader.resolve()),mode,"6"],capture_output=True,text=True,timeout=240)
        (out/(label+"-"+mode+".txt")).write_text(r.stdout+"\n"+r.stderr)
        print(r.stdout,flush=True);print(r.stderr,flush=True);assert r.returncode==0
        assert r.stdout.count("create_rc=0")==1 and "sequence_contexts=1 completed_frames=6" in r.stdout
        if mode!="bypass" and label=="fused":
            assert all(f"fused_linear_frame={i} intermediate_rgb_bytes=0 removed_bytes={W*H*12} removed_dispatches=1" in r.stdout for i in range(6))
        if mode=="bypass":assert r.stdout.count("model_dispatches=0 model_allocations=0")==6
        if mode.startswith("same-"):assert r.stdout.count("exact_owner_receipt=1 retired=1")==6
        return [Path(str(prefix)+f"-{i}-"+("bypass" if mode=="bypass" else "queued-upscale")+".f32") for i in range(6)]
    for mode in ("on","same-on","same-off","bypass"):
        a,b=invoke(p.baseline,mode,"baseline"),invoke(p.fused,mode,"fused")
        rows=[]
        for i,(x,y) in enumerate(zip(a,b)):
            xx=np.fromfile(x,"<f4");yy=np.fromfile(y,"<f4")
            assert xx.size==yy.size==W*2*H*2*4 and np.isfinite(yy).all()
            err=float(np.abs(xx-yy).max());assert err<=2e-5
            if mode in ("same-off","bypass"):assert x.read_bytes()==y.read_bytes()
            rows.append({"frame":i,"reset":i in (0,3),"max_error":err,"bit_exact":x.read_bytes()==y.read_bytes()})
        report["modes"][mode]=rows
    for i in range(6):
        x=np.fromfile(out/f"fused-same-on-{i}-queued-upscale.f32","<f4")
        y=np.fromfile(out/f"fused-bypass-{i}-bypass.f32","<f4")
        assert np.any(np.abs(x-y)>2e-5)
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False))
    print("PASS: 24 persistent FSR frame comparisons; fused RGB intermediate absent; on nonvacuous, off and bypass bit exact; software GPU only")
if __name__=="__main__":main()
