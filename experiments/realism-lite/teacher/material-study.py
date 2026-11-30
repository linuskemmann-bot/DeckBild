"""Material-specific diagnostic with fixed 375-parameter architecture.
Procedural scene holdout only; weights not promoted to runtime.
"""
import argparse,json,runpy
from pathlib import Path
import numpy as np
from PIL import Image
trainer=runpy.run_path(str(Path(__file__).with_name('train-npz-student.py')))
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('inputs',nargs=5,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args()
    data=[trainer['load'](path) for path in a.inputs];trainer['split_check'](data)
    for d,path in zip(data,a.inputs):
        with np.load(path,allow_pickle=False) as npz:d['index']=npz['object_index'].ravel()
        if not all(np.sum(d['index']==i)>100 for i in range(1,5)):raise ValueError('missing material coverage')
    train=[d for d in data if d['meta']['split']=='train']
    w,b,v,c=trainer['fit'](train,steps=3000)
    old=np.asarray(json.loads(Path(__file__).with_name('student-v054.json').read_text())['weights'],np.float32)
    rows=[]
    for d in data:
        x,y,f=d['x'],d['y'],d['f'];idx=d['index']
        # Previous runtime candidate uses hidden-major and output-major flat arrays.
        prev=np.clip(x+np.clip(np.maximum(f@old[:324].reshape(12,27).T+old[324:336],0)@old[336:372].reshape(3,12).T+old[372:375],-.15,.15),0,1)
        new=np.clip(x+np.clip(np.maximum(f@w+b,0)@v+c,-.15,.15),0,1)
        metrics={}
        for i,name in enumerate(('skin_proxy','fabric','leather','metal','floor'),1):
            m=(idx==i)&d['valid']
            if m.any():metrics[name]={'pixels':int(m.sum()),'identity':float(np.abs(x[m]-y[m]).mean()),'previous':float(np.abs(prev[m]-y[m]).mean()),'candidate':float(np.abs(new[m]-y[m]).mean())}
        row={'asset':d['meta']['asset_id'],'split':d['meta']['split'],'metrics':metrics};rows.append(row)
        s=d['meta']['source'];h,ww=s['height'],s['width']
        sheet=np.concatenate([q.reshape(h,ww,3) for q in (x,prev,new,y)],axis=1)
        Image.fromarray(np.uint8(np.clip(sheet,0,1)*255+.5)).save(a.output.parent/(row['asset']+'-comparison.png'))
    # Holdout means weighted by visible material pixels; no test-based tuning.
    test=[r for r in rows if r['split']=='test'];summary={}
    for name in ('skin_proxy','fabric','leather','metal','floor'):
        group=[r['metrics'][name] for r in test if name in r['metrics']];n=sum(g['pixels'] for g in group)
        summary[name]={'pixels':n,**{k:sum(g[k]*g['pixels'] for g in group)/n for k in ('identity','previous','candidate')}}
    out={'development_only':True,'parameters':375,'macs_per_pixel':360,'steps':3000,'scope':'procedural material scenes, no independent human identities','preview_order':['input','previous model','candidate','teacher'],'test':summary,'scenes':rows}
    with a.output.open('x') as f:json.dump(out,f,indent=2,allow_nan=False)
    print(json.dumps({'test':summary},indent=2,allow_nan=False))
if __name__=='__main__':main()
