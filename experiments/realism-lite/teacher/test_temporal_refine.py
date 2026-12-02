import unittest
import torch
from temporal_refine import Attenuate
from residual_context_train import Model
class Refine(unittest.TestCase):
    def test_source_history(self):
        m=Model((1,4));torch.nn.init.constant_(m.out.bias,.5)
        x=torch.full((1,3,16,24),.4);f=torch.ones(1,11,16,24);f[:,:3]=x;f[:,6:9]=.1
        a=Attenuate(m,1,0,1)(f,x);b=Attenuate(m,1,6,1)(f,x)
        self.assertLess(float((b-x).abs().mean()),float((a-x).abs().mean()))
        f[:,9]=0
        self.assertTrue(torch.equal(Attenuate(m,1,6,1)(f,x),Attenuate(m,1,0,1)(f,x)))
        self.assertTrue(torch.equal(Attenuate(m,0,6,1)(f,x),x))
if __name__=='__main__':unittest.main()
