"""Fixed training schedule, external PBR textures kept test-only."""
import argparse,json,runpy
from pathlib import Path
import numpy as np
from PIL import Image
study=runpy.run_path(str(Path(__file__).with_name('mixed-appearance-study.py')))
class Tree:
    def __init__(self,root):self.root=root
    def read(self,name):return (self.root/name).read_bytes()
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('materials',type=Path);p.add_argument('heads',type=Path);p.add_argument('test',type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args()
    load=study['load'];fit=study['fit']
    m=[load(Tree(a.materials),f'material-{i}','material') for i in (11,22)]
    h=[load(Tree(a.heads),f'view-{i}','head') for i in range(3)]
    test=[load(Tree(a.test),f'pbr-{i}','material') for i in (66,77)]
    if not all(d['meta']['split']=='train' for d in m+h) or not all(d['meta']['split']=='test' and d['meta']['asset_id'].startswith('pbr-') for d in test):raise ValueError('split violation')
    if len({d['meta']['source']['scene_sha256'] for d in m+h+test})!=7:raise ValueError('duplicate scene')
    old=np.asarray(json.loads(Path(__file__).with_name('student-v054.json').read_text())['weights'],np.float32)
    models={'old':(old[:324].reshape(12,27).T,old[324:336],old[336:372].reshape(3,12).T,old[372:375]),'material_only':fit(m),'joint':fit(m+h)}
    metrics=study['metrics'](test,models)
    for d in test:
        x,y=d['x'],d['y'];src=d['meta']['source'];hh,ww=src['height'],src['width']
        preds=[x]
        for w,b,v,c in models.values():preds.append(np.clip(x+np.clip(np.maximum(d['f']@w+b,0)@v+c,-.15,.15),0,1))
        preds.append(y)
        sheet=np.concatenate([q.reshape(hh,ww,3) for q in preds],axis=1)
        Image.fromarray(np.uint8(np.clip(sheet,0,1)*255+.5)).save(a.output.parent/(d['name']+'-comparison.png'))
    report={'development_only':True,'parameters':375,'macs_per_pixel':360,'external_textures':['denim_fabric','fabric_leather_01','metal_plate'],'test_only':True,'ungated_metrics':metrics,'preview_order':['input','old','material_only','joint','teacher'],'limitations':'Two generated scenes with three external texture assets; synthetic geometry and skin proxy; full-resolution CPU, no runtime weights or hardware result.'}
    with a.output.open('x') as f:json.dump(report,f,indent=2,allow_nan=False)
    print(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':main()
