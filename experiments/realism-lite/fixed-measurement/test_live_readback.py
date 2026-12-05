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
    def test_native_plane_transport_and_budget(self):
        # Expected values from native format WARP fixture, with no raw pixels.
        counters=[256,256,256,256,8388480,43776,49151,49151,171,0,0,0,0,128,0,0,0,0,0,0,0,128,0,0,0,0,0,256,0,0,0,0,0,0,0,0,0,0,0,0,0,27392,0,0,34048]
        row=LINE.replace(b"copy_bytes=109184",b"copy_bytes=1873188").replace(b"readback_bytes=114688",b"readback_bytes=1967616").replace(("counters="+",".join(map(str,C))).encode(),("counters="+",".join(map(str,counters))).encode())+b" native_depth_format=19 depth_row_pitch=3584"
        r=reduce_live(row,RUN);self.assertEqual(r["malformed"],0);self.assertEqual(len(r["rows"]),1)
        s=summarize(r["rows"][0]["counters"]);self.assertAlmostEqual(s["depth_min"],.25,places=4);self.assertAlmostEqual(s["depth_max"],.75,places=4)
        self.assertAlmostEqual(s["depth_mean"],.5,places=4)
        for bad in (row.replace(b"native_depth_format=19",b"native_depth_format=41"),row.replace(b"depth_row_pitch=3584",b"depth_row_pitch=3412"),row.replace(b"depth_row_pitch=3584",b"depth_row_pitch=65536"),row.replace(b" native_depth_format=19",b""),row+b" raw_stencil=1",row.replace(b"copy_bytes=1873188",b"copy_bytes=1873187")):
            q=reduce_live(bad,RUN);self.assertEqual(q["rows"],[]);self.assertEqual(q["malformed"],1)
    def test_admission_without_samples(self):
        a=b"DeckBild Realism live admission: stage=live_readback_admission revision=2 sequence=1 run=none code=1 mask=0 phase=0"
        b=a.replace(b"sequence=1 run=none code=1 mask=0",b"sequence=2 run="+RUN.encode()+b" code=17 mask=123")
        c=b.replace(b"sequence=2",b"sequence=3").replace(b"code=17 mask=123 phase=0",b"code=23 mask=507 phase=1")
        r=reduce_live(a+b"\n"+b+b"\n"+c,RUN)
        self.assertEqual(r["rows"],[]);self.assertEqual(r["malformed"],0)
        self.assertEqual([x["code"] for x in r["admission"]],[1,17,23])
        self.assertEqual([x["lease_bound"] for x in r["admission"]],[False,True,True])
        self.assertEqual(reduce_live(b,"b"*32)["rows"],[])
        for bad in (a+b" path=secret",a.replace(b"code=1",b"code=17"),c.replace(b"mask=507",b"mask=0"),a.replace(b"sequence=1",b"sequence=65")):
            q=reduce_live(bad,RUN);self.assertEqual(q["malformed"],1);self.assertNotIn("admission",q)
    def test_capacity(self):
        r=reduce_live(b"\n".join(LINE.replace(b"generation=1 ",f"generation={n} ".encode()) for n in range(1,40)),RUN)
        self.assertEqual(len(r["rows"]),32);self.assertTrue(r["truncated"])
if __name__=="__main__":unittest.main()
