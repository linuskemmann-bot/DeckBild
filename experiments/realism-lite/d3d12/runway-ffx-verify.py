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
def cnn(f,rgb,weights):
    h,w,_=f.shape;lw,lh=w//2,h//2
    x=f[:lh*2,:lw*2].reshape(lh,2,lw,2,11).mean((1,3))
    def conv(x,name):return x@weights[name+'.weight'][:,:,0,0].T+weights[name+'.bias']
    x=np.maximum(conv(x,'stem'),0)
    for i in range(2):
        name=f'body.{i}';pad=np.pad(x,((1,1),(1,1),(0,0)));v=np.broadcast_to(weights[name+'.depth.bias'],x.shape).copy()
        k=weights[name+'.depth.weight'][:,0]
        for y in range(3):
            for xx in range(3):v+=pad[y:y+lh,xx:xx+lw]*k[:,y,xx]
        x=x+conv(np.maximum(v,0),name+'.mix')
    raw=.1*np.tanh(conv(x,'out'))
    yy,xx=np.indices((h,w),dtype='f4');xx=(xx+.5)*lw/w-.5;yy=(yy+.5)*lh/h-.5
    bx=np.floor(xx).astype('i4');by=np.floor(yy).astype('i4');fx=xx-bx;fy=yy-by
    result=rgb.copy()
    for j in (0,1):
        for i in (0,1):
            result+=raw[np.clip(by+j,0,lh-1),np.clip(bx+i,0,lw-1)]*((fx if i else 1-fx)*(fy if j else 1-fy))[...,None]
    return np.clip(result,0,1)
def run(weights,exe,out):
    out.mkdir(parents=True,exist_ok=False)
    assert sha(weights)=='3399d4ee021b5b92f944be1c53bfca0ec3bf06de57748cd5f8e74a3573250369'
    with np.load(weights,allow_pickle=False) as z:k={n:z[n] for n in z.files}
    names=['stem.weight','stem.bias']
    for i in range(2):names += [f'body.{i}.depth.weight',f'body.{i}.depth.bias',f'body.{i}.mix.weight',f'body.{i}.mix.bias']
    names+=['out.weight','out.bias'];assert set(names)==set(k)
    wf=out/'weights.f32';np.concatenate([k[n].ravel() for n in names]).astype('<f4').tofile(wf)
    results=[]
    for case,w,h,reset in [('fractional',32,24,False),('reset',31,23,True)]:
        rng=np.random.default_rng(42);c=rng.uniform(.02,1.8,(h,w,3)).astype('f4');old=rng.uniform(.02,1.8,(h,w,3)).astype('f4')
        z=np.full((h,w),3,'f4');pz=z.copy();pz[:,w//2]=5;z[0,0]=0
        p=projection(.1,100,True)
        d=np.where(z>0,p.a+p.b/np.maximum(z,.1),np.nan).astype('f4');pd=(p.a+p.b/pz).astype('f4')
        m=np.zeros((h,w,2),'f4');m[...,0]=-.125;m[...,1]=.5;m[1,1]=np.nan
        f0=out/case;f1=out/(case+'-actual')
        for n,v in [('color',np.concatenate([c*2,np.ones((h,w,1),'f4')],-1)),('old-color',np.concatenate([old*.5,np.ones((h,w,1),'f4')],-1)),('depth',d),('old-depth',pd),('motion',m)]:v.astype('<f4').tofile(str(f0)+'-'+n+'.f32')
        zz,g=decode_depth(d,p);pp,pg=decode_depth(pd,p);mv,mg=normalize_motion(m,(-2,2),(.25,-.5))
        rgb=proxy(c);prev=proxy(old);f,history=features(rgb,zz,g,mv,mg,prev,pp,pg,reset=reset)
        subprocess.run([str(exe.resolve()),str(f0.resolve()),str(wf.resolve()),str(f1.resolve()),str(w),str(h),str(int(reset))],check=True,timeout=90)
        pack=np.fromfile(str(f1)+'-pack.f32','<f4');gpu=pack[:w*h*11].reshape(h,w,11);source=pack[w*h*11:].reshape(h,w,3)
        assert np.isfinite(gpu).all() and np.array_equal(gpu[...,9],f[...,9]) and np.array_equal(gpu[...,10],f[...,10])
        err=float(np.max(np.abs(gpu-f)));assert err<2e-5,(case,err)
        actual=np.fromfile(str(f1)+'-on.f32','<f4').reshape(h,w,3);off=np.fromfile(str(f1)+'-off.f32','<f4').reshape(h,w,3)
        ref=cnn(f,rgb,k);e=float(np.max(np.abs(actual-ref)));assert e<2e-5 and np.array_equal(off,source),(case,e)
        f2=out/(case+'-pooled')
        subprocess.run([str(exe.resolve()),str(f0.resolve()),str(wf.resolve()),str(f2.resolve()),str(w),str(h),str(int(reset)),'pooled'],check=True,timeout=90)
        pooled=np.fromfile(str(f2)+'-pack.f32','<f4');lh,lw=h//2,w//2
        expected=f[:lh*2,:lw*2].reshape(lh,2,lw,2,11).mean((1,3))
        actual_pool=pooled[:lh*lw*11].reshape(lh,lw,11)
        actual_src=pooled[lh*lw*11:].reshape(h,w,3)
        p_on=np.fromfile(str(f2)+'-on.f32','<f4').reshape(h,w,3);p_off=np.fromfile(str(f2)+'-off.f32','<f4').reshape(h,w,3)
        pe=float(np.max(np.abs(actual_pool-expected)));oe=float(np.max(np.abs(p_on-actual)))
        assert np.isfinite(pooled).all() and pe<2e-5 and oe<2e-5 and np.array_equal(actual_src,source) and np.array_equal(p_off,off)
        assert np.array_equal(actual_pool[...,9:11],expected[...,9:11])
        results.append({'pooled_feature_max_error':pe,'pooled_output_vs_original_max_error':oe,'packed_bytes_original':int(pack.nbytes),'packed_bytes_pooled':int(pooled.nbytes),'case':case,'shape':[h,w],'feature_max_error':err,'cnn_max_error':e,'history_valid':int(history.sum()),'mask_exact':True,'off_exact_proxy':True})
    report={'runtime_approved':False,'backend':'D3D12 WARP','model_sha256':sha(weights),'cases':results,'live_game_route':False,'logical_800p_bytes':{'original_pack':1280*800*14*4,'pooled_pack':(640*400*11+1280*800*3)*4,'original_pack_scratch_output':1280*800*17*4+640*400*16*3*4,'pooled_pack_scratch_output':(640*400*11+1280*800*6+640*400*16*3)*4}}
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print('ffx_scene_actual_json='+json.dumps(report))
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for n in ('weights','exe','out'):a.add_argument(n,type=Path)
    x=a.parse_args();run(x.weights,x.exe,x.out)
