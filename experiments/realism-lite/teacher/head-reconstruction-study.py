"""Paired head scan reconstruction study, same identity held-out views.
CPU simulation of the guided and fast Vulkan composite equations, not GPU readback.
"""
import argparse
import json
import runpy
from pathlib import Path
import numpy as np
from PIL import Image

ablation=runpy.run_path(str(Path(__file__).with_name('head-view-ablation.py')))
load=ablation['load'];train=ablation['train']

def reduce_area(x,scale):
    h,w,c=x.shape
    if h%scale or w%scale:raise ValueError('integer scale required')
    return x.reshape(h//scale,scale,w//scale,scale,c).mean((1,3))

def features(x):
    h,w=x.shape[:2];p=np.pad(x,((1,1),(1,1),(0,0)),mode='edge')
    return np.concatenate([p[j:j+h,i:i+w] for j in range(3) for i in range(3)],axis=-1).reshape(-1,27)-.5

def taper(mask):
    h,w=mask.shape;p=np.pad(mask,1,mode='edge')
    count=sum(p[j:j+h,i:i+w].astype(np.float32) for j in range(3) for i in range(3))
    return mask*np.clip((count-4)/5,0,1)

def reconstruct(x,low,delta,gate,fast,hybrid=False):
    h,w=x.shape[:2];lh,lw=low.shape[:2]
    yy,xx=np.mgrid[:h,:w];u=(xx+.5)*lw/w-.5;v=(yy+.5)*lh/h-.5
    ix=np.floor(u).astype(int);iy=np.floor(v).astype(int);fx=u-ix;fy=v-iy
    total=np.zeros((h,w));acc=np.zeros_like(x,dtype=np.float64);colors=np.zeros_like(acc);linear=np.zeros_like(acc);linear_colors=np.zeros_like(acc)
    for dy in (0,1):
        for dx in (0,1):
            qx=np.clip(ix+dx,0,lw-1);qy=np.clip(iy+dy,0,lh-1)
            c=low[qy,qx];r=delta[qy,qx]
            weight=(fx if dx else 1-fx)*(fy if dy else 1-fy)
            linear+=weight[...,None]*r;linear_colors+=weight[...,None]*c
            if not fast:weight*=np.exp(-np.sum((x-c)**2,axis=-1)/.0128)
            total+=weight;acc+=weight[...,None]*r;colors+=weight[...,None]*c
    confidence=np.clip(total/.25,0,1)
    if fast:confidence=np.clip(4*np.exp(-np.sum((x-colors)**2,axis=-1)/.0128),0,1)
    residual=np.divide(acc,total[...,None],out=np.zeros_like(acc),where=total[...,None]>1e-8)
    use_fast=(gate==1)&(np.sum((x-linear_colors)**2,axis=-1)<=.0025) if hybrid else np.zeros((h,w),bool)
    if hybrid:
        residual=np.where(use_fast[...,None],linear,residual);confidence=np.where(use_fast,1.,confidence)
    return np.clip(x+residual*(confidence*gate)[...,None],0,1).astype(np.float32),use_fast

def metric(x,y,p,mask,edge):
    e=np.abs(p-y);result={}
    for name,m in [('all',np.ones_like(mask)),('geometry',mask),('background',~mask),('boundary',edge)]:
        result[name]=float(e[m].mean())
    result['background_change']=float(np.abs(p[~mask]-x[~mask]).max())
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('inputs',nargs=4,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args()
    data=[load(path) for path in a.inputs]
    if len({d['meta']['source']['scene_sha256'] for d in data})!=4:raise ValueError('four different views required')
    folds=[]
    for i,d in enumerate(data):
        w,b,v,c=train([x for j,x in enumerate(data) if j!=i],'local',2026+i)
        s=d['meta']['source'];h,ww=s['height'],s['width']
        x=d['x'].reshape(h,ww,3);y=d['y'].reshape(h,ww,3);mask=d['mask'].reshape(h,ww)
        gate=taper(mask);edge=mask&(gate<1)
        if not edge.any():raise ValueError('missing boundary')
        results={'identity':metric(x,y,x,mask,edge)}
        preview=[x,y]
        for scale in (1,2,4):
            low=reduce_area(x,scale);f=features(low)
            delta=np.clip(np.maximum(f@w+b,0)@v+c,-.15,.15).reshape(low.shape).astype(np.float16).astype(np.float32)
            images={}
            for fast in (False,True):
                name=('fast' if fast else 'guided')+'_s'+str(scale)
                pred,_=reconstruct(x,low,delta,gate,fast)
                results[name]=metric(x,y,pred,mask,edge)
                if results[name]['background_change']!=0:raise RuntimeError('masked background modified')
                images[name]=pred
            pred,selected=reconstruct(x,low,delta,gate,False,True)
            name='hybrid_s'+str(scale)
            results[name]=metric(x,y,pred,mask,edge)
            results[name]['fast_fraction_geometry']=float(selected[mask].mean())
            if results[name]['background_change']!=0:raise RuntimeError('masked background modified')
            np.testing.assert_array_equal(pred[edge],images['guided_s'+str(scale)][edge])
            Image.fromarray(np.uint8(np.clip(pred,0,1)*255+.5)).save(a.output.parent/(d['name']+'-hybrid-s'+str(scale)+'.png'))
            diff=np.abs(images['fast_s'+str(scale)]-images['guided_s'+str(scale)])
            results['difference_s'+str(scale)]={'geometry':float(diff[mask].mean()),'boundary':float(diff[edge].mean()),'max':float(diff.max())}
            preview.extend([images['guided_s'+str(scale)],images['fast_s'+str(scale)]])
        # input, teacher, native pair, half pair, quarter pair
        sheet=np.concatenate([np.concatenate(preview[j:j+2],axis=1) for j in range(0,len(preview),2)],axis=0)
        Image.fromarray(np.uint8(np.clip(sheet,0,1)*255+.5)).save(a.output.parent/(d['name']+'-reconstruction.png'))
        folds.append({'view':d['name'],'metrics':results})
    summary={name:{k:float(np.mean([r['metrics'][name][k] for r in folds])) for k in folds[0]['metrics'][name]} for name in folds[0]['metrics']}
    out={'development_only':True,'identity_count':1,'method':'same subject leave-one-view-out; full-res trained model frozen across scales; privileged mask','preview_order':['input,teacher','guided native,fast native','guided half,fast half','guided quarter,fast quarter'],'folds':folds,'mean':summary}
    with a.output.open('x') as f:json.dump(out,f,indent=2,allow_nan=False)
    print(json.dumps({'mean':summary},indent=2,allow_nan=False))

if __name__=='__main__':main()
