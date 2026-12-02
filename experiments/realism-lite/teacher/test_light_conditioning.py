import unittest
import torch
from light_conditioning import Conditioned,init_from,Previous
class Contract(unittest.TestCase):
    def test_exact_bypass(self):
        for kind in ('blind','conditioned','gated'):
            m=Conditioned(kind);self.assertEqual(sum(p.numel() for p in m.parameters()),1139)
            x=torch.rand(1,3,16,24);f=torch.rand(1,11,16,24)
            for h in (None,(float('nan'),0),(1.1,0)):
                self.assertTrue(torch.equal(m(f,x,h),x))
    def test_gate_and_fold(self):
        m=Conditioned('gated');torch.nn.init.constant_(m.out.bias,.5)
        x=torch.rand(1,3,16,24);f=torch.rand(1,11,16,24)
        self.assertTrue(torch.equal(m(f,x,(0.,0.)),x))
        self.assertFalse(torch.equal(m(f,x,(1.,0.)),x))
        h=torch.tensor([.7,.3]);w=m.stem.weight;b=m.stem.bias
        a=torch.nn.functional.avg_pool2d(f,2,2)
        actual=m.stem(torch.cat((a,h.view(1,2,1,1).expand(1,2,*a.shape[2:])),1))
        folded=torch.nn.functional.conv2d(a,w[:,:11],b+w[:,11:,0,0]@h)
        torch.testing.assert_close(actual,folded,atol=1e-6,rtol=1e-6)
    def test_prior_equivalent(self):
        p=Previous((1,4));torch.nn.init.constant_(p.out.bias,.1);m=Conditioned('conditioned');init_from(m,p)
        x=torch.rand(1,3,16,24);f=torch.rand(1,11,16,24)
        torch.testing.assert_close(m(f,x,(1.,1.)),p(f,x),atol=1e-6,rtol=1e-6)
if __name__=='__main__':unittest.main()
