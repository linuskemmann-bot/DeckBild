"""Independent-seed evaluation of the published 0.4.0 synthetic teacher.
Usage: python evaluate.py (next to train.py and weights.json, or pass directory).
"""
import importlib.util, json, sys
from pathlib import Path
import numpy as np

root=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).parent
spec=importlib.util.spec_from_file_location('train',root/'train.py')
train=importlib.util.module_from_spec(spec); spec.loader.exec_module(train)
w,b,v,c=[np.array(p,dtype=np.float32) for p in json.loads((root/'weights.json').read_text())['layers']]
smooth=train.smooth

def neural(f):
    z=f[:,0]; h=np.maximum(0,(f*np.array([1,4,4,4],np.float32))@w.T+b)
    delta=np.clip((h@v.T+c).ravel(),-1,1)*.03
    return delta*smooth(.001,.025,z)*(1-smooth(.96,.999,z))

def classic(f):
    z=f[:,0]; mid=smooth(.02,.15,z)*(1-smooth(.72,.98,z))
    return np.clip(-f[:,1],-.035,.035)*.65*(1-smooth(.08,.25,f[:,2]))*mid+.055*z*(1-z)**2*mid

def final_delta(delta,z):
    return np.clip(z+delta,np.maximum(0,z*.85),np.minimum(1,z*1.15))-z

def metrics(p,y):
    e=abs(p-y)
    return {'mae':float(e.mean()),'p95':float(np.quantile(e,.95)),'max':float(e.max())}

report={}
for seed in [101,202,303]:
    f,y=train.samples(6000,seed); z=f[:,0]; target=final_delta(y,z)
    report[str(seed)]={k:metrics(final_delta(p,z),target) for k,p in [('off',np.zeros_like(y)),('classic_like',classic(f)),('neural',neural(f))]}
    report[str(seed)]['neural_win_fraction']=float(np.mean(abs(final_delta(neural(f),z)-target)<abs(final_delta(classic(f),z)-target)))
z=np.linspace(0,1,1001,dtype=np.float32); f=np.stack([z,z*0,z*0,z*0],axis=1)
report['flat_field']={k:{'min_delta':float(p.min()),'max_delta':float(p.max())} for k,p in [('classic_like',final_delta(classic(f),z)),('neural',final_delta(neural(f),z))]}
print(json.dumps(report,indent=2))
