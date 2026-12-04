import copy,unittest
from device_readiness_gate import evaluate
from direct_input_schema import empty as direct_empty
from live_readback_schema import empty as live_empty
from test_live_readback import C,RUN
def fixture():
    # Entirely synthetic contract test. Not a real device report or upload.
    direct=direct_empty(RUN)
    row={"route":1,"sequence":1,"render":[853,533],"target":[1280,800],"depth_size":[853,533],"motion_size":[853,533],
         "depth_fmt":28,"motion_fmt":18,"depth_state":4,"motion_state":4,"dispatch_flags":0,"motion_scale":[853,533],
         "jitter":[.1,.2],"pre_exposure":1,"camera_near":.1,"camera_far":1000,"vertical_fov":1,"world_scale":0,"reset":False,"optional_mask":0}
    direct["rows"]=[row,{**row,"route":3}]
    live=live_empty(RUN);c=C.copy();c[4]-=1;c[7]+=1
    row={"render":[853,533],"depth":[853,533],"motion":[853,533],"grid":[16,16],"scale":[853,533],"copy_bytes":109184,"readback_bytes":114688,"counters":c,"fence_verified":True,"reset_verified":True,"raw_buffer_exported":False,"model_execution":False}
    live["rows"]=[{**row,"generation":i} for i in range(1,4)]
    def stage(data,status="passed"):return {"status":status,"reason":"ok" if status=="passed" else "observation_backend_missing","data":data}
    timings=[{"output_extent":list(x),"modes":{"bypass":[{"frequency":100,"fsr_ticks":1}],"same-on":[{"frequency":100,"fsr_ticks":1,"model_ticks":2}]}} for x in ((1280,800),(1120,1080),(1600,900))]
    return {"schema":"deckbild-fixed-measurement-v1","run_id":RUN,"execution":False,"runtime_approved":False,"stages":{
      "environment":stage({"lab_version":"0.4.51","requested_profile":{"app_id":292030,"fg":"off","scale":"fsr3"}}),
      "hardware":stage({"complete":True,"software_test":False}),
      "fsr":stage({"physical_device_reported":True,"adapter":[4098,5173,1],"timing":{"cases":timings},
                   "parity":[{"off_vs_bypass_max":0,"same_vs_two_list_max":0} for _ in range(6)]}),
      "gameplay":stage({"duration_s":130,"performance_status":"passed","segments":[{"sample_count":100,"fps_from_mean":40,"mean_frametime_ms":25,"hardware":{"gpu_busy_pct":{"n":10,"mean":70},"vram_total_mib":{"mean":1024},"gtt_used_mib":{"mean":2048}}}],"observer_route_status":"reported","observer_route_evidence":{"run_id":RUN,"dx12_proxy_polls":1,"proxy_gate_exact_polls":1},"direct_input_status":"reported","direct_input_evidence":direct,"live_readback_status":"reported","live_readback_evidence":live},"partial")}}
class Test(unittest.TestCase):
    def test_complete_even_if_legacy_missing(self):
        r=evaluate(fixture());self.assertTrue(r["report_ready"],r);self.assertEqual(r["live_readbacks"],3)
    def test_metadata_only_fails(self):
        d=fixture();g=d["stages"]["gameplay"]["data"];g.pop("live_readback_evidence");g["live_readback_status"]="empty"
        r=evaluate(d);self.assertFalse(r["report_ready"]);self.assertFalse(r["checks"]["completed_same_run_gpu_readbacks"]);self.assertTrue(r["checks"]["direct_game_and_provider_resources"])
    def test_foreign_run_fails(self):
        d=fixture();d["stages"]["gameplay"]["data"]["live_readback_evidence"]["run_id"]="b"*32;self.assertFalse(evaluate(d)["report_ready"])
    def test_invalid_fence_and_wrong_scale_fail(self):
        for k,v in (("fence_verified",False),("scale",[1,1])):
            d=fixture();d["stages"]["gameplay"]["data"]["live_readback_evidence"]["rows"][0][k]=v
            self.assertFalse(evaluate(d)["report_ready"])
    def test_synthetic_adapter_not_admitted(self):
        d=fixture();d["stages"]["fsr"]["data"]["physical_device_reported"]=False;self.assertFalse(evaluate(d)["report_ready"])
if __name__=="__main__":unittest.main()
