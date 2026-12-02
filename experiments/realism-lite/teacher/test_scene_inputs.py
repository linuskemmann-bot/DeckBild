import unittest
import numpy as np
from scene_inputs import projection,decode_depth,normalize_motion,reproject,features
class Contract(unittest.TestCase):
    def test_perspective_finite_and_infinite(self):
        z=np.array([.1,.5,1,7,90],dtype='f8')
        for far in (100.,None):
            for rev in (False,True):
                p=projection(.1,far,rev);raw=p.a+p.b/z
                actual,ok=decode_depth(raw,p);self.assertTrue(ok.all());np.testing.assert_allclose(actual,z,rtol=1e-5)
                if far is None:self.assertFalse(decode_depth(np.array([0. if rev else 1.]),p)[1][0])
    def test_invalid_depth(self):
        p=projection(.1,100.);z,ok=decode_depth(np.array([np.nan,-.1,1.1,np.inf]),p);self.assertFalse(ok.any());self.assertFalse(z.any())
        for near,far in [(0,1),(1,.5),(np.nan,1)]:
            with self.assertRaises(ValueError):projection(near,far)
    def test_signed_motion_and_jitter(self):
        raw=np.array([[[.25,-.5],[np.nan,0]]],'f4');v,valid=normalize_motion(raw,(-8,4),(.5,.25))
        np.testing.assert_array_equal(v[0,0],[-1.5,-1.75]);self.assertFalse(valid[0,1]);self.assertFalse(v[0,1].any())
    def test_fractional_bilinear_and_depth_rejection(self):
        h,w=4,5
        rgb=np.broadcast_to(np.arange(w,dtype='f4')[None,:,None]/4,(h,w,3)).copy()
        d=np.ones((h,w),'f4');g=np.ones_like(d,'?');m=np.zeros((h,w,2),'f4');m[...,0]=.5
        a,mask=reproject(rgb,d,g,d,g,m,g);self.assertTrue(mask[:,0].all());self.assertFalse(mask[:,-1].any());np.testing.assert_allclose(a[:,0],.125)
        changed=d.copy();changed[:,1]=2
        a,mask=reproject(rgb,changed,g,d,g,m,g);self.assertFalse(mask[:,0].any());self.assertFalse(a[:,0].any())
        a,mask=reproject(rgb,d,g,d,g,m,g,reset=True);self.assertFalse(mask.any());self.assertFalse(a.any())
    def test_invalid_tap_does_not_poison(self):
        h,w=4,5;x=np.ones((h,w,3),'f4');x[:,1]=np.nan;d=np.ones((h,w),'f4');g=np.ones_like(d,'?');m=np.zeros((h,w,2),'f4')
        a,mask=reproject(x,d,g,d,g,m,g);self.assertFalse(mask[:,1].any());self.assertTrue(np.isfinite(a).all());self.assertTrue(mask[:,0].all())
    def test_reset_abi(self):
        h,w=4,5;x=np.ones((h,w,3),'f4')*.5;d=np.ones((h,w),'f4');g=np.ones_like(d,'?');m=np.ones((h,w,2),'f4')
        f,mask=features(x,d,g,m,g,x,d,g,reset=True);self.assertEqual(f.shape,(h,w,11));self.assertFalse(f[...,4:10].any());self.assertFalse(mask.any())
if __name__=='__main__':unittest.main()
