import unittest
import torch
from guarded_finetune import objective
from robust_temporal import Guard
from residual_context_train import Model
class Guarded(unittest.TestCase):
    def test_loss_gradient(self):
        m=Model((1,4));b=Guard(Model((1,4)),.1,False)
        x=torch.full((1,3,16,24),.4);y=x+.02;f=torch.ones(1,11,16,24);f[:,:3]=x;ids=torch.ones(1,16,24,dtype=torch.int32)
        c=('test',(x,y,f,[],[]),ids)
        l=objective(m,b,c,3.);l.backward()
        self.assertTrue(torch.isfinite(l));self.assertGreater(float(m.out.bias.grad.abs().sum()),0)
if __name__=='__main__':unittest.main()
