import unittest
import numpy as np
from sequence_dataset import backward_flow,history_mask,features,warp_indices
class Contract(unittest.TestCase):
    def test_motion_sign(self):
        ids=np.array([[1,6],[1,6]])
        a={'camera_xy_pixels':[2,1],'object_xy_pixels':{'6':[5,1]}}
        b={'camera_xy_pixels':[0,0],'object_xy_pixels':{'6':[0,0]}}
        f=backward_flow(a,b,ids);np.testing.assert_array_equal(f[0],[[2,-1],[-3,0]])
    def test_occlusion(self):
        ids=np.ones((4,5),'i4');ids[:,1]=2
        old=np.ones_like(ids);old[:,2]=2
        d=np.ones_like(ids,'f4');v=np.ones_like(ids,'?');f=np.zeros((*ids.shape,2),'f4');f[...,0]=1
        mask=history_mask(d,v,ids,d,v,old,f)
        self.assertTrue(mask[:,1].all());self.assertFalse(mask[:,-1].any())
        old[:,2]=3;self.assertFalse(history_mask(d,v,ids,d,v,old,f)[:,1].any())
    def test_invalid_history(self):
        rgb=np.ones((4,5,3),'f4');d=np.ones((4,5),'f4');v=np.ones((4,5),'?');f=np.zeros((4,5,2),'f4');h=np.zeros_like(v)
        x=features(rgb,d,rgb,v,f,h,rgb);self.assertEqual(x.shape,(4,5,14));self.assertFalse(x[...,9:13].any())
    def test_fractional_refused(self):
        with self.assertRaises(ValueError):warp_indices(np.full((2,2,2),.2,'f4'))
if __name__=='__main__':unittest.main()
