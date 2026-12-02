"""Controlled model width / spatial grid experiment.
All cells use the same seed, data, optimizer and multi-phase loss. The extra
w32_f4_weak cell isolates the strength of the phase loss. Prior blind scenes
are now development data; only new scenes are blind. No production model.
"""
import argparse,json,runpy
from pathlib import Path
import numpy as np
A=runpy.run_path(str(Path(__file__).parent/'architecture-search.py'))
P=A['P'];R=A['R'];V=A['V']
SPECS={f'w{n}_f{f}':(n,1 if n==12 else 2,f,24.) for n in (12,32,64) for f in (2,4)}
SPECS['w32_f4_weak']=(32,2,4,6.)
SHIFTS=((0,1),(1,0),(1,1),(2,2),(0,3),(3,0),(3,3))
def fit(items,spec,seed,steps):
    n,depth,f,phase_weight=spec
    p=A['init'](spec[:3],seed);rng=np.random.default_rng(seed+100)
    mom=[np.zeros_like(v) for v in p];var=[np.zeros_like(v) for v in p]
    views=[(A['prepare'](d,f),[A['prepare'](V['shifted'](d,dy,dx),f) for dy,dx in SHIFTS]) for d in items]
    for step in range(1,steps+1):
        a,bv=views[rng.integers(len(views))]
        k=rng.integers(len(SHIFTS));dy,dx=SHIFTS[k];b=bv[k]
        i=np.concatenate([rng.choice(pool,20) for pool in a['pools']]);_,w=V['shape'](a['d']);j=i+dy*w+dx
        x=a['d']['x'][i];xx=b['d']['x'][j];np.testing.assert_array_equal(x,xx)
        o,pre,s=A['forward'](a,p,i);ob,preb,sb=A['forward'](b,p,j)
        phase=phase_weight*((o-x)-(ob-xx))/o.size
        ga=A['backward'](p,P['grad'](a,i,o,(8.,4.,.25))+phase,pre,s)
        gb=A['backward'](p,P['grad'](b,j,ob,(8.,4.,.25))-phase,preb,sb)
        for v,m,q,g,h in zip(p,mom,var,ga,gb):
            delta=(g+h)*.5;m*=.9;m+=.1*delta;q*=.999;q+=.001*delta*delta
            v-=.0006*(m/(1-.9**step))/(np.sqrt(q/(1-.999**step))+1e-8)
    assert all(np.isfinite(v).all() for v in p)
    return p
def train(old,failed,validation,previous,controls,out,steps):
    training=[d for d in R['load_archive'](old) if d['meta']['split']=='train']+R['load_archive'](failed)+R['load_archive'](previous)
    valid=R['load_archive'](validation)
    assert len(training)>=6 and len(valid)==2
    training=[P['quantized'](d) for d in training];valid=[P['quantized'](d) for d in valid]
    hashes=[P['source_hash'](d) for d in training+valid];assert len(set(hashes))==len(hashes)
    out.mkdir(parents=True,exist_ok=False)
    report={'runtime_approved':False,'seen_hashes':hashes,'training':[d['name'] for d in training],'validation':[d['name'] for d in valid],'steps':steps,'phase_shifts':SHIFTS,'models':{}}
    for name in ['previous388','previous2084',*SPECS]:
        if name.startswith('previous'):
            src='original388' if name=='previous388' else 'w32_f4'
            pkg=json.loads((controls/(src+'.json')).read_text());p,sp=A['unpack'](pkg);phase=None
        else:
            sp=SPECS[name][:3];phase=SPECS[name][3];p=fit(training,SPECS[name],15610,steps);pkg=A['package'](p,sp,15610)
        rows=[A['metrics'](d,p,sp)[0] for d in valid]
        report['models'][name]={'sha256':pkg['sha256'],'parameters':pkg['parameters'],'factor':sp[2],'phase_weight':phase,'mac_800p':A['macs'](*sp[:2])*(1280//sp[2])*(800//sp[2]),'validation':rows,'score':max(r['score'] for r in rows),'validation_gate':all(r['gate'] for r in rows)}
        (out/(name+'.json')).write_text(json.dumps(pkg,indent=2,allow_nan=False))
        np.asarray(pkg['weights'],dtype='<f4').tofile(out/(name+'.f32'))
        print('factorial_validation',name,report['models'][name]['score'],report['models'][name]['validation_gate'],flush=True)
    rs=report['models']
    # Select only among validation-eligible candidates, then form a Pareto
    # frontier. A rejected candidate cannot dominate an eligible one.
    ok=[n for n in rs if rs[n]['validation_gate']]
    report['pareto']=[n for n in ok if not any(rs[k]['score']<=rs[n]['score'] and rs[k]['mac_800p']<=rs[n]['mac_800p'] and (rs[k]['score']<rs[n]['score'] or rs[k]['mac_800p']<rs[n]['mac_800p']) for k in ok if k!=n)]
    report['preselected']=min(report['pareto'],key=lambda n:rs[n]['score']) if report['pareto'] else None
    (out/'training-report.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print('factorial_preselected='+str(report['preselected']),flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser();sub=a.add_subparsers(dest='mode',required=True)
    t=sub.add_parser('train')
    for n in ('old','failed','validation','previous','controls','out'):t.add_argument(n,type=Path)
    t.add_argument('--steps',type=int,default=1600)
    t=sub.add_parser('test')
    for n in ('frozen','scenes','out'):t.add_argument(n,type=Path)
    x=a.parse_args()
    if x.mode=='train':train(x.old,x.failed,x.validation,x.previous,x.controls,x.out,x.steps)
    else:A['test'](x.frozen,x.scenes,x.out)
