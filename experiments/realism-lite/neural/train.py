"""Synthetic SDR teacher/student experiment. No game images or proprietary weights."""
import json
from pathlib import Path
import numpy as np
import torch
from torch import nn


def smooth(a,b,x):
    t=np.clip((x-a)/(b-a),0,1)
    return t*t*(3-2*t)


def samples(count,seed):
    r=np.random.default_rng(seed)
    t=np.arange(-8,9,dtype=np.float32)
    x,y=np.meshgrid(t,t)
    def rnd(lo,hi): return r.uniform(lo,hi,(count,1,1)).astype(np.float32)
    angle=rnd(0,2*np.pi); axis=np.cos(angle)*x+np.sin(angle)*y
    patch=rnd(.03,.94)+rnd(-.012,.012)*x+rnd(-.012,.012)*y
    patch=patch+rnd(-.4,.4)*np.tanh((axis-rnd(-8,8))/rnd(.5,3))
    patch+=rnd(-.2,.2)*np.exp(-((x-rnd(-7,7))**2+(y-rnd(-7,7))**2)/rnd(5,70))
    patch+=rnd(0,.045)*np.sin(x*rnd(.2,2)+y*rnd(.2,2)+rnd(0,6.28))
    patch+=r.normal(0,.008,patch.shape).astype(np.float32)
    patch=np.clip(patch,0,1); center=patch[:,8,8]; near=patch[:,[8,8,5,11],[5,11,8,8]]
    f=np.stack([center,near.mean(1)-center,np.max(np.abs(near-center[:,None]),1),near.max(1)-near.min(1)],1)
    diff=patch-center[:,None,None]
    weights=np.exp(-(x*x+y*y)/50)*np.exp(-(diff/.13)**2)
    surround=(patch*weights).sum((1,2))/weights.sum((1,2))
    mid=smooth(.025,.16,center)*(1-smooth(.72,.98,center))
    target=np.clip(.55*np.clip(center-surround,-.04,.04)*mid+.08*center*(1-center)**2*mid*(1-smooth(.30,.75,surround))-.025*smooth(.60,.96,center)*(1-center),-.03,.03)
    return f.astype(np.float32),target.astype(np.float32)


def main():
    torch.manual_seed(29); torch.set_num_threads(2)
    x,y=samples(24000,11); vx,vy=samples(6000,12)
    scale=np.array([1,4,4,4],np.float32)
    X=torch.from_numpy(x*scale); Y=torch.from_numpy(y[:,None]/.03)
    net=nn.Sequential(nn.Linear(4,8),nn.ReLU(),nn.Linear(8,1))
    opt=torch.optim.Adam(net.parameters(),lr=.004)
    rng=torch.Generator().manual_seed(29)
    for epoch in range(65):
        for idx in torch.randperm(len(X),generator=rng).split(512):
            loss=(net(X[idx])-Y[idx]).square().mean();opt.zero_grad();loss.backward();opt.step()
    with torch.no_grad(): pred=np.clip(net(torch.from_numpy(vx*scale)).numpy().ravel(),-1,1)*.03
    z=vx[:,0]
    mid=smooth(.02,.15,z)*(1-smooth(.72,.98,z))
    classic=np.clip(-vx[:,1],-.035,.035)*.65*(1-smooth(.08,.25,vx[:,2]))*mid+.055*z*(1-z)**2*mid
    gated=pred*smooth(.001,.025,z)*(1-smooth(.96,.999,z))
    result={'seed':29,'train_count':len(y),'test_count':len(vy),'mae':float(np.mean(abs(pred-vy))), 'zero_mae':float(np.mean(abs(vy))), 'p95_error':float(np.quantile(abs(pred-vy),.95)), 'max_error':float(np.max(abs(pred-vy))), 'gated_mae':float(np.mean(abs(gated-vy))), 'classic_like_mae':float(np.mean(abs(classic-vy))), 'layers':[p.detach().tolist() for p in net.parameters()]}
    Path(__file__).with_name('weights-retrained.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))
if __name__=='__main__':main()
