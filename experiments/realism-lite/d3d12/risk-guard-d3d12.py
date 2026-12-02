"""Compare exact pinned FFX descriptor WARP execution to independent NumPy.
Synthetic perspective, fractional motion, exposure and invalid history cases.
"""
import argparse,json,subprocess,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'teacher'))
from scene_inputs import projection,decode_depth,normalize_motion,features
from prepare_tensors import proxy
from sequence_dataset import sha
def cnn(f,rgb,weights,dilation=(1,4)):
    h,w,_=f.shape;lw,lh=w//2,h//2
    x=f[:lh*2,:lw*2].reshape(lh,2,lw,2,11).mean((1,3))
    def conv(x,name):return x@weights[name+'.weight'][:,:,0,0].T+weights[name+'.bias']
    x=np.maximum(conv(x,'stem'),0)
    for i in range(2):
        name=f'body.{i}';d=dilation[i];pad=np.pad(x,((d,d),(d,d),(0,0)));v=np.broadcast_to(weights[name+'.depth.bias'],x.shape).copy()
        k=weights[name+'.depth.weight'][:,0]
        for y in range(3):
            for xx in range(3):v+=pad[y*d:y*d+lh,xx*d:xx*d+lw]*k[:,y,xx]
        x=x+conv(np.maximum(v,0),name+'.mix')
    raw=.1*np.tanh(conv(x,'out'))
    yy,xx=np.indices((h,w),dtype='f4');xx=(xx+.5)*lw/w-.5;yy=(yy+.5)*lh/h-.5
    bx=np.floor(xx).astype('i4');by=np.floor(yy).astype('i4');fx=xx-bx;fy=yy-by
    result=np.zeros_like(rgb)
    for j in (0,1):
        for i in (0,1):
            result+=raw[np.clip(by+j,0,lh-1),np.clip(bx+i,0,lw-1)]*((fx if i else 1-fx)*(fy if j else 1-fy))[...,None]
    peak=rgb.max(-1);floor=rgb.min(-1)
    cap=.1*(.25+.75*np.clip(peak-floor+.1,0,1))
    strength=np.clip((.98-peak)/.12,0,1)*np.clip((peak-.005)/.035,0,1)*f[...,10]
    return np.clip(rgb+np.clip(result,-cap[...,None],cap[...,None])*strength[...,None],0,1)
def linear_reference(raw,src,dst,exposure):
    raw=raw.astype('f8');src=src.astype('f8');dst=dst.astype('f8')
    peak=np.maximum(src.max(-1),dst.max(-1));lin=raw[...,:3]/exposure
    mask=(raw[...,:3]>=0).all(-1)&(lin.max(-1)>1e-6)&(peak<.98)&(src!=dst).any(-1)
    def inverse(v):
        v=np.clip(v,0,.98)
        l=np.where(v<=.04045,v/12.92,((v+.055)/1.055)**2.4)
        return np.where(l<=.75,l,.75-.25*np.log(np.maximum((1-l)*4,1e-8)))
    cap=.25*np.maximum(lin,.02)
    delta=np.clip(inverse(dst)-inverse(src),-cap,cap)*np.clip((.98-peak)/.08,0,1)[...,None]
    result=raw.copy();result[...,:3]=np.where(mask[...,None],np.maximum(raw[...,:3]+exposure*delta,0),raw[...,:3])
    return result.astype('f4'),mask
def check_linear(prefix,raw,src,dst):
    v=np.fromfile(str(prefix)+'-linear.f32','<f4').reshape(raw.shape)
    off=np.fromfile(str(prefix)+'-linear-off.f32','<f4').reshape(raw.shape)
    invalid=np.fromfile(str(prefix)+'-linear-invalid.f32','<f4').reshape(raw.shape)
    expected,mask=linear_reference(raw,src,dst,2.)
    error=float(np.max(np.abs(v-expected)))
    assert np.isfinite(v).all() and error<2e-5 and np.array_equal(v[...,3],raw[...,3])
    assert np.array_equal(off,raw) and np.array_equal(invalid,raw) and np.array_equal(v[~mask],raw[~mask])
    assert mask.any() and (~mask).any() and np.any(v[mask,:3]!=raw[mask,:3])
    limit=.5*np.maximum(raw[...,:3]/2,.02)+2e-6
    assert np.all(np.abs(v[mask,:3]-raw[mask,:3])<=limit[mask])
    return v,{'max_error':error,'changed_eligible':int(mask.sum()),'protected_exact':int((~mask).sum()),'off_exact':True,'invalid_exposure_exact':True,'alpha_exact':True,'bounded_delta':True}
