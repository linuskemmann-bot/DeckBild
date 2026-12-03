"""Synthetic screenshot fixture; never access a game or personal images."""
import tempfile,unittest,copy,json
from pathlib import Path
from PIL import Image,PngImagePlugin
from alpha_campaign_gate import SCHEMA as CANDIDATE_SCHEMA
from alpha_visual_review import freeze,template,review,capture_name,canonical_hash,sha
def candidate():
    return {"schema":CANDIDATE_SCHEMA,"candidate":"visual-fixture","revision":"a"*40,"model_sha256":"a"*64,"package_sha256":"b"*64,"shader_sha256":{"compose":"a"*64},"route":"native_scene","extent":[128,80],"default_off":True,"fg_mode":"off","stable_package_sha256":"c"*64}
class VisualTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.captures=self.root/"captures";self.captures.mkdir()
        self.m=candidate();self.p=freeze(self.m,"d"*64,["daylight","hud"])
        self.r=template(self.p,self.m);self.r["operator_capture_authorized"]=True
        for row in self.r["rows"]:
            p=self.captures/capture_name(row)
            info=PngImagePlugin.PngInfo();info.add_text("private_fixture","must not propagate")
            Image.new("RGB",(128,80),(60 if row["mode"]=="off" else 70,80,90)).save(p,pnginfo=info)
            row.update(status="complete",sha256=sha(p),settings_sha256=self.p["settings_sha256"],scene_conditions_matched=True,actual_mode_confirmed=True)
    def run_review(self,name="review"):
        return review(self.p,self.m,self.r,self.captures,self.root/name,True)
    def test_complete_ordered_review_and_metadata_stripped(self):
        d=self.run_review()
        self.assertEqual(d["status"],"complete");self.assertEqual(d["capture_count"],8)
        self.assertEqual(d["matched_scene_count"],2);self.assertFalse(d["quantitative_metrics"])
        self.assertFalse(d["pixel_alignment_verified"]);self.assertFalse(d["runtime_approved"])
        self.assertFalse(d["uploaded"]);self.assertTrue((self.root/"review"/"review.html").is_file())
        with Image.open(self.root/"review"/"daylight-1-off.png") as im:
            self.assertNotIn("private_fixture",im.info)
            self.assertEqual(im.getpixel((0,0)),(60,80,90))
    def test_missing_and_unmatched_remain_partial(self):
        self.r["rows"][0].update(status="not_run",sha256=None,settings_sha256=None,scene_conditions_matched=None,actual_mode_confirmed=None)
        self.r["rows"][4]["actual_mode_confirmed"]=False
        d=self.run_review();self.assertEqual(d["status"],"partial")
        self.assertEqual(d["capture_count"],7);self.assertEqual(d["matched_scene_count"],0)
    def test_no_authorization(self):
        with self.assertRaises(ValueError):review(self.p,self.m,self.r,self.captures,self.root/"no",False)
        self.r["operator_capture_authorized"]=False
        with self.assertRaises(ValueError):self.run_review()
    def test_settings_candidate_order_mismatch(self):
        orig=copy.deepcopy(self.r)
        self.r["rows"][0]["settings_sha256"]="f"*64
        with self.assertRaises(ValueError):self.run_review()
        self.r=copy.deepcopy(orig);self.r["rows"].reverse()
        with self.assertRaises(ValueError):self.run_review()
        self.r=orig;self.m["extent"]=[1280,800]
        with self.assertRaises(ValueError):self.run_review()
    def test_tamper_no_published_report(self):
        f=self.captures/capture_name(self.r["rows"][-1]);f.write_bytes(b"tamper")
        with self.assertRaises(ValueError):self.run_review()
        self.assertFalse((self.root/"review").exists())
    def test_wrong_size_or_nonopaque(self):
        row=self.r["rows"][0];f=self.captures/capture_name(row)
        for size,mode,pixel in (((80,128),"RGB",(0,0,0)),((128,80),"RGBA",(1,2,3,100))):
            Image.new(mode,size,pixel).save(f);row["sha256"]=sha(f)
            with self.assertRaises(ValueError):self.run_review()
    def test_duplicate_scene_or_overwrite(self):
        with self.assertRaises(ValueError):freeze(self.m,"a"*64,["hud","hud"])
        self.run_review()
        with self.assertRaises(ValueError):self.run_review()
    def test_central_pipeline_optional_stage(self):
        import numpy as np
        from comparison_run import run,write
        from test_comparison_campaign import fixture
        p,a,b=fixture()
        w=self.root/"workspace";w.mkdir();write(w/"plan.json",p)
        for k,r,x in (("identity",a,.25),("deckbild",b,.5)):
            d=w/k;d.mkdir();f=d/"scene-1.npy";np.save(f,np.full((3,6,8,3),x,"f4"));r["runs"][0]["output_sha256"]=sha(f);write(d/"receipt.json",r)
        alpha=self.root/"alpha";alpha.mkdir();(alpha/"artifacts").mkdir()
        write(alpha/"candidate.json",self.m);write(alpha/"evidence.json",[])
        write(self.root/"plan.json",self.p);write(self.root/"receipt.json",self.r)
        out=self.root/"combined"
        with self.assertRaises(ValueError):run(w,out,alpha=alpha,game_visual=self.root)
        self.assertFalse(out.exists())
        v=run(w,out,alpha=alpha,game_visual=self.root,authorized_visual=True)
        self.assertEqual(v["stages"]["game_visual"]["status"],"complete")
        self.assertFalse(v["stages"]["game_visual"]["quantitative_metrics"])
        self.assertFalse(v["runtime_approved"])
        self.assertFalse(json.loads((out/"alpha-readiness.json").read_text())["device_trial_checklist_complete"])
if __name__=="__main__":unittest.main()
