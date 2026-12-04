import unittest
from direct_input_schema import canonical,empty
from direct_input_parser import reduce_direct
RUN="a"*32
LINE=b"DeckBild Realism game input: stage=game_ffx_input route=1 sequence=1 render=853x533 target=1280x800 depth_size=853x533 motion_size=853x533 depth_fmt=13 motion_fmt=21 depth_state=4 motion_state=4 dispatch_flags=0 motion_scale=853,-533 jitter=0.25,-0.5 pre_exposure=1 camera_near=0.1 camera_far=null vertical_fov=1 world_scale=1 reset=0 optional_mask=1 execution=0"
class Tests(unittest.TestCase):
    def test_input_without_backend(self):
        r=reduce_direct(b"unrelated private path\n"+LINE+b"\n"+LINE.replace(b"route=1",b"route=3")+b"\n",RUN)
        self.assertEqual(len(r["rows"]),2)
        self.assertEqual(r["rows"][0]["depth_size"],[853,533])
        self.assertEqual(r["rows"][0]["motion_scale"],[853,-533])
        self.assertIsNone(r["rows"][0]["camera_far"])
        self.assertFalse(r["gpu_contents_verified"])
        self.assertNotIn("private",str(r))
        self.assertEqual(canonical(r,RUN),r)
    def test_malformed_and_duplicate(self):
        r=reduce_direct(b"\n".join((LINE,LINE,LINE.replace(b"execution=0",b"execution=1"),LINE.replace(b"depth_size=853x533",b"depth_size=0x533"))),RUN)
        self.assertEqual(len(r["rows"]),1);self.assertEqual(r["malformed"],3)
        with self.assertRaises(ValueError):canonical(r,"b"*32)
        with self.assertRaises(ValueError):canonical({**r,"gpu_contents_verified":True},RUN)
    def test_capacity(self):
        raw=b"\n".join(LINE.replace(b"sequence=1 ",f"sequence={n} ".encode()) for n in range(1,100))
        r=reduce_direct(raw,RUN);self.assertEqual(len(r["rows"]),64);self.assertTrue(r["truncated"])
if __name__=="__main__":unittest.main()
