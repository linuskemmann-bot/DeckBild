"""CPU-only index/edge proof for the tiled residual dispatch.

No hardware or performance claim. The actual shader is separately tested
with the D3D12/FSR fixture, original weights and exact full-frame hashes.
"""
import unittest
from collections import Counter
def check_grid(w,h,d):
    gx=((w+4*d-1)//(4*d))*d
    gy=((h+2*d-1)//(2*d))*d
    visits=Counter()
    for g_y in range(gy):
        for g_x in range(gx):
            ox=g_x//d*4*d+g_x%d
            oy=g_y//d*2*d+g_y%d
            for ty in range(2):
                for tx in range(4):
                    px,py=ox+tx*d,oy+ty*d
                    if px>=w or py>=h:continue
                    visits[(px,py)]+=1
                    for dy in (-1,0,1):
                        for dx in (-1,0,1):
                            at=(ty+dy+1)*6+tx+dx+1
                            assert 0<=at<24
                            assert (ox+(at%6-1)*d,oy+(at//6-1)*d)==(px+dx*d,py+dy*d)
    assert len(visits)==w*h and set(visits.values())=={1}
class Tile(unittest.TestCase):
    def test_channel_mapping(self):
        for lane in range(128):
            for load in range(3):
                q=lane+load*128
                self.assertEqual(q%16,lane%16)
        self.assertEqual(sorted(l+128*j for l in range(128) for j in range(3)),list(range(384)))
    def test_tiny_odd_and_dilation_edges(self):
        for w in range(1,18):
            for h in range(1,12):
                for d in (1,4):check_grid(w,h,d)
    def test_supported_profiles(self):
        for w,h in ((853,533),(747,720),(1067,600)):
            for d in (1,4):check_grid(w//2,h//2,d)
if __name__=="__main__":unittest.main(verbosity=2)
