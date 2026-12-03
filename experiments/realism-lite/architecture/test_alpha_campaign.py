"""Exercise actual released Lab validators, not a second fabricated schema.
All input is synthetic and no game files, private user report or upload are used.
"""
import json,tempfile,unittest,copy,hashlib
from pathlib import Path
from fixed_report import encode
from analyze_measurement import analyze
from test_fixed_measurement import hardware,fsr
from comparison_lab_adapter import load_report
from alpha_campaign_gate import *
H="a"*64
def make_lab(version="0.4.36",full=False):
    stages={
        "environment":{"status":"passed","reason":"ok","data":{
            "lab_version":version,"bridge_protocol":1,
            "requested_profile":{"app_id":292030,"api":"unknown","scale":"stock","fg":"unknown"},
            "hardware":{"gpu_busy_pct":90.0},
            "native_route":{"state":"mapped_game","api":"dx12","modules":["ffx_loader_dx12","ffx_upscaler_dx12"]},
            "native_abi":{"loader_import":"direct","loader_exports":"complete","dispatch_verified":False,
                "imported_symbols":["ffxDispatch"],"exported_symbols":sorted(("ffxCreateContext","ffxDestroyContext","ffxConfigure","ffxQuery","ffxDispatch"))}}},
        "hardware":{"status":"passed" if full else "blocked","reason":"ok" if full else "game_running","data":hardware() if full else None},
        "fsr":{"status":"passed" if full else "blocked","reason":"ok" if full else "game_running","data":fsr() if full else None},
        "gameplay":{"status":"partial","reason":"gameplay_incomplete","data":{"duration_s":60,"segments":[{"sample_count":3000,"duration_s":60,"mean_frametime_ms":20.0,"fps_from_mean":50.0,"max_ms":25.0,"over_33ms":0,"over_50ms":0,"p95_ms_upper_bin":25.0,"p99_ms_upper_bin":25.0,"hardware":{},"display":{},"adapter_samples":[]}],"segments_total":1,"performance_status":"passed","observation_status":"missing","observation":None}}
    }
    if version=="0.4.37":
        from observer_preflight import empty
        stages["environment"]["data"]["observer_preflight"]=empty()
        stages["gameplay"]["data"]["native_evidence_status"]="not_advertised"
    return {"schema":"deckbild-fixed-measurement-v1","run_id":"a"*32,"started_unix":100,"finished_unix":160,"stages":stages,"runtime_approved":False,"execution":False,"summary":{k:v["status"] for k,v in stages.items()}}
def candidate():
    return {"schema":SCHEMA,"candidate":"alpha-fixture","revision":"a"*40,"model_sha256":H,"package_sha256":"b"*64,"shader_sha256":{"compose":H},"route":"native_scene","extent":[1280,800],"default_off":True,"fg_mode":"off","stable_package_sha256":"c"*64}
class Tests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.m=candidate()
    def context(self,version="0.4.36",full=False):
        f=self.root/"report.json";f.write_bytes(encode(make_lab(version,full)))
        return load_report(f,sha(f),encode,analyze)
    def receipts(self,gates,lab=None):
        rows=[]
        for k in gates:
            f=self.root/(k+".json");f.write_text(json.dumps({"fixture_gate":k}))
            isolated=k in BUILD_GATES
            rows.append({"candidate_sha256":canonical_hash(self.m),"gate":k,"status":"passed",
                "scope":"isolated_candidate" if isolated else "physical_device_preflight",
                "lab_sha256":None if isolated else lab["report_sha256"],"artifact_sha256":sha(f)})
        return rows
    def test_existing_partial_lab_report_keeps_known_and_unknown(self):
        c=self.context()
        self.assertEqual(c["lab_version"],"0.4.36")
        self.assertEqual(c["stages"]["hardware"]["status"],"blocked")
        self.assertEqual(c["analysis"]["performance"]["fps"],50.0)
        self.assertTrue(c["analysis"]["routes"]["ffx"]["exact_file_mapped"])
        self.assertFalse(c["analysis"]["routes"]["ffx"]["runtime_dispatch"])
        self.assertFalse(c["independent_route_verified"])
        self.assertIsNone(c["observer_preflight"])
    def test_current_report_and_completed_hardware_still_not_game_approval(self):
        c=self.context("0.4.37",True)
        self.assertEqual(c["stages"]["fsr"]["status"],"passed")
        self.assertIsNotNone(c["observer_preflight"])
        self.assertFalse(c["physical_game_model_verified"])
    def test_digest_and_canonical_rejection(self):
        c=self.context();f=self.root/"report.json"
        with self.assertRaises(ValueError):load_report(f,"0"*64,encode,analyze)
        f.write_text(json.dumps(json.loads(f.read_text()),indent=2))
        with self.assertRaises(ValueError):load_report(f,sha(f),encode,analyze)
    def test_build_review_separate_from_device_trial(self):
        r=self.receipts(BUILD_GATES)
        self.assertFalse(assess(self.m,r)["build_review_ready"])
        v=assess(self.m,r,artifact_dir=self.root)
        self.assertTrue(v["build_review_ready"]);self.assertFalse(v["device_trial_checklist_complete"])
        self.assertIn("lab_context_missing",v["device_missing"])
    def test_all_receipts_do_not_authorize_installation(self):
        c=self.context();r=self.receipts(BUILD_GATES+COMMON_ROUTE+SCENE_ROUTE+("owner_authorization","rollback_preflight"),c)
        v=assess(self.m,r,c,self.root)
        self.assertTrue(v["device_trial_checklist_complete"]);self.assertFalse(v["runtime_approved"])
        self.assertFalse(v["installation_authorized_by_tool"]);self.assertFalse(v["automatic_release"])
        (self.root/"queue_owner.json").write_text("tampered")
        with self.assertRaises(ValueError):assess(self.m,r,c,self.root)
    def test_wrong_candidate_or_report_and_duplicate_rejected(self):
        c=self.context();r=self.receipts(BUILD_GATES+("actual_route",),c)
        with self.assertRaises(ValueError):assess({**self.m,"extent":[1600,900]},r,c,self.root)
        with self.assertRaises(ValueError):assess(self.m,r,{**c,"report_sha256":"f"*64},self.root)
        with self.assertRaises(ValueError):assess(self.m,r+r[:1],c,self.root)
    def test_presentation_route_explicitly_different(self):
        self.m["route"]="presentation_color";c=self.context()
        v=assess(self.m,self.receipts(BUILD_GATES+COMMON_ROUTE,c),c,self.root)
        self.assertIn("hud_scope_accepted",v["device_missing"])
        self.assertNotIn("aligned_geometry",v["device_missing"])
        self.assertFalse(v["device_trial_checklist_complete"])
    def test_package_identity(self):
        a,b=self.root/"candidate.zip",self.root/"stable.zip"
        a.write_bytes(b"alpha fixture");b.write_bytes(b"stable fixture")
        self.m.update(package_sha256=sha(a),stable_package_sha256=sha(b))
        self.assertTrue(check_packages(self.m,a,b)["stable_package_verified"])
        a.write_bytes(b"changed")
        with self.assertRaises(ValueError):check_packages(self.m,a,b)
if __name__=="__main__":unittest.main()
