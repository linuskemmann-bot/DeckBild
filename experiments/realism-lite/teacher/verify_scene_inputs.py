"""Prove the general input path reproduces the previously trained 11-channel
ABI on the exact frozen integer-motion corpus, without retraining."""
import argparse,json,runpy
from pathlib import Path
import numpy as np
from sequence_dataset import validate,sha
from scene_inputs import features
F=runpy.run_path(str(Path(__file__).parent/'runway-factory.py'))
def compare(root):
    m=validate(root);rows=[]
    for c in m['clips']:
        with np.load(root/c['file'],allow_pickle=False) as z:
            old,history=F['runtime_features'](z)
            x,d,g,v=z['input'],z['depth'],z['geometry'],z['motion']
            for i in range(len(x)):
                j=max(0,i-1);new,mask=features(x[i],d[i],g[i],v[i],g[i],x[j],d[j],g[j],reset=i==0)
                np.testing.assert_array_equal(new,old[i])
                if i:np.testing.assert_array_equal(mask,history[i-1])
            rows.append({'clip':c['clip_id'],'frames':len(x),'exact':True})
    print('scene_input_compatibility_json='+json.dumps({'dataset_sha256':sha(root/'dataset.json'),'clips':rows,'runtime_approved':False}))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('dataset',type=Path);compare(a.parse_args().dataset)
