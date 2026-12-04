import json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from observer_route_schema import empty,canonical
from observer_route_capture import process_poll,log_census
RUN="a"*32
class RouteTests(unittest.TestCase):
    def test_gate_same_mapped_process_and_privacy(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);proc=root/"123";proc.mkdir()
            env=proc/"environ"
            env.write_bytes(b"SteamAppId=292030\0DECKBILD_REALISM_INSPECT=1\0SECRET=never-send\0")
            proxy=root/"dxgi.dll";ffx=root/"amd_fidelityfx_dx12.dll"
            rt=SimpleNamespace(processes=lambda app:[proc],snapshot=lambda ps,app:{123:(proc,42,set(),{"dx12"})},
                owned_proxy=lambda *a:proxy,mapped_pids=lambda samples,paths:{123},
                start_ticks=lambda p:42,matches_app=lambda p,app:True)
            r=process_poll(empty(RUN),rt,"292030",{},root)
            self.assertEqual(r["proxy_gate_exact_polls"],1)
            self.assertEqual(r["ffx_proxy_polls"],1)
            self.assertEqual(r["dx12_proxy_polls"],1)
            self.assertNotIn("never-send",json.dumps(r))
            env.write_bytes(b"SteamGameId=292030\0DECKBILD_REALISM_INSPECT=1\0")
            r=process_poll(r,rt,"292030",{},root)
            self.assertEqual(r["proxy_gate_exact_polls"],1)
            self.assertEqual(r["proxy_inspect_exact_polls"],2)
            self.assertEqual(r["proxy_appid_exact_polls"],1)
            rt.start_ticks=lambda p:43
            r=process_poll(r,rt,"292030",{},root)
            self.assertEqual(r["proxy_env_readable_polls"],2)
            self.assertEqual(r["polls"],3)
            self.assertEqual(canonical(r,RUN),r)
    def test_census_separates_malformed_from_missing(self):
        r=empty(RUN)
        log_census(r,b"private /do/not/export\nDeckBild Realism backend: stage=actual_fsr_before_dispatch bad\n",{"sample_counts":{"actual_fsr_before_dispatch":0},"malformed":1})
        self.assertEqual((r["backend_marker_max"],r["backend_valid_max"],r["malformed_max"]),(1,0,1))
        self.assertNotIn("private",json.dumps(r))
        with self.assertRaises(ValueError):canonical({**r,"path":"/private"})
        with self.assertRaises(ValueError):canonical({**r,"proxy_gate_exact_polls":1})
        with self.assertRaises(ValueError):canonical(r,"b"*32)
if __name__=="__main__":unittest.main()
