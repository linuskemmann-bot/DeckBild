"""Independent head evaluation. Candidate fitting excludes every Artec view.
Existing training archives are versioned by CI run; no weight selection on Artec.
"""
import argparse,json,runpy
from pathlib import Path
import numpy as np
from PIL import Image
study=runpy.run_path(str(Path(__file__).with_name('mixed-appearance-study.py')))
class Tree:
    def __init__(self,root):self.root=root
    def read(self,name):return (self.root/name).read_bytes()
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('materials',type=Path);p.add_argument('heads',type=Path);p.add_argument('independent',type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args()
    load=study['load'];fit=study['fit']
    materials=[load(Tree(a.materials),f'material-{i}','material') for i in (11,22)]
    heads=[load(Tree(a.heads),f'view-{i}','head') for i in range(3)]
    test=[load(Tree(a.independent),f'view-{i}','head') for i in range(4)]
    if not all(d['meta']['split']=='train' for d in materials+heads):raise ValueError('invalid training splits')
    if not all(d['meta']['asset_id']=='infinite-head-scan' for d in heads):raise ValueError('unexpected training identity')
    if not all(d['meta']['asset_id']=='artec-head-independent' and d['meta']['split']=='test' for d in test):raise ValueError('unexpected independent identity')
    if len({d['meta']['source']['scene_sha256'] for d in materials+heads+test})!=9:raise ValueError('duplicate scene')
    old=np.asarray(json.loads(Path(__file__).with_name('student-v054.json').read_text())['weights'],np.float32)
    models={'old':(old[:324].reshape(12,27).T,old[324:336],old[336:372].reshape(3,12).T,old[372:375]),'head_only':fit(heads),'joint':fit(materials+heads)}
    # Fixed schedule from previous development work, no tuning on this asset.
    summary=study['metrics'](test,models)
    rows=[]
    for d in test:
        x,y,m=d['x'],d['y'],d['mask'];s=d['meta']['source'];h,w=s['height'],s['width']
        mask=m.reshape(h,w);pad=np.pad(mask,1,mode='edge');n=sum(pad[j:j+h,i:i+w].astype('f4') for j in range(3) for i in range(3));gate=(mask*np.clip((n-4)/5,0,1)).reshape(-1,1)
        preds={'identity':x}
        for name,(u,b,v,c) in models.items():
            raw=np.clip(np.maximum(d['f']@u+b,0)@v+c,-.15,.15)
            preds[name]=np.clip(x+raw*gate,0,1)
            np.testing.assert_array_equal(preds[name][~m],x[~m])
        scores={name:{'geometry':float(np.abs(q[m]-y[m]).mean()),'boundary':float(np.abs(q[m&(gate[:,0]<1)]-y[m&(gate[:,0]<1)]).mean()),'background':float(np.abs(q[~m]-y[~m]).mean())} for name,q in preds.items()}
        rows.append({'view':d['name'],'scores':scores})
        sheet=np.concatenate([q.reshape(h,w,3) for q in (x,preds['old'],preds['head_only'],preds['joint'],y)],axis=1)
        Image.fromarray(np.uint8(np.clip(sheet,0,1)*255+.5)).save(a.output.parent/(d['name']+'-independent-comparison.png'))
    mean={name:{k:float(np.mean([r['scores'][name][k] for r in rows])) for k in ('geometry','boundary','background')} for name in ('identity',*models)}
    report={'development_only':True,'identity_train_count':1,'identity_test_count':1,'parameters':375,'macs_per_pixel':360,'test_asset':'artec-head-independent','ungated_pixel_weighted':summary,'gated_mean_per_view':mean,'views':rows,'preview_order':['input','old','head_only','joint','teacher'],'limitations':'One independent mesh identity; privileged validity taper, full-res CPU model; no runtime or hardware result. No test tuning or released weights.'}
    with a.output.open('x') as f:json.dump(report,f,indent=2,allow_nan=False)
    print(json.dumps({'ungated':summary,'gated':mean},indent=2,allow_nan=False))
if __name__=='__main__':main()
