"""Development-only depth-valid gating study on one head identity.
The supplied geometry mask is privileged Blender data, not a game-ready sky/character mask.
"""
import argparse
import json
import runpy
from pathlib import Path
import numpy as np

ablation=runpy.run_path(str(Path(__file__).with_name('head-view-ablation.py')))
load=ablation['load'];train=ablation['train']

def gate_weights(valid):
    """Fixed mask gates, including a one-pixel inward boundary taper."""
    if valid.ndim!=2 or valid.dtype!=np.bool_:
        raise ValueError('boolean 2D validity mask required')
    h,w=valid.shape
    p=np.pad(valid,1,mode='edge')
    count=sum(p[j:j+h,i:i+w].astype(np.float32) for j in range(3) for i in range(3))
    hard=valid.astype(np.float32)
    return hard,hard*np.clip((count-4)/5,0,1)

def self_test():
    full=np.ones((5,5),bool);empty=np.zeros((5,5),bool)
    for a in gate_weights(full):np.testing.assert_equal(a,1)
    for a in gate_weights(empty):np.testing.assert_equal(a,0)
    mask=np.zeros((7,7),bool);mask[2:5,2:5]=True
    hard,taper=gate_weights(mask)
    np.testing.assert_array_equal(hard,mask)
    np.testing.assert_equal(taper[3,3],1)
    np.testing.assert_equal(taper[2,2],0)
    np.testing.assert_equal(taper[~mask],0)
    assert 0<taper[2,3]<1
    print('Gate self-tests passed')

def report(d,delta,weight,edge):
    x,y=d['x'],d['y'];m=d['mask']
    pred=np.clip(x+delta*weight.reshape(-1,1),0,1)
    err=np.abs(pred-y)
    return {k:float(err[region].mean()) for k,region in [('all',np.ones(len(m),bool)),('geometry',m),('background',~m),('foreground_boundary',edge)]}

def main():
    self_test()
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('inputs',nargs=4,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args()
    data=[load(path) for path in a.inputs]
    if len({d['meta']['source']['scene_sha256'] for d in data})!=4:raise ValueError('four different views required')
    rows=[]
    for i,d in enumerate(data):
        w,b,v,c=train([x for j,x in enumerate(data) if j!=i],'local',2026+i)
        delta=np.clip(np.maximum(d['local']@w+b,0)@v+c,-.15,.15)
        s=d['meta']['source'];valid=d['mask'].reshape(s['height'],s['width'])
        hard,taper=gate_weights(valid);edge=(valid&(taper<1)).ravel()
        if not edge.any():raise ValueError('no foreground boundary')
        gates={'identity':np.zeros_like(hard),'ungated':np.ones_like(hard),'hard_validity':hard,'taper_validity':taper}
        metrics={k:report(d,delta,g,edge) for k,g in gates.items()}
        for name in ('hard_validity','taper_validity'):
            if metrics[name]['background']!=metrics['identity']['background']:raise RuntimeError('invalid background changed')
        rows.append({'view':d['name'],'boundary_pixels':int(edge.sum()),'metrics':metrics})
    summary={name:{k:float(np.mean([r['metrics'][name][k] for r in rows])) for k in rows[0]['metrics'][name]} for name in rows[0]['metrics']}
    out={'development_only':True,'identity_count':1,'mask_source':'privileged Blender geometry validity, not runtime detection','folds':rows,'mean':summary}
    with a.output.open('x') as f:json.dump(out,f,indent=2,allow_nan=False)
    print(json.dumps(out,indent=2,allow_nan=False))

if __name__=='__main__':main()
