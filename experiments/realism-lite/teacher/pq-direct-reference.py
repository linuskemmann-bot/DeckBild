"""Independent quantized BT.2020/ST2084 direct-gain reference.
No fitting, no implicit SDR conversion, reject out-of-training-gamut input.
"""
import numpy as np
M=np.array([[1.660491,-.587641,-.072850],[-.124550,1.132900,-.008349],[-.018151,-.100579,1.118730]],dtype='f8')
MI=np.linalg.inv(M)
M1,M2,C1,C2,C3=2610/16384,2523/32,3424/4096,2413/128,2392/128
LUMA=np.array([.2126,.7152,.0722],'f4')
OFFSETS=[(3*y,3*x) if bool(x)!=bool(y) else (y,x) for y in (-1,0,1) for x in (-1,0,1)]
def encode(nits):
    p=np.clip(nits/10000,0,1)**M1
    return ((C1+C2*p)/(1+C3*p))**M2
def decode(code):
    p=np.clip(code,0,1)**(1/M2)
    return 10000*(np.maximum(p-C1,0)/np.maximum(C2-C3*p,1e-6))**(1/M1)
def quantize(rgb):return np.uint32(np.clip(np.rint(encode(rgb*80)*1023),0,1023))
def pack(q,alpha):return (q[...,0]|(q[...,1]<<10)|(q[...,2]<<20)|(alpha.astype('u4')<<30)).astype('<u4')
def unpack(q):return np.stack([q&1023,(q>>10)&1023,(q>>20)&1023],-1)
def render(q,params):
    h,w=q.shape[:2];assert h%4==0 and w%4==0
    n=decode(q.astype('f8')/1023)/80
    rgb=(n@M.T).astype('f4')
    valid=(rgb>=-.00001).all(2)&np.isfinite(rgb).all(2)
    safe=np.where(valid[...,None],np.maximum(rgb,0),0)
    lin=safe/(1+safe.max(2,keepdims=True))
    mapped=np.where(lin<=.0031308,12.92*lin,1.055*np.maximum(lin,0)**(1/2.4)-.055).astype('f4')
    lh,lw=h//4,w//4
    low=mapped.reshape(lh,4,lw,4,3).mean((1,3)).astype('f2').astype('f4')
    low_valid=valid.reshape(lh,4,lw,4).all((1,3))
    lp=np.pad(low,((3,3),(3,3),(0,0)),mode='edge');vp=np.pad(low_valid,3,mode='edge')
    f=np.concatenate([lp[3+y:3+y+lh,3+x:3+x+lw] for y,x in OFFSETS],-1).reshape(-1,27)-.5
    rv=np.logical_and.reduce([vp[3+y:3+y+lh,3+x:3+x+lw] for y,x in OFFSETS])
    W,b,V,c=params
    r=np.clip(np.maximum(f@W+b,0)@V+c,-.12,.12).reshape(lh,lw).astype('f2').astype('f4')
    pad=np.pad(mapped,((1,1),(1,1),(0,0)),mode='edge');vp=np.pad(valid,1,mode='edge')
    edge=np.maximum.reduce([np.max(np.abs(pad[j:j+h,i:i+w]-mapped),-1) for j in range(3) for i in range(3)])
    near=np.logical_and.reduce([vp[j:j+h,i:i+w] for j in range(3) for i in range(3)])
    old=np.where(mapped<=.04045,mapped/12.92,((mapped+.055)/1.055)**2.4)@LUMA
    peak=n.max(2)
    gate=np.clip((.18-edge)/.12,0,1)*np.clip(old/.025,0,1)*np.clip((12.5-peak)/8.5,0,1)*near*(old>=.002)*(peak<12.5)
    yy,xx=np.indices((h,w),dtype='f4');u=(xx+.5)*lw/w-.5;v=(yy+.5)*lh/h-.5
    ix=np.floor(u).astype(int);iy=np.floor(v).astype(int);fx=u-ix;fy=v-iy
    total=np.zeros((h,w),'f4');acc=np.zeros((h,w),'f4')
    for j in range(2):
      for i in range(2):
        qx=np.clip(ix+i,0,lw-1);qy=np.clip(iy+j,0,lh-1)
        wt=(fx if i else 1-fx)*(fy if j else 1-fy)*np.exp(-np.sum((mapped-low[qy,qx])**2,-1)/.0128)*rv[qy,qx]
        total+=wt;acc+=wt*r[qy,qx]
    g=1+np.clip(acc/np.maximum(total,1e-8),-.12,.12)*gate*np.clip(total/.25,0,1)
    g=np.where(total>1e-8,g,1.)
    assert np.max(np.abs(g-1))<=.120001
    out=np.where((g==1)[...,None],q,quantize(n*g[...,None]))
    protected=(gate==0)|(total<=1e-8)
    np.testing.assert_array_equal(out[protected],q[protected])
    return out,protected,n
