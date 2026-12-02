import unittest
from quality_ladder_train import gate,identity_copy,adaptive_loss
import torch
class Policy(unittest.TestCase):
    def row(self,a,b):return {'mae':a,'identity':b,'temporal':0.,'identity_temporal':0.,'materials':{}}
    def test_identity_only_cannot_pass(self):
        self.assertFalse(gate([self.row(0,0)])['passed'])
        self.assertFalse(gate([self.row(0,0),self.row(.02,.02)])['passed'])
        self.assertTrue(gate([self.row(0,0),self.row(.015,.02)])['passed'])
    def test_identity_regression(self):
        self.assertFalse(gate([self.row(.003,0),self.row(.01,.02)])['passed'])
    def test_identity_copy(self):
        x=torch.zeros((2,3,4,4));y=torch.ones_like(x)*.3;f=torch.ones((2,11,4,4));ids=torch.ones((2,4,4),dtype=torch.int32)
        _,d,_=identity_copy(('example',(x,y,f,[],[]),ids));a,b,z,_,_=d
        self.assertTrue(torch.equal(a,b));self.assertTrue(torch.equal(z[:,:3],a));self.assertFalse(z[:,4:10].any())
        self.assertEqual(float(adaptive_loss(a,d,ids[:1],'adaptive')),0.)
if __name__=='__main__':unittest.main()
