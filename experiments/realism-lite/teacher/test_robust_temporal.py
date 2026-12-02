import unittest
import torch
from robust_temporal import Guard,risk_loss,Model
class Robust(unittest.TestCase):
    def test_geometry_and_highlight(self):
        m=Model((1,4));torch.nn.init.constant_(m.out.bias,.8)
        f=torch.ones(1,11,16,24);x=torch.full((1,3,16,24),.4);x[:,:,0,:]=1;f[:,10,:,0]=0
        y=Guard(m,.05,True)(f,x)
        self.assertTrue(torch.equal(y[:,:,0,:],x[:,:,0,:]));self.assertTrue(torch.equal(y[:,:,:,0],x[:,:,:,0]))
        self.assertLessEqual(float((y-x).abs().max()),.050001)
    def test_risk(self):
        x=torch.full((1,3,8,8),.4);y=x+.02;f=torch.ones(1,11,8,8);ids=torch.ones(1,8,8,dtype=torch.int32);d=(x,y,f,[],[])
        self.assertGreater(float(risk_loss(x-.03,d,ids)[0]),0)
        self.assertEqual(float(risk_loss(y,d,ids)[0]),0)
if __name__=='__main__':unittest.main()
