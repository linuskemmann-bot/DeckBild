import unittest
import numpy as np
from prepare_tensors import prepare, proxy

class Tests(unittest.TestCase):
    def setUp(self):
        self.a={'rgb':np.full((4,5,3),.2,np.float32),'depth':np.ones((4,5),np.float32),'normal':np.tile(np.array([0,1,0],np.float32),(4,5,1)),'index':np.ones((4,5),np.float32)}
        self.b={k:v.copy() for k,v in self.a.items()};self.b['rgb']*=2
    def run_pair(self): return prepare(self.a,self.b,(4,5))
    def test_proxy(self):
        q=proxy(np.array([-1,0,.01,.75,1,100],np.float32));self.assertTrue(np.all(np.diff(q)>=0));self.assertTrue(np.all((q>=0)&(q<=1)))
    def test_pair(self):
        q=self.run_pair();np.testing.assert_allclose(q['input']+q['residual'],q['target']);self.assertTrue(q['valid'].all())
    def test_depth(self):
        self.b['depth'][0,0]=2
        with self.assertRaises(ValueError):self.run_pair()
    def test_normal(self):
        self.b['normal'][0,0]=[1,0,0]
        with self.assertRaises(ValueError):self.run_pair()
    def test_index(self):
        self.b['index'][0,0]=2
        with self.assertRaises(ValueError):self.run_pair()
    def test_background(self):
        for p in (self.a,self.b):p['depth'][0,0]=np.inf;p['normal'][0,0]=0;p['index'][0,0]=0
        q=self.run_pair();self.assertFalse(q['valid'][0,0]);self.assertEqual(q['depth'][0,0],0)
    def test_identical(self):
        self.b['rgb']=self.a['rgb'].copy()
        with self.assertRaises(ValueError):self.run_pair()
    def test_nonfinite_color(self):
        self.b['rgb'][0,0,0]=np.nan
        with self.assertRaises(ValueError):self.run_pair()
    def test_wrong_shape(self):
        self.b['rgb']=self.b['rgb'][:2]
        with self.assertRaises(ValueError):self.run_pair()
    def test_invalid_mask(self):
        self.b['depth'][0,0]=np.inf
        with self.assertRaises(ValueError):self.run_pair()
if __name__=='__main__':unittest.main()
