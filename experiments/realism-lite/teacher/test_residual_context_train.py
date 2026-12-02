import unittest
import torch
from residual_context_train import Model,target_coefficients,objective
class Context(unittest.TestCase):
    def test_equal_abi(self):
        for d in ((1,1),(1,4),(2,8)):
            m=Model(d);self.assertEqual(sum(v.numel() for v in m.parameters()),1107)
            x=torch.rand(1,3,24,32);f=torch.rand(1,11,24,32)
            self.assertTrue(torch.equal(m(f,x),x))
    def test_target_fit(self):
        x=torch.full((1,3,16,24),.4);y=x+.02;f=torch.zeros(1,11,16,24)
        c=target_coefficients((x,y,f,[],[]))
        self.assertEqual(tuple(c.shape),(1,3,8,12));torch.testing.assert_close(c,torch.full_like(c,.02),atol=1e-6,rtol=0)
        self.assertFalse(target_coefficients((x,x,f,[],[])).any())
    def test_gradient(self):
        m=Model((1,4));x=torch.full((1,3,16,24),.4);y=x+.02;f=torch.ones(1,11,16,24);d=(x,y,f,[],[]);ids=torch.ones(1,16,24,dtype=torch.int32)
        l=objective(m,d,ids,target_coefficients(d),'direct');l.backward();self.assertGreater(float(m.out.bias.grad.abs().sum()),0)
if __name__=='__main__':unittest.main()
