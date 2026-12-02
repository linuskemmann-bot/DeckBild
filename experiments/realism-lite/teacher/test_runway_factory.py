import unittest,runpy
from pathlib import Path
import numpy as np
from unittest.mock import patch
F=runpy.run_path(str(Path(__file__).parent/'runway-factory.py'))
class Inputs(unittest.TestCase):
    def test_no_oracle_or_normal(self):
        x=np.ones((3,4,8,3),'f4')*.3;d=np.ones((3,4,8),'f4');v=np.ones_like(d,'?');m=np.zeros((3,4,8,2),'f4');m[1:,...,0]=1
        z={'input':x,'depth':d,'geometry':v,'motion':m}
        a,mask=F['runtime_features'](z);self.assertEqual(a.shape,(3,4,8,11));self.assertFalse(mask[:,:,-1].any());self.assertFalse(a[0,...,4:10].any())
        z['normal']=np.zeros_like(x);z['object_index']=np.ones_like(d);z['target']=np.zeros_like(x)
        b,_=F['runtime_features'](z);np.testing.assert_array_equal(a,b)
    def test_depth_disocclusion(self):
        x=np.ones((3,4,8,3),'f4');d=np.ones((3,4,8),'f4');d[1,:,2]=2;v=np.ones_like(d,'?');m=np.zeros((3,4,8,2),'f4')
        f,mask=F['runtime_features']({'input':x,'depth':d,'geometry':v,'motion':m})
        self.assertFalse(mask[0,:,2].any());self.assertFalse(f[1,:,2,6:10].any())
if __name__=='__main__':unittest.main()
