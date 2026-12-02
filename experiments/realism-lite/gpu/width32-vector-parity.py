"""Same frozen weights, scalar/vector4 actual Vulkan readback comparison."""
import argparse,json
from pathlib import Path
import numpy as np
def main(root):
    report={}
    for name in ('w32_f2','w32_f4'):
        errors={}
        for stage in ('low','raw','out'):
            a=np.fromfile(root/(name+'-scalar-on-'+stage+'.f16'),'<f2').astype('f4')
            b=np.fromfile(root/(name+'-vector-on-'+stage+'.f16'),'<f2').astype('f4')
            assert a.shape==b.shape and a.size>0 and np.isfinite(a).all() and np.isfinite(b).all()
            errors[stage]=float(np.max(np.abs(a-b)))
            assert errors[stage]<=(0 if stage=='low' else .001),(name,stage,errors)
        for stage in ('low','raw','out'):
            a=(root/(name+'-scalar-off-'+stage+'.f16')).read_bytes()
            b=(root/(name+'-vector-off-'+stage+'.f16')).read_bytes()
            assert a==b
        report[name]={'maximum_difference':errors,'off_exact':True}
    (root/'vector-parity.json').write_text(json.dumps(report,indent=2))
    print('vector_parity_json='+json.dumps(report))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('root',type=Path);main(a.parse_args().root)
