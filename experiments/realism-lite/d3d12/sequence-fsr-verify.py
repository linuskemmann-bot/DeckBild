"""Six synthetic frames through persistent official FSR: direct vs upload reference.
CPU waits between frames deliberately serialize the fixture, not within the handoff.
"""
import argparse,importlib.util,json,subprocess
from pathlib import Path
import numpy as np
spec=importlib.util.spec_from_file_location("risk_guard_d3d12",Path(__file__).with_name("risk-guard-d3d12.py"))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
EXPECTED="02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e"
W,H=96,64
def invoke(cmd):
    r=subprocess.run([str(x) for x in cmd],capture_output=True,text=True,timeout=240)
    print(r.stdout,flush=True);print(r.stderr,flush=True);assert r.returncode==0
    return r.stdout
def main():
    a=argparse.ArgumentParser()
    for n in ("factory","model_exe","fsr_exe","direct_exe","loader","out"):a.add_argument(n,type=Path)
    p=a.parse_args();p.out=p.out.resolve();p.out.mkdir(parents=True,exist_ok=False)
    matches=[f for f in p.factory.rglob("*.npz") if m.sha(f)==EXPECTED];assert len(matches)==1
    with np.load(matches[0],allow_pickle=False) as z:k={n:z[n] for n in z.files}
    names=['stem.weight','stem.bias']
    for i in range(2):names += [f'body.{i}.depth.weight',f'body.{i}.depth.bias',f'body.{i}.mix.weight',f'body.{i}.mix.bias']
    names+=['out.weight','out.bias'];assert set(names)==set(k)
    wf=p.out/'weights.f32';np.concatenate([k[n].ravel() for n in names]).astype('<f4').tofile(wf)
    yy,xx=np.indices((H,W),dtype='f4');proj=m.projection(.1,100,True)
    prior=None;model_cases=[]
    for i in range(6):
        reset=i in (0,3);step=i%3;scene=i//3
        shift=step
        qx=(xx-shift)/W
        rgb=np.stack([.12+.40*(.5+.5*np.sin(qx*18+scene*2)),.15+.28*(.5+.5*np.cos(yy/H*15+scene)),.08+.22*(.5+.5*np.sin((qx+yy/H)*10))],-1).astype('f4')
        # Keep explicitly protected dark and HDR regions in each scene.
        rgb[:2]=0.;rgb[2:4]=4.
        z=np.where((xx-shift)>W//2,5.,3.).astype('f4')
        depth=(proj.a+proj.b/z).astype('f4')
        # FSR consumes (-2,2)-scaled motion; zero jitter in FSR fixture.
        # CNN's previously qualified feature contract includes its fixed jitter offset.
        mv=np.zeros((H,W,2),'f4')
        if not reset:mv[...,0]=.5
        raw=np.concatenate([rgb*2,np.ones((H,W,1),'f4')],-1)
        old,olddepth=prior if prior is not None else (rgb,depth)
        oldraw=np.concatenate([old*.5,np.ones((H,W,1),'f4')],-1)
        base=p.out/f"frame-{i}";actual=p.out/f"model-{i}"
        for n,v in [('color',raw),('old-color',oldraw),('depth',depth),('old-depth',olddepth),('motion',mv)]:v.astype('<f4').tofile(str(base)+'-'+n+'.f32')
        zz,g=m.decode_depth(depth,proj);pp,pg=m.decode_depth(olddepth,proj);motion,mg=m.normalize_motion(mv,(-2,2),(.25,-.5))
        src=m.proxy(rgb);prev=m.proxy(old);f,hist=m.features(src,zz,g,motion,mg,prev,pp,pg,reset=reset)
        invoke([p.model_exe.resolve(),base,wf,actual,W,H,int(reset),'pooled',1,4,'guard-compact-texture'])
        output=np.fromfile(str(actual)+'-on.f32','<f4').reshape(H,W,3)
        expected=m.cnn(f,src,k,(1,4));err=float(np.max(np.abs(output-expected)));assert err<2e-5
        pack=np.fromfile(str(actual)+'-pack.f32','<f4');assert np.array_equal(pack[-W*H:].reshape(H,W),f[...,10])
        _,lin=m.check_linear(actual,raw,src,output)
        assert Path(str(actual)+'-texture.f32').read_bytes()==Path(str(actual)+'-linear.f32').read_bytes()
        assert Path(str(actual)+'-texture-off.f32').read_bytes()==raw.astype('<f4').tobytes()
        for name,data in [('off',raw),('on',np.fromfile(str(actual)+'-texture.f32','<f4')),('depth',depth),('motion',mv)]:data.astype('<f4').tofile(p.out/f'{name}-{i}.f32')
        model_cases.append({'frame':i,'reset':reset,'history_valid':int(hist.sum()),'cnn_max_error':err,'linear':lin})
        prior=(rgb,depth)
    assert all(c['history_valid']==0 if c['reset'] else c['history_valid']>0 for c in model_cases)
    report={'runtime_approved':False,'actual_game_route':False,'physical_gpu_measurement':False,'model_sha256':EXPECTED,'model_cases':model_cases,'modes':{},'status':'pending'}
    def save():(p.out/'sequence-report.json').write_text(json.dumps(report,indent=2)+'\n')
    save()
    for mode in ('off','on'):
        ref=p.out/f'ref-{mode}';direct=p.out/f'direct-{mode}'
        r=invoke([p.fsr_exe.resolve(),p.loader.resolve(),p.out/mode,p.out/'depth',p.out/'motion',ref,W,H,6])
        # Direct executable must not depend on prior-frame CPU files after bootstrap.
        # Only the independent reference saw those files.
        for i in range(1,6):
            for suffix in ('old-color','old-depth'):
                (p.out/f'frame-{i}-{suffix}.f32').unlink(missing_ok=True)
        d=invoke([p.direct_exe.resolve(),p.out/'frame',wf,direct,W,H,1,'pooled',1,4,'guard-compact-texture-queued',p.loader.resolve(),mode,6])
        assert r.count('create_rc=0')==1 and d.count('create_rc=0')==1
        assert 'reference_contexts=1 completed_frames=6 final_fence=6' in r
        assert 'sequence_contexts=1 completed_frames=6 final_fence=12' in d
        rows=[]
        for i in range(6):
            reset=int(i in (0,3))
            assert f'reference_sequence_frame={i} reset={reset} fence={i+1}' in r
            assert f'sequence_frame={i} reset={reset} consumer_fence={2*i+2} gpu_history={int(i>0)} history_reuploads={0 if i>0 else 2}' in d
            assert f'producer_fence={2*i+1} consumer_fence={2*i+2} intermediate_readbacks=0 intermediate_uploads=0 no_intermediate_cpu_wait=1' in d
            x=np.fromfile(str(ref)+f'-{i}.f32','<f4').reshape(H*2,W*2,4)
            y=np.fromfile(str(direct)+f'-{i}-queued-upscale.f32','<f4').reshape(H*2,W*2,4)
            err=float(np.max(np.abs(x-y)));assert np.isfinite(y).all() and np.any(y[...,:3]>0) and err<=2e-5
            rows.append({'frame':i,'reset':bool(reset),'max_error':err,'bit_exact':x.tobytes()==y.tobytes()})
        report['modes'][mode]={'one_context':True,'frames':rows};save()
    same={}
    for mode in ('off','on'):
        prefix=p.out/f'same-{mode}'
        d=invoke([p.direct_exe.resolve(),p.out/'frame',wf,prefix,W,H,1,'pooled',1,4,'guard-compact-texture-queued',p.loader.resolve(),'same-'+mode,6])
        assert d.count('create_rc=0')==1 and 'sequence_contexts=1 completed_frames=6 final_fence=6' in d
        rows=[]
        for i in range(6):
            reset=int(i in (0,3))
            assert f'same_list_fsr=1 frame={i} reset={reset} on={int(mode=="on")} fence={i+1} submissions=1 intermediate_cpu_wait=0' in d
            assert f'host_slot_frame={i} exact_owner_receipt=1 retired=1' in d
            assert f'sequence_frame={i} reset={reset} consumer_fence={i+1} gpu_history={int(i>0)} history_reuploads={0 if i>0 else 2}' in d
            x=(p.out/f'ref-{mode}-{i}.f32').read_bytes()
            y=(p.out/f'same-{mode}-{i}-queued-upscale.f32').read_bytes()
            assert x==y
            rows.append({'frame':i,'bit_exact':True})
        same[mode]={'one_context':True,'submissions_per_frame':1,'exact_owner_receipts':6,'frames':rows}
    report['same_list']=same;save()
    # No weights or historical inputs may be opened by the true bypass.
    missing=p.out/'intentionally-absent-weights.f32';assert not missing.exists()
    for i in range(6):
        for suffix in ('old-color','old-depth'):
            (p.out/f'frame-{i}-{suffix}.f32').unlink(missing_ok=True)
    b=invoke([p.direct_exe.resolve(),p.out/'frame',missing,p.out/'true-bypass',W,H,1,'pooled',1,4,'guard-compact-texture-queued',p.loader.resolve(),'bypass',6])
    assert b.count('create_rc=0')==1 and 'sequence_contexts=1 completed_frames=6 final_fence=6' in b
    bypass=[]
    for i in range(6):
        assert f'bypass_frame={i} reset={int(i in (0,3))} fence={i+1} model_dispatches=0 model_allocations=0' in b
        x=(p.out/f'ref-off-{i}.f32').read_bytes()
        y=(p.out/f'true-bypass-{i}-bypass.f32').read_bytes()
        assert x==y
        bypass.append({'frame':i,'bit_exact':True})
    report['true_bypass']={'frames':bypass,'model_dispatches':0,'model_allocations':0,'weights_file_absent':True,'history_files_absent':True}
    save()
    changes=[]
    for i in range(6):
        x,y=[np.fromfile(str(p.out/f'direct-{mode}-{i}-queued-upscale.f32'),'<f4').reshape(H*2,W*2,4) for mode in ('off','on')]
        delta=np.abs(x[...,:3]-y[...,:3]);changes.append({'frame':i,'changed_pixels':int(np.any(delta>2e-5,axis=-1).sum()),'max_rgb_delta':float(delta.max())})
    assert all(c['changed_pixels']>0 for c in changes)
    report.update({'status':'passed','changes':changes,'frame_count_per_mode':6,'cpu_wait_between_frames':True,'intermediate_cpu_wait':False,'gpu_raw_history_frames_per_mode':5,'history_cpu_files_removed':True})
    save();print('sequence_fsr_json='+json.dumps(report))
if __name__=='__main__':main()
