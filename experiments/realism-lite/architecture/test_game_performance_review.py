"""Synthetic fixtures through exact released Lab canonical validators."""
import unittest,tempfile,copy,json
from pathlib import Path
from fixed_report import encode
from comparison_campaign import sha
from test_alpha_campaign import make_lab,candidate
from game_performance_review import freeze,template,evaluate
class Tests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.m=candidate()
        self.p=freeze(self.m,"d"*64,"e"*64,"daylight",60)
        self.r=template(self.p,self.m)
        for i,ms in enumerate((20,21,23,22),1):
            self.replace_report(i,ms)
            self.r["rows"][i-1].update(status="complete",settings_sha256=self.p["settings_sha256"],device_sha256=self.p["device_sha256"],actual_mode_confirmed=True,fg_off_confirmed=True,scene_conditions_matched=True,frame_source="native_confirmed")
    def replace_report(self,i,ms=20,mutate=None):
        d=make_lab("0.4.37")
        d.update(run_id=f"{i:032x}",started_unix=100+i*70,finished_unix=160+i*70)
        g=d["stages"]["gameplay"]["data"];s=g["segments"][0]
        s.update(sample_count=round(60000/ms),mean_frametime_ms=ms,fps_from_mean=1000/ms,over_33ms=10,over_50ms=4,max_ms=60,p95_ms_upper_bin=25.,p99_ms_upper_bin=33.)
        s["hardware"]={"gpu_busy_pct":{"n":60,"min":80.0,"mean":90.0,"max":100.0}}
        if mutate:mutate(d)
        f=self.root/(str(i)+".json");f.write_bytes(encode(d));self.r["rows"][i-1]["report_sha256"]=sha(f)
    def assess(self):return evaluate(self.p,self.m,self.r,self.root,encode)
    def test_equal_weight_counterordered_difference(self):
        v=self.assess();self.assertEqual(v["status"],"complete")
        self.assertAlmostEqual(v["comparison"]["on_minus_off_mean_ms"],1.)
        self.assertAlmostEqual(v["comparison"]["off_repeat_delta_ms"],2.)
        self.assertAlmostEqual(v["comparison"]["on_repeat_delta_ms"],2.)
        self.assertEqual(v["rows"][0]["stats"]["segment_quantile_upper_bins_ms"][0]["p95"],25.)
        self.assertFalse(v["pooled_percentile_computed"])
        self.assertFalse(v["model_gpu_cost_measured"]);self.assertFalse(v["runtime_approved"])
        self.assertFalse(v["independent_native_frame_identity_verified"])
        self.assertEqual(v["rows"][0]["stats"]["hardware"]["gpu_busy_pct"]["mean"],90.)
    def test_unknown_native_or_actual_mode_never_numeric_comparison(self):
        for k,v in (("frame_source","unknown"),("actual_mode_confirmed",False),("fg_off_confirmed",False),("scene_conditions_matched",False)):
            original=copy.deepcopy(self.r);self.r["rows"][1][k]=v
            self.assertEqual(self.assess()["status"],"partial")
            self.assertIsNone(self.assess()["comparison"])
            self.r=original
    def test_missing_and_duration_coverage(self):
        original=copy.deepcopy(self.r)
        self.r["rows"][3]=template(self.p,self.m)["rows"][3]
        self.assertIsNone(self.assess()["comparison"]);self.r=original
        self.replace_report(2,mutate=lambda d:d["stages"]["gameplay"]["data"].update(duration_s=120))
        self.assertEqual(self.assess()["rows"][1]["reason"],"duration_mismatch")
        self.replace_report(2,mutate=lambda d:d["stages"]["gameplay"]["data"]["segments"][0].update(sample_count=10))
        self.assertEqual(self.assess()["rows"][1]["reason"],"timing_coverage_mismatch")
    def test_profile_mismatch_and_reported_fg(self):
        self.replace_report(2,mutate=lambda d:d["stages"]["environment"]["data"]["requested_profile"].update(scale="fsr3"))
        self.assertEqual(self.assess()["comparison_reason"],"lab_version_or_profile_mismatch")
        for i in range(1,5):self.replace_report(i,mutate=lambda d:d["stages"]["environment"]["data"]["requested_profile"].update(fg="on"))
        self.assertEqual(self.assess()["comparison_reason"],"reported_fg_not_off")
    def test_tamper_and_wrong_configuration(self):
        orig=copy.deepcopy(self.r)
        self.r["rows"][1]["device_sha256"]="f"*64
        with self.assertRaises(ValueError):self.assess()
        self.r=orig
        (self.root/"4.json").write_bytes(b"tamper")
        with self.assertRaises(ValueError):self.assess()
    def test_duplicate_run_and_order(self):
        self.replace_report(3,mutate=lambda d:d.update(run_id="00000000000000000000000000000002"))
        with self.assertRaises(ValueError):self.assess()
    def test_central_pipeline(self):
        import numpy as np
        from comparison_run import run,write
        from test_comparison_campaign import fixture
        p,a,b=fixture();w=self.root/"workspace";w.mkdir();write(w/"plan.json",p)
        for k,r,x in (("identity",a,.25),("deckbild",b,.5)):
            d=w/k;d.mkdir();f=d/"scene-1.npy";np.save(f,np.full((3,6,8,3),x,"f4"));r["runs"][0]["output_sha256"]=sha(f);write(d/"receipt.json",r)
        alpha=self.root/"alpha";alpha.mkdir();(alpha/"artifacts").mkdir()
        write(alpha/"candidate.json",self.m);write(alpha/"evidence.json",[])
        g=self.root/"game-performance";g.mkdir();(g/"reports").mkdir()
        for i in range(1,5):(self.root/(str(i)+".json")).rename(g/"reports"/(str(i)+".json"))
        write(g/"plan.json",self.p);write(g/"receipt.json",self.r)
        out=self.root/"combined";v=run(w,out,alpha=alpha,game_performance=g)
        self.assertEqual(v["stages"]["game_performance"]["status"],"complete")
        self.assertFalse(v["runtime_approved"])
        self.assertFalse(json.loads((out/"alpha-readiness.json").read_text())["device_trial_checklist_complete"])
if __name__=="__main__":unittest.main()
