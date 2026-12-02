"""Diagnostic, target-informed residual representation, not a deployable model.
Only development scenes (train/validation) inform the next architecture choice.
Least-squares coefficients use target pixels; do not interpret as predicted
image quality or a rigorous optimum under the MAE/clipping constraints.
"""
import argparse,json
from pathlib import Path
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import lsmr
from prepare_tensors import prepare,read_exr
from sequence_dataset import sha
def interpolation(h,w,factor):
    lh,lw=h//factor,w//factor
    yy,xx=np.indices((h,w),dtype='f8')
    xx=(xx+.5)*lw/w-.5;yy=(yy+.5)*lh/h-.5
    bx=np.floor(xx).astype(int);by=np.floor(yy).astype(int);fx=xx-bx;fy=yy-by
    row=np.arange(h*w);cols=[];weights=[]
    for j in (0,1):
        for i in (0,1):
            cols.append((np.clip(by+j,0,lh-1)*lw+np.clip(bx+i,0,lw-1)).ravel())
            weights.append(((fx if i else 1-fx)*(fy if j else 1-fy)).ravel())
    A=coo_matrix((np.concatenate(weights),(np.tile(row,4),np.concatenate(cols))),shape=(h*w,lh*lw)).tocsr()
    assert np.max(np.abs(A@np.ones(lh*lw)-1))<1e-12
    return A
def analyze(v):
    x=v['input'];y=v['target'];r=y-x;h,w,_=r.shape
    identity=float(np.abs(r).mean());assert identity>0
    report={'identity_mae':identity,'residual_over_bound_fraction':float((np.abs(r)>.1).mean()),'pixelwise_bounded_mae':float(np.abs(np.clip(x+np.clip(r,-.1,.1),0,1)-y).mean()),'grids':{}}
    for factor in (2,4,8):
        A=interpolation(h,w,factor)
        coefficients=[];stops=[]
        for c in range(3):
            s=lsmr(A,r[...,c].ravel().astype('f8'),atol=1e-8,btol=1e-8,maxiter=150)
            coefficients.append(np.clip(s[0],-.1,.1));stops.append(int(s[1]))
        pred=np.clip(x+(A@np.stack(coefficients,axis=-1)).reshape(h,w,3),0,1)
        mae=float(np.abs(pred-y).mean())
        report['grids'][str(factor)]={'mae':mae,'gain_percent':100*(1-mae/identity),'lsmr_stop':stops}
    return report
def run(root,out):
    result=[]
    for split in ('train','validation'):
        for p in sorted((root/('quality-ladder-'+split)).glob('**/manifest.json')):
            m=json.loads(p.read_text());assert m['split']==split and m['schema']==2
            raw={}
            for n in ('low','medium','target'):
                q=p.parent/(n+'.exr');assert sha(q)==m['files'][n]['sha256']
                raw[n]=read_exr(q,'ViewLayer')
            for n in ('low','medium'):
                v=prepare(raw[n],raw['target'],(m['height'],m['width']))
                result.append({'scene':m['asset_id'],'split':split,'level':n,**analyze(v)})
    assert len(result)==10
    report={'schema':1,'target_informed':True,'deployable':False,'runtime_approved':False,'rows':result}
    out.mkdir(parents=True,exist_ok=False);(out/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print('residual_diagnostic_json='+json.dumps(report,allow_nan=False))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('root',type=Path);a.add_argument('out',type=Path);x=a.parse_args();run(x.root,x.out)
