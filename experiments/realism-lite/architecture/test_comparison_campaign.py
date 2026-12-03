import json,tempfile,unittest,copy
from pathlib import Path
import numpy as np
from comparison_campaign import *
from comparison_review import evaluate
def fixture():
    h="a"*64
    p={"schema":SCHEMA,"lane":"temporal_proxy_fp32","stage":"pre_ui","cases":[{"id":"scene-1","family":"scene","split":"holdout","input_sha256":h,"render_extent":[8,6],"output_extent":[8,6],"frames":3,"reset_indices":[0,2],"warmup_frames":1,"settings_sha256":h}]}
    def provider(kind):
        return {"schema":SCHEMA,"plan_sha256":canonical_hash(p),"provider":{"kind":kind,"name":kind,"version":"test","binary_sha256":h,"model_sha256":None,"hardware":"fixture CPU","driver":"none","precision":"FP32","license_basis":"original fixture","route":"fixture only","input_features":["color"]},"runs":[{"id":"scene-1","input_sha256":h,"settings_sha256":h,"output_sha256":h,"output_extent":[8,6],"frames":3,"reset_indices":[0,2],"aligned":True,"status":"complete"}]}
    return p,provider("identity"),provider("deckbild")
class Tests(unittest.TestCase):
    def test_plan_and_pair(self):
        p,a,b=fixture();v=pair(p,a,b)
        self.assertEqual(v["matched_cases"],["scene-1"])
        self.assertFalse(v["runtime_approved"])
        self.assertFalse(v["performance_comparison"])
    def test_reset_extent_input_hash_and_plan_mismatch(self):
        for k,v in (("reset_indices",[0]),("output_extent",[9,6]),("input_sha256","b"*64),("frames",2),("aligned",False)):
            p,a,b=fixture();b["runs"][0][k]=v
            with self.subTest(k=k),self.assertRaises(ValueError):pair(p,a,b)
        p,a,b=fixture();p["lane"]="temporal_scene_linear_fp32"
        with self.assertRaises(ValueError):pair(p,a,b)
    def test_holdout_family_leak_and_static_no_sequence(self):
        p,a,b=fixture();p["cases"].append({**p["cases"][0],"id":"scene-2","split":"development"})
        with self.assertRaises(ValueError):plan(p)
        p,a,b=fixture();p["lane"]="static_srgb8"
        with self.assertRaises(ValueError):plan(p)
    def test_reference_provenance_and_unsupported(self):
        p,a,b=fixture();b["provider"]["kind"]="community_port"
        self.assertEqual(pair(p,a,b)["providers"][1]["kind"],"community_port")
        b["runs"][0].update(status="unsupported",aligned=False,output_sha256=None)
        self.assertEqual(pair(p,a,b)["missing_cases"],["scene-1"])
        b["runs"][0]["output_sha256"]="a"*64
        with self.assertRaises(ValueError):pair(p,a,b)
    def test_performance_scope_device_gate(self):
        p,a,b=fixture()
        def t(r):return {"plan_sha256":canonical_hash(p),"provider_sha256":canonical_hash(r["provider"]),"scope":"correction_gpu","device_sha256":"a"*64,"protocol_sha256":"b"*64,"settings_sha256":"c"*64,"warmup":5,"repetitions":20,"samples_ms":list(range(1,21))}
        ta,tb=t(a),t(b);v=performance(p,a,b,ta,tb)
        self.assertTrue(v["comparable"]);self.assertEqual(v["a"]["median_ms"],10.5);self.assertEqual(v["a"]["p95_ms"],19)
        for k,v in (("device_sha256","d"*64),("scope","end_to_end_game"),("warmup",4),("protocol_sha256","d"*64)):
            self.assertFalse(performance(p,a,b,ta,{**tb,k:v})["comparable"])
        b["provider"]["hardware"]="another device"
        self.assertFalse(performance(p,a,b,ta,t(b))["comparable"])
    def test_local_visual_review_and_tamper(self):
        p,a,b=fixture()
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);roots=[root/"a",root/"b"]
            for r,d,x in zip((a,b),roots,(.25,.5)):
                d.mkdir();f=d/"scene-1.npy";np.save(f,np.full((3,6,8,3),x,"f4"));r["runs"][0]["output_sha256"]=sha(f)
            out=root/"review";v=evaluate(p,roots,[a,b],out)
            self.assertEqual(len(v["rows"][0]["frames"]),2)
            self.assertAlmostEqual(v["rows"][0]["frames"][0]["metrics"][0]["vs_identity"]["rgb_mae"],.25)
            self.assertFalse(v["temporal_reprojection_measured"])
            self.assertTrue((out/"review.html").is_file());self.assertEqual(len(list(out.glob("*.png"))),4)
            np.save(roots[1]/"scene-1.npy",np.zeros((3,6,8,3),"f4"))
            with self.assertRaises(ValueError):evaluate(p,roots,[a,b],root/"tampered")
if __name__=="__main__":unittest.main()
