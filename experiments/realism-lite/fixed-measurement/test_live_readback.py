import unittest
from live_readback_schema import canonical,empty,summarize
from live_readback_parser import reduce_live
RUN="a"*32
C=[256,256,256,256,4194304,43776,16384,49151,171,0,0,0,0,256,0,0,0,0,0,0,0,0,0,0,0,0,0,256,0,0,0,0,0,0,0,0,0,0,0,0,0,27392,0,0,34048]
LINE=("DeckBild Realism live readback: stage=live_depth_motion run=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa generation=1 render=853x533 depth=853x533 motion=853x533 grid=16x16 scale=853,533 copy_bytes=109184 readback_bytes=114688 counters="+",".join(map(str,C))+" fence_verified=1 reset_verified=1 raw_buffer_exported=0 model_execution=0").encode()
class Tests(unittest.TestCase):
    def test_confirmed_aggregate(self):
        r=reduce_live(b"ordinary private path /do/not/export\n"+LINE+b"\n",RUN)
        self.assertEqual(len(r["rows"]),1)
        s=summarize(r["rows"][0]["counters"])
        self.assertAlmostEqual(s["depth_mean"],.25,places=4)
        self.assertEqual(s["motion_mean_px"],171/32)
        self.assertEqual(s["motion_mean_xy_px"],[107/32,-133/32])
        self.assertNotIn("private",str(r));self.assertEqual(canonical(r,RUN),r)
        self.assertEqual(reduce_live(LINE,"b"*32)["rows"],[])
    def test_fail_closed_and_bounds(self):
        invalid=[LINE.replace(b"fence_verified=1",b"fence_verified=0"),LINE.replace(b"reset_verified=1",b"reset_verified=0"),
                 LINE.replace(b"copy_bytes=109184",b"copy_bytes=0"),LINE.replace(b"model_execution=0",b"model_execution=1"),
                 LINE.replace(b"raw_buffer_exported=0",b"raw_buffer_exported=1"),LINE.replace(b"depth=853x533",b"depth=16x16")]
        r=reduce_live(b"\n".join([LINE,LINE]+invalid),RUN)
        self.assertEqual(len(r["rows"]),1);self.assertEqual(r["malformed"],1+len(invalid))
        with self.assertRaises(ValueError):canonical(r,"b"*32)
        bad=C.copy();bad[4]=0
        with self.assertRaises(ValueError):summarize(bad)
    def test_invalid_is_not_zero(self):
        c=[0]*45;c[0]=256;s=summarize(c)
        self.assertIsNone(s["motion_mean_px"]);self.assertIsNone(s["depth_mean"])
    def test_capacity(self):
        r=reduce_live(b"\n".join(LINE.replace(b"generation=1 ",f"generation={n} ".encode()) for n in range(1,40)),RUN)
        self.assertEqual(len(r["rows"]),32);self.assertTrue(r["truncated"])
if __name__=="__main__":unittest.main()
