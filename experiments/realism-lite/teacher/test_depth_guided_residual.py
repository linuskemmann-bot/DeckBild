import unittest
import torch
from torch.nn import functional as F
from depth_guided_residual import guided_residual,GuidedGuard
class Guided(unittest.TestCase):
    def setUp(self):torch.manual_seed(28190)
    def test_disabled_bit_exact(self):
        for h,w in ((4,8),(5,7),(23,31)):
            low=torch.randn(2,3,h//2,w//2)
            z=torch.rand(2,1,h,w);v=torch.ones_like(z)
            self.assertTrue(torch.equal(guided_residual(low,z,v,0,.03),F.interpolate(low,size=(h,w),mode='bilinear',align_corners=False)))
    def test_foreground_background_no_residual_leak(self):
        low=torch.ones(1,3,2,4);low[:,:,:,2:]=-1
        z=torch.ones(1,1,4,8);z[:,:,:,4:]=2;v=torch.ones_like(z)
        base=guided_residual(low,z,v,0,.03)
        out=guided_residual(low,z,v,1,.03)
        self.assertAlmostEqual(float(base[0,0,1,3]),.5)
        self.assertAlmostEqual(float(base[0,0,1,4]),-.5)
        self.assertTrue(torch.allclose(out[:,:,:,:4],torch.ones_like(out[:,:,:,:4])))
        self.assertTrue(torch.allclose(out[:,:,:,4:],-torch.ones_like(out[:,:,:,4:])))
    def test_odd_extents_flat_guide_exact_geometry(self):
        for h,w in ((5,7),(23,31),(6,9)):
            low=torch.rand(2,3,h//2,w//2)-.5
            z=torch.full((2,1,h,w),.3);v=torch.ones_like(z)
            actual=guided_residual(low,z,v,1,.05)
            expected=F.interpolate(low,size=(h,w),mode='bilinear',align_corners=False)
            self.assertTrue(torch.allclose(actual,expected,atol=2e-6,rtol=0))
    def test_mixed_cells_and_invalid_depth(self):
        low=torch.ones(1,3,2,2)
        z=torch.tensor([[[[.1,1.,.1,1.],[.1,1.,.1,1.],[.1,1.,.1,1.],[.1,1.,.1,1.]]]])
        v=torch.ones_like(z)
        self.assertEqual(float(guided_residual(low,z,v,1,.05).abs().max()),0.)
        z[:,:,0,0]=float('nan');v[:,:,0,0]=0
        out=guided_residual(low,z,v,1,.05)
        self.assertTrue(torch.isfinite(out).all())
        self.assertEqual(float(out[0,0,0,0]),1.)
    def test_bounds_and_guard(self):
        class Model:
            def residual(self,f):return torch.full((f.shape[0],3,f.shape[-2]//2,f.shape[-1]//2),.1)
        x=torch.full((1,3,8,8),.4);x[:,:,0,:]=1
        f=torch.zeros(1,11,8,8);f[:,:3]=x;f[:,3]=.4;f[:,10]=1;f[:,10,:,0]=0
        out=GuidedGuard(Model(),1,.05)(f,x)
        self.assertTrue(torch.equal(out[:,:,0,:],x[:,:,0,:]))
        self.assertTrue(torch.equal(out[:,:,:,0],x[:,:,:,0]))
        self.assertTrue(torch.isfinite(out).all())
        self.assertLessEqual(float((out-x).abs().max()),.100001)
    def test_invalid_configuration(self):
        l=torch.ones(1,3,2,2);z=torch.ones(1,1,4,4)
        for strength,threshold in ((-1,.1),(1,0),(1,float('nan'))):
            with self.assertRaises(ValueError):guided_residual(l,z,z,strength,threshold)
        with self.assertRaises(ValueError):guided_residual(l,z[:,:,:2],z[:,:,:2],1,.1)
if __name__=="__main__":unittest.main()