def run(weights,exe,out,model_name,dilation,expected_sha,compact=False,texture=False,queued=False,clean_fsr=False,quantized_color=False,fp16_color=False):
    out.mkdir(parents=True,exist_ok=False)
    assert sha(weights)==expected_sha
    with np.load(weights,allow_pickle=False) as z:k={n:z[n] for n in z.files}
    names=['stem.weight','stem.bias']
    for i in range(2):names += [f'body.{i}.depth.weight',f'body.{i}.depth.bias',f'body.{i}.mix.weight',f'body.{i}.mix.bias']
    names+=['out.weight','out.bias'];assert set(names)==set(k)
    wf=out/'weights.f32';np.concatenate([k[n].ravel() for n in names]).astype('<f4').tofile(wf)
    results=[]
    cases=[('fsr-clean',96,64,True)] if clean_fsr else [('fractional',32,24,False),('reset',31,23,True)]
    for case,w,h,reset in cases:
        rng=np.random.default_rng(42);c=rng.uniform(.02,1.8,(h,w,3)).astype('f4');old=rng.uniform(.02,1.8,(h,w,3)).astype('f4')
        c[0,1]=[8.,.3,.1];c[0,2]=[-.02,.1,.4];c[0,3]=0.;c[0,4]=[.12,.23,.35]
        if clean_fsr:c=np.maximum(c,0)
        rgba=np.concatenate([c*2,rng.uniform(.25,1,(h,w,1)).astype('f4')],-1)
        oldrgba=np.concatenate([old*.5,np.ones((h,w,1),'f4')],-1)
        if quantized_color:
            rgba=rgba.astype('f2').astype('f4');oldrgba=oldrgba.astype('f2').astype('f4')
            c=rgba[...,:3]/2;old=oldrgba[...,:3]*2
        assert not fp16_color or quantized_color
        z=np.full((h,w),3,'f4');pz=z.copy();pz[:,w//2]=5;z[0,0]=0
        p=projection(.1,100,True)
        d=np.where(z>0,p.a+p.b/np.maximum(z,.1),np.nan).astype('f4');pd=(p.a+p.b/pz).astype('f4')
        m=np.zeros((h,w,2),'f4');m[...,0]=-.125;m[...,1]=.5;m[1,1]=np.nan
        if clean_fsr:
            d[0,0]=d[0,1];m[1,1]=0
        f0=out/case;f1=out/(case+'-actual')
        for n,v in [('color',rgba),('old-color',oldrgba),('depth',d),('old-depth',pd),('motion',m)]:v.astype('<f4').tofile(str(f0)+'-'+n+'.f32')
        zz,g=decode_depth(d,p);pp,pg=decode_depth(pd,p);mv,mg=normalize_motion(m,(-2,2),(.25,-.5))
        rgb=proxy(c);prev=proxy(old);f,history=features(rgb,zz,g,mv,mg,prev,pp,pg,reset=reset)
        import os
        env=os.environ.copy();env.pop('DECKBILD_FSR_FP16_COLOR',None)
        if fp16_color:env['DECKBILD_FSR_FP16_COLOR']='1'
        subprocess.run([str(exe.resolve()),str(f0.resolve()),str(wf.resolve()),str(f1.resolve()),str(w),str(h),str(int(reset)),'pooled',str(dilation[0]),str(dilation[1]),'guard-compact-texture-queued' if queued else 'guard-compact-texture' if texture else 'guard-compact' if compact else 'guard'],check=True,timeout=90,env=env)
        pack=np.fromfile(str(f1)+'-pack.f32','<f4');lh,lw=h//2,w//2;gpu=pack[:lh*lw*11].reshape(lh,lw,11);source=pack[lh*lw*11:lh*lw*11+w*h*3].reshape(h,w,3);valid=pack[-w*h:].reshape(h,w)
        assert np.array_equal(valid,f[...,10])
        expected=f[:lh*2,:lw*2].reshape(lh,2,lw,2,11).mean((1,3))
        assert np.isfinite(gpu).all() and np.array_equal(gpu[...,9],expected[...,9]) and np.array_equal(gpu[...,10],expected[...,10])
        err=float(np.max(np.abs(gpu-expected)));assert err<2e-5,(case,err)
        actual=np.fromfile(str(f1)+'-on.f32','<f4').reshape(h,w,3);off=np.fromfile(str(f1)+'-off.f32','<f4').reshape(h,w,3)
        ref=cnn(f,rgb,k,dilation);e=float(np.max(np.abs(actual-ref)));assert e<2e-5 and np.array_equal(off,source),(case,e)
        protected=(valid==0)|(source.max(-1)>=.98)|(source.max(-1)<=.005)
        assert np.array_equal(actual[protected],source[protected])
        _,lininfo=check_linear(f1,rgba,source,actual)
        if texture:
            assert compact
            for a,b in [('texture','linear'),('texture-off','linear-off'),('texture-invalid','linear-invalid')]:
                assert Path(str(f1)+'-'+a+'.f32').read_bytes()==Path(str(f1)+'-'+b+'.f32').read_bytes(),(case,a)
            original=np.fromfile(str(f1)+'-original.f32','<f4').reshape(rgba.shape)
            assert np.array_equal(original,rgba)
            lininfo.update({'typed_texture_readback_exact':True,'source_unchanged':True,'texture_off_exact':True,'texture_invalid_exposure_exact':True})
        if queued:
            assert texture and compact
            linear=np.fromfile(str(f1)+'-linear.f32','<f4').reshape(h,w,4)
            expanded=np.repeat(np.repeat(linear,2,axis=0),2,axis=1)
            downstream=np.fromfile(str(f1)+'-queued-upscale.f32','<f4').reshape(h*2,w*2,4)
            assert np.array_equal(downstream,expanded),(case,'queued 2x output mismatch')
            lininfo.update({'queued_downstream_exact':True,'downstream_pixels':h*w*4,'downstream_shape':[h*2,w*2]})
        results.append({'scene_linear':lininfo,'case':case,'shape':[h,w],'feature_max_error':err,'cnn_max_error':e,'history_valid':int(history.sum()),'mask_exact':True,'off_exact_proxy':True,'guard_protected_exact':True,'guard_protected_count':int(protected.sum())})
    report={'runtime_approved':False,'backend':'D3D12 WARP','compact_scratch':compact,'quantized_color':quantized_color,'fp16_color':fp16_color,'texture_handoff':texture,'queued_handoff':queued,'model':model_name,'dilation':dilation,'model_sha256':sha(weights),'cases':results,'live_game_route':False,'logical_800p_bytes':{'original_pack':1280*800*14*4,'pooled_pack':(640*400*11+1280*800*3)*4,'original_pack_scratch_output':1280*800*17*4+640*400*16*3*4,'pooled_pack_scratch_output':(640*400*11+1280*800*6+640*400*16*3)*4,'guard_validity_plane':1280*800*4,'guarded_pooled_pack':(640*400*11+1280*800*4)*4,'guarded_pooled_pack_scratch_proxy_linear_output':(640*400*11+1280*800*11+640*400*16*(2 if compact else 3))*4}}
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print('risk_guard_d3d12_json='+json.dumps(report))
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('weights','exe','out'):a.add_argument(n,type=Path)
    x=a.parse_args();manifest=json.loads((x.weights/'frozen.json').read_text())
    assert manifest['runtime_approved'] is False
    x.out.mkdir(parents=True,exist_ok=False)
    assert manifest['selected']=='risk-cap0.1-edge0'
    name='risk';m=manifest['models'][name]
    assert m['sha256']=='d178ce803441e47c7f4778505d00903c21ad4a2c2e2855f185c943fdbc9877e1'
    run(x.weights/(name+'.npz'),x.exe,x.out/name,name,(1,4),m['sha256'])
