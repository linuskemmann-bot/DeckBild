"""Actual packaged DeckBild transaction through the new local fixed-session bridge."""
import sys,unittest,asyncio,json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
# Reuse the exact successful disposable packaged profile fixture, including real DLL.
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"optiscaler-input"))
from test_observation_package import Observation,main,A,B,L,S
sys.modules.pop('game_observation',None)  # Fixture imports legacy parser; test packaged v2 parser.
from measurement_bridge import SessionBridge
D="DeckBild Realism context: stage=fsr_context_details feature_frame=12 provider=3.1.6 context_flags=8 dispatch_flags=0 camera_finite=1 camera=100,0.1,1,1 color_shape=1,1,1,3 depth_shape=1,1,1,3 motion_shape=1,1,1,3 output_shape=1,1,1,3 output_scaling=0 custom_exposure=0 sharpening=0 overlay_possible=0 execution=0"
RUN="a"*32
class FixedBridgeTests(Observation):
    def setUp(self):
        super().setUp()
        self.running=False;self.settings=self.home/"DeckBild";self.settings.mkdir()
        self.bridge=SessionBridge(self.plugin,self.settings,SimpleNamespace(processes=lambda app:[1] if self.running else []))
        # Older disposable fixtures intentionally mock the mutation lookup;
        # use its fixture result for observer tests unless explicitly testing
        # the actual Steam locator below.
        observer=patch.object(self.plugin,"_observer_game",side_effect=lambda app:self.plugin._game(app))
        observer.start();self.addCleanup(observer.stop)
    def call(self,op,**kw):return self.bridge.invoke(dict(schema=1,run=RUN,op=op,**kw))
    def test_measurement_lease_borrowed_profile(self):
        from live_measurement_lease import NAME,PAT
        p=self.activate("fsr3",self.original);before=self.plugin._read(self.appid)
        self.call("prepare",before=p["launch"],consent=True)
        self.call("confirm",options=p["launch"])
        marker=self.target/NAME;self.assertFalse(marker.exists())
        self.call("arm",options=p["launch"]);self.assertEqual(PAT.fullmatch(marker.read_bytes())[1],RUN.encode())
        self.running=True;self.call("probe")
        self.call("live_readback_snapshot");self.assertFalse(marker.exists())
        self.assertEqual(self.call("release")["phase"],"released")
        self.assertEqual(self.plugin._read(self.appid),before);self.assertTrue(self.running)
    def test_reconcile_manually_reapplied_profile(self):
        old=self.apply("fsr3","off",self.original)
        p=self.call("prepare",before=old,consent=True)
        self.call("confirm",options=p["launch"]);self.call("arm",options=p["launch"])
        self.assertEqual(self.call("release")["phase"],"restore_pending")
        # Same workflow as the reported device: deliberately replace the
        # temporary observer by the user's normal FSR3/off managed profile.
        reset=self.plugin._reset(self.appid,p["launch"])
        self.plugin._finish(self.appid,reset["restore_to"])
        new=self.apply("fsr3","off",reset["restore_to"])
        saved=self.bridge.state();profile=self.plugin._read(self.appid)
        files={f.name:f.read_bytes() for f in self.target.iterdir() if f.is_file()}
        self.running=True
        with self.assertRaisesRegex(ValueError,"game_running"):self.call("restore_plan",options=new)
        self.running=False
        with self.assertRaisesRegex(ValueError,"profile_changed"):self.call("restore_plan",options="external edit")
        self.assertEqual(self.bridge.state(),saved)
        with patch.object(self.plugin,"_apply",side_effect=AssertionError("must not mutate")),patch.object(self.plugin,"_reset",side_effect=AssertionError("must not mutate")):
            result=self.call("restore_plan",options=new)
        self.assertEqual(result,{"phase":"released","recovery":"verified_current_profile_preserved"})
        self.assertFalse(self.bridge.active())
        self.assertEqual(json.loads((self.settings/"superseded-measurements"/(RUN+".json")).read_text()),saved)
        self.assertEqual(self.plugin._read(self.appid),profile)
        self.assertEqual({f.name:f.read_bytes() for f in self.target.iterdir() if f.is_file()},files)
        self.assertEqual(self.call("prepare",before=None,consent=True)["phase"],"needs_options")
    def test_legacy_observer_launch_only_roundtrip(self):
        from measurement_bridge import has_submit_gate,legacy_measurement_launch
        from live_measurement_lease import NAME
        self.activate("fsr3",self.original)
        old=self.plugin._read(self.appid)
        old["launch"]=old["launch"].replace("DECKBILD_REALISM_SUBMIT_OBSERVE=1 ","")
        # Simulate the exact persisted pre-fix profile, not a change to the DLL.
        self.profile.write_text(json.dumps(old))
        before=self.plugin._read(self.appid);old_launch=before["launch"]
        original_files={f.name:f.read_bytes() for f in self.target.iterdir() if f.is_file()}
        with patch.object(self.plugin,"_apply",side_effect=AssertionError("launch-only must not patch")),patch.object(self.plugin,"_reset",side_effect=AssertionError("launch-only must not reset")),patch.object(self.plugin,"_finish",side_effect=AssertionError("launch-only must not modify profile")):
            p=self.call("prepare",before=old_launch,consent=True);launch=p["launch"]
            self.assertTrue(has_submit_gate(launch))
            self.assertEqual(self.call("prepare",before=old_launch,consent=True)["launch"],launch)
            self.assertEqual(self.call("prepare",before=launch,consent=True)["launch"],launch)
            self.call("confirm",options=launch);self.call("arm",options=launch)
            self.assertTrue((self.target/NAME).exists())
            self.running=True
            self.call("probe")
            self.assertEqual(self.call("release")["phase"],"restore_pending")
            self.assertFalse((self.target/NAME).exists())
            with self.assertRaisesRegex(ValueError,"game_running"):self.call("restore_plan",options=launch)
            self.running=False
            with self.assertRaisesRegex(ValueError,"profile_changed"):self.call("restore_plan",options="external edit")
            self.assertEqual(self.call("restore_plan",options=launch)["launch"],old_launch)
            self.assertEqual(self.call("restore_plan",options=old_launch)["launch"],old_launch)
            self.call("restore_confirm",options=old_launch)
        self.assertFalse(self.bridge.active())
        self.assertEqual(self.plugin._read(self.appid),before)
        self.assertEqual({f.name:f.read_bytes() for f in self.target.iterdir() if f.is_file()},original_files)
        self.assertIsNone(legacy_measurement_launch(old_launch+" DECKBILD_REALISM_SUBMIT_OBSERVE=0"))
        print("PASS exact legacy observer launch-only transaction, no game file or profile writes")
    def test_exact_production_launch_contract(self):
        from measurement_bridge import has_submit_gate
        from live_measurement_lease import NAME,PAT
        old=self.apply("fsr3","off",self.original)
        self.assertNotIn("DECKBILD_REALISM_SUBMIT_OBSERVE",old)
        p=self.call("prepare",before=old,consent=True);launch=p["launch"]
        self.assertTrue(has_submit_gate(launch))
        self.assertEqual(launch.count("DECKBILD_REALISM_SUBMIT_OBSERVE=1"),1)
        self.call("confirm",options=launch)
        self.call("arm",options=launch)
        self.assertEqual(PAT.fullmatch((self.target/NAME).read_bytes())[1],RUN.encode())
        self.assertEqual(self.call("release")["phase"],"restore_pending")
        self.assertFalse((self.target/NAME).exists())
        self.assertEqual(self.call("restore_plan",options=launch)["launch"],old)
        self.call("restore_confirm",options=old)
        self.assertFalse(self.bridge.active())
        self.assertEqual(self.plugin._read(self.appid)["launch"],old)
        self.assertFalse(has_submit_gate(launch.replace("DECKBILD_REALISM_SUBMIT_OBSERVE=1 ","")))
        self.assertFalse(has_submit_gate(launch.replace("DECKBILD_REALISM_SUBMIT_OBSERVE=1","DECKBILD_REALISM_SUBMIT_OBSERVE=0")))
        self.assertFalse(has_submit_gate(launch+" DECKBILD_REALISM_SUBMIT_OBSERVE=0"))
        print("PASS real packaged profile supplies both GPU hook gates, lease and exact restore")
    def test_foreign_submit_gate_rejected(self):
        from realism_pin import ID
        with self.assertRaisesRegex(ValueError,"konfliktfreie"):
            self.plugin._apply(self.appid,"fsr3","off","DECKBILD_REALISM_SUBMIT_OBSERVE=1 "+self.original,None,ID)
        self.assertFalse(self.profile.exists())
    def test_exact_transaction(self):
        with self.assertRaises(ValueError):self.call("prepare",before=self.original,consent=False)
        self.assertFalse(self.profile.exists())
        self.running=True
        with self.assertRaises(ValueError):self.call("prepare",before=self.original,consent=True)
        self.running=False
        original_launch=self.apply("fsr3","off",self.original)
        original_profile=self.plugin._read(self.appid)
        p=self.call("prepare",before=original_launch,consent=True)
        launch=p["launch"];self.assertIn("DECKBILD_REALISM_INSPECT=1",launch)
        self.assertEqual(self.plugin._read(self.appid)["phase"],"apply")
        self.assertEqual(self.call("prepare",before=original_launch,consent=True)["launch"],launch)
        with self.assertRaises(ValueError):self.call("confirm",options="wrong")
        self.call("confirm",options=launch)
        self.assertEqual(self.plugin._read(self.appid)["phase"],"done")
        log=self.target/"DeckBildFSRObservation.log";log.write_text(A+"\n")
        self.call("arm",options=launch)
        with self.assertRaises(ValueError):self.call("collect")
        self.running=True;self.assertTrue(self.call("probe")["running"])
        self.running=False;self.assertFalse(self.call("probe")["running"])
        with self.assertRaises(ValueError):self.call("collect")
        log.write_text("\n".join((A,B,L,S,D))+"\n")
        report=self.call("collect")["report"]
        self.assertTrue(report["full_sample_coverage"])
        self.assertFalse(report["execution"])
        self.assertEqual(report,self.call("collect")["report"])
        self.assertEqual(self.call("release")["phase"],"restore_pending")
        self.assertTrue(self.bridge.active())
        with patch.object(self.plugin,"_observation_box") as box,patch.object(self.plugin,"_observation_export",side_effect=AssertionError("duplicate")):
            box.return_value.pending.return_value=[];box.return_value.send_one.return_value="idle"
            with patch.object(self.plugin,"_observation_sync_status",return_value={}),patch.object(main.runtime,"processes",return_value=[]):
                self.assertEqual(self.plugin._observation_submit(self.appid,True)["upload_state"],"idle")
        self.running=True
        with self.assertRaisesRegex(ValueError,"game_running"):self.call("restore_plan",options=launch)
        self.running=False
        with self.assertRaisesRegex(ValueError,"profile_changed"):self.call("restore_plan",options="external edit")
        self.assertEqual(self.call("restore_plan",options=launch)["launch"],original_launch)
        self.assertEqual(self.call("restore_plan",options=original_launch)["launch"],original_launch)
        self.call("restore_confirm",options=original_launch)
        self.assertFalse(self.bridge.active())
        self.assertEqual(self.plugin._read(self.appid)["opti_version"],original_profile["opti_version"])
        reset=self.plugin._reset(self.appid,original_launch);self.plugin._finish(self.appid,reset["restore_to"])
        self.assertFalse(self.profile.exists())
        self.assertEqual((self.target/"libxess.dll").read_bytes(),b"original runtime")
    def test_attach_snapshot_excludes_old_frames(self):
        p=self.activate("fsr3",self.original)
        log=self.target/"DeckBildFSRObservation.log"
        log.write_text(A.replace("feature_frame=12","feature_frame=1")+"\n")
        self.running=True
        self.call("attach")
        with log.open("a") as f:f.write("\n".join((A,B,L,S,D))+"\npartial")
        result=self.call("snapshot")["report"]
        self.assertTrue(result["full_sample_coverage"])
        rows=result["samples"]["actual_fsr_before_dispatch"]
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["feature_frame"],12)
        self.call("release")
        self.assertTrue(self.running)
    def test_live_checkpoint_survives_log_loss(self):
        old_launch=self.apply("fsr3","off",self.original)
        p=self.call("prepare",before=old_launch,consent=True)
        self.call("confirm",options=p["launch"]);self.call("arm",options=p["launch"])
        log=self.target/"DeckBildFSRObservation.log"
        log.write_text("\n".join((A,B,L,S,D))+"\npartial")
        self.running=True
        self.call("probe")
        checkpoint=self.bridge.state()["checkpoint_report"]
        self.assertEqual(len(checkpoint["samples"]["actual_fsr_before_dispatch"]),1)
        log.unlink();self.running=False
        result=self.call("collect")["report"]
        self.assertEqual(result,checkpoint)
        self.assertFalse(result["execution"])
        self.assertFalse(result["runtime_approved"])
        self.assertEqual(self.call("release")["phase"],"restore_pending")
        self.assertEqual(self.call("restore_plan",options=p["launch"])["launch"],old_launch)
        self.call("restore_confirm",options=old_launch)
    def test_invalid_receipt_has_precise_error(self):
        p=self.activate("fsr3",self.original)
        self.call("prepare",before=p["launch"],consent=True)
        self.call("confirm",options=p["launch"]);self.call("arm",options=p["launch"])
        self.running=True;self.call("probe")
        self.running=False
        log=self.target/"DeckBildFSRObservation.log";log.write_text(A+"\n")
        with patch("observation_sync.encode",side_effect=ValueError("private arbitrary exception")):
            with self.assertRaisesRegex(ValueError,"observation_invalid_receipt"):self.call("collect")
    def test_cache_write_failure_keeps_valid_report(self):
        p=self.activate("fsr3",self.original)
        self.call("prepare",before=p["launch"],consent=True)
        self.call("confirm",options=p["launch"]);self.call("arm",options=p["launch"])
        self.running=True;self.call("probe");self.running=False
        log=self.target/"DeckBildFSRObservation.log";log.write_text(A+"\n")
        with patch("measurement_bridge.save_json",side_effect=OSError("private path")):
            result=self.call("collect")
        self.assertEqual(result["observation_cache"],"write_failed")
        self.assertEqual(len(result["report"]["samples"]["actual_fsr_before_dispatch"]),1)
        self.assertEqual(self.bridge.state()["phase"],"armed")
        self.assertEqual(self.call("release")["phase"],"released")
    def test_socket_full_lifecycle_and_exact_errors(self):
        async def exercise():
            self.plugin.lock=asyncio.Lock()
            await self.bridge.start()
            async def rpc(op,**kw):
                reader,writer=await asyncio.open_unix_connection(str(self.bridge.path))
                writer.write(json.dumps(dict(schema=1,run=RUN,op=op,**kw)).encode()+b"\n")
                await writer.drain()
                raw=await reader.readline()
                writer.close();await writer.wait_closed()
                return json.loads(raw)
            try:
                p=self.activate("fsr3",self.original)
                for op,kw in (("prepare",dict(before=p["launch"],consent=True)),("confirm",dict(options=p["launch"])),("arm",dict(options=p["launch"]))):
                    self.assertTrue((await rpc(op,**kw))["ok"])
                self.running=True
                log=self.target/"DeckBildFSRObservation.log";log.write_text(A+"\n")
                self.assertTrue((await rpc("probe"))["ok"])
                self.running=False
                with patch.object(self.bridge,"profile",side_effect=RuntimeError("/private/path")):
                    self.assertEqual(await rpc("collect"),{"ok":False,"error":"observer_profile_check_failed"})
                reply=await rpc("collect")
                self.assertTrue(reply["ok"])
                self.assertEqual(len(reply["result"]["report"]["samples"]["actual_fsr_before_dispatch"]),1)
                self.assertEqual((await rpc("release"))["result"]["phase"],"released")
            finally:await self.bridge.stop()
        asyncio.run(exercise())
    def test_real_locator_running_game_observation(self):
        # Move the disposable target into a realistic Steam library layout.
        lib=self.home/"steam"
        install=lib/"steamapps/common/The Witcher 3"
        target=install/"bin/x64_dx12"
        target.parent.mkdir(parents=True)
        self.target.rename(target);self.target=target
        (target/"game.exe").rename(target/"witcher3.exe")
        self.game=SimpleNamespace(install_path=install,library_path=lib,name="The Witcher 3")
        self.plugin._game.return_value=(self.patcher,self.game,target)
        p=self.activate("fsr3",self.original)
        profile_before=self.plugin._read(self.appid)
        self.plugin._game.side_effect=lambda *a,**kw:main.Plugin._game(self.plugin,*a,**kw)
        self.plugin._observer_game.side_effect=lambda app:main.Plugin._observer_game(self.plugin,app)
        with patch.object(main.steam,"find_game",return_value=self.game), \
             patch.object(self.plugin,"_patcher",return_value=self.patcher), \
             patch.object(main.runtime,"processes",side_effect=lambda app:[1] if self.running else []), \
             patch.object(self.patcher,"_running_executable",side_effect=lambda candidates:target/"witcher3.exe" if self.running else None):
            self.call("prepare",before=p["launch"],consent=True)
            self.call("confirm",options=p["launch"]);self.call("arm",options=p["launch"])
            self.running=True
            with self.assertRaisesRegex(ValueError,"Beende das Spiel"):self.plugin._game(self.appid)
            self.assertEqual(self.plugin._observer_game(self.appid)[2],target)
            with self.assertRaises(ValueError):self.plugin._observer_game("42")
            log=target/"DeckBildFSRObservation.log"
            log.write_text("\n".join((A,B,L,S,D))+"\n")
            from live_measurement_lease import NAME
            self.assertTrue((target/NAME).exists())
            before={f.name:f.read_bytes() for f in target.iterdir() if f.is_file() and f.name!=NAME}
            with patch.object(self.plugin,"_apply",side_effect=AssertionError("must not mutate")), \
                 patch.object(self.plugin,"_reset",side_effect=AssertionError("must not mutate")):
                self.assertTrue(self.call("probe")["running"])
                self.assertIn("checkpoint_report",self.bridge.state())
                self.assertTrue(self.call("snapshot")["report"]["full_sample_coverage"])
                self.assertEqual(self.call("release")["phase"],"released")
                # Attach while game remains active. Previously this also failed.
                result=self.call("attach")
                self.assertFalse(result["passive"])
                with log.open("a") as f:f.write("\n".join((A,B,L,S,D))+"\n")
                self.assertTrue(self.call("snapshot")["report"]["full_sample_coverage"])
                self.assertEqual(self.call("release")["phase"],"released")
            self.assertTrue(self.running)
            self.assertEqual(self.plugin._read(self.appid),profile_before)
            self.assertFalse((target/NAME).exists())
            self.assertEqual({f.name:f.read_bytes() for f in target.iterdir() if f.is_file() and f!=log},
                             {k:v for k,v in before.items() if k!=log.name})
            # Fallback executable guard also remains effective if /proc does
            # not yield the game; observer locator still works.
            with patch.object(main.runtime,"processes",return_value=[]):
                with self.assertRaisesRegex(ValueError,"Beende das Spiel"):self.plugin._game(self.appid)
                self.assertEqual(self.plugin._observer_game(self.appid)[2],target)
            self.running=False
    def test_live_gpu_values_when_legacy_backend_missing(self):
        from test_live_readback import LINE
        p=self.activate("fsr3",self.original)
        self.call("prepare",before=p["launch"],consent=True)
        self.call("confirm",options=p["launch"])
        self.assertEqual(self.call("arm",options=p["launch"])["live_readback_protocol"],1)
        self.running=True
        log=self.target/"DeckBildFSRObservation.log"
        log.write_bytes(b"private line\n"+LINE+b"\n")
        self.call("probe")
        with self.assertRaisesRegex(ValueError,"observation_backend_missing"):self.call("snapshot")
        r=self.call("live_readback_snapshot")["evidence"]
        self.assertEqual(len(r["rows"]),1)
        self.assertEqual(r["rows"][0]["counters"][0],256)
        self.assertTrue(r["rows"][0]["fence_verified"])
        log.unlink()
        self.assertEqual(self.call("live_readback_snapshot")["evidence"],r)
        self.assertEqual(self.call("release")["phase"],"released")
    def test_direct_game_inputs_when_backend_missing(self):
        from test_direct_inputs import LINE
        p=self.activate("fsr3",self.original)
        self.call("prepare",before=p["launch"],consent=True)
        self.call("confirm",options=p["launch"])
        self.assertEqual(self.call("arm",options=p["launch"])["direct_input_protocol"],1)
        self.running=True
        log=self.target/"DeckBildFSRObservation.log"
        log.write_bytes(b"ordinary private line\n"+LINE+b"\n")
        self.call("probe")
        with self.assertRaisesRegex(ValueError,"observation_backend_missing"):self.call("snapshot")
        r=self.call("direct_input_snapshot")["evidence"]
        self.assertEqual(len(r["rows"]),1)
        self.assertEqual(r["rows"][0]["depth_size"],[853,533])
        self.assertEqual(r["rows"][0]["motion_scale"],[853,-533])
        self.assertFalse(r["gpu_contents_verified"])
        log.unlink()
        self.assertEqual(self.call("direct_input_snapshot")["evidence"],r)
        self.assertEqual(self.call("release")["phase"],"released")
    def test_route_receipt_when_backend_missing(self):
        p=self.activate("fsr3",self.original)
        self.call("prepare",before=p["launch"],consent=True)
        self.call("confirm",options=p["launch"]);self.call("arm",options=p["launch"])
        self.running=True
        log=self.target/"DeckBildFSRObservation.log"
        log.write_text("ordinary private path /do/not/export\nDeckBild Realism backend: stage=actual_fsr_before_dispatch invalid=1\n")
        self.call("probe")
        with self.assertRaisesRegex(ValueError,"observation_backend_missing"):self.call("snapshot")
        r=self.call("route_snapshot")["evidence"]
        self.assertTrue(r["log_read"])
        self.assertEqual(r["backend_marker_max"],1)
        self.assertEqual(r["backend_valid_max"],0)
        self.assertEqual(r["malformed_max"],1)
        self.assertNotIn("/do/not/export",json.dumps(r))
        self.assertEqual(self.call("release")["phase"],"released")
    def test_profile_revalidation_boundaries_fail_closed(self):
        p=self.activate("fsr3",self.original)
        self.call("prepare",before=p["launch"],consent=True)
        self.call("confirm",options=p["launch"]);self.call("arm",options=p["launch"])
        self.running=True
        log=self.target/"DeckBildFSRObservation.log"
        log.write_text(A+"\n")
        self.call("probe");self.running=False
        saved=self.bridge.state()
        self.assertIn("checkpoint_report",saved)
        for obj,attr,code in (
            (self.plugin,"_read","observer_profile_read_failed"),
            (self.plugin,"_observer_game","observer_game_lookup_failed"),
            (self.patcher,"_patched_as","observer_patch_check_failed"),
        ):
            with patch.object(obj,attr,side_effect=RuntimeError("/private/path")):
                with self.assertRaisesRegex(ValueError,"^"+code+"$"):self.call("collect")
            self.assertEqual(self.bridge.state(),saved)
        with patch.object(self.plugin,"_read",return_value={**self.plugin._read(self.appid),"launch":None}):
            with self.assertRaisesRegex(ValueError,"^observer_profile_record_invalid$"):self.call("collect")
        with patch.object(self.patcher,"_patched_as",return_value=False):
            with self.assertRaisesRegex(ValueError,"^profile_changed$"):self.call("collect")
        self.assertEqual(self.bridge.state(),saved)
        result=self.call("collect")
        self.assertFalse(result["report"]["execution"])
        self.assertFalse(result["report"]["runtime_approved"])
        self.assertEqual(self.call("release")["phase"],"released")
    def test_restore_regular_profile(self):
        old_launch=self.apply("fsr3","off",self.original)
        old=self.plugin._read(self.appid)
        old_log=self.read_log()
        p=self.call("prepare",before=old_launch,consent=True)
        self.call("confirm",options=p["launch"])
        self.assertEqual(self.call("release")["phase"],"restore_pending")
        result=self.call("restore_plan",options=p["launch"])
        self.assertEqual(result["launch"],old_launch)
        self.call("restore_confirm",options=old_launch)
        now=self.plugin._read(self.appid)
        for k in ("scale","fg","opti_version","opti_proxy","launch","original","target"):
            self.assertEqual(now.get(k),old.get(k),k)
        self.assertEqual(self.read_log(),old_log)
        self.assertFalse(self.bridge.active())
    def test_borrow_existing_observer(self):
        p=self.activate("fsr3",self.original)
        before=self.plugin._read(self.appid)
        self.call("prepare",before=p["launch"],consent=True)
        self.call("confirm",options=p["launch"])
        self.assertEqual(self.call("release")["phase"],"released")
        self.assertEqual(self.plugin._read(self.appid),before)
        self.assertFalse(self.bridge.active())
    def test_stock_before_launch_no_modification(self):
        before={p.name:p.read_bytes() for p in self.target.iterdir() if p.is_file()}
        with patch.object(self.plugin,"_apply",side_effect=AssertionError("stock must never patch")),patch.object(self.plugin,"_reset",side_effect=AssertionError("stock must never reset")):
            p=self.call("prepare",before=self.original,consent=True)
            self.assertTrue(p["passive"]);self.assertEqual(p["selection"]["scale"],"stock")
            self.assertEqual(p["launch"],self.original)
            self.call("confirm",options=self.original)
            self.call("arm",options=self.original)
            self.running=True;self.assertTrue(self.call("probe")["running"])
            with self.assertRaisesRegex(ValueError,"observer_not_loaded"):self.call("snapshot")
            self.assertEqual(self.call("release")["phase"],"released")
        self.assertTrue(self.running)
        self.assertFalse(self.profile.exists())
        self.assertEqual({p.name:p.read_bytes() for p in self.target.iterdir() if p.is_file()},before)
    def test_stock_no_steam_options_dependency(self):
        with patch.object(self.plugin,"_apply",side_effect=AssertionError("stock must never patch")):
            p=self.call("prepare",before=None,consent=True)
            self.assertTrue(p["no_options"]);self.assertIsNone(p["launch"])
            self.assertEqual(p,self.call("prepare",before=None,consent=True))
            self.call("confirm",options=None)
            self.call("arm",options=None)
            self.running=True
            self.assertTrue(self.call("probe")["running"])
            self.assertEqual(self.call("release")["phase"],"released")
        self.assertFalse(self.profile.exists());self.assertTrue(self.running)
    def test_managed_preflight_has_no_side_effects(self):
        old_launch=self.apply("fsr3","off",self.original)
        before=self.plugin._read(self.appid)
        with patch.object(self.plugin,"_apply",side_effect=AssertionError("preflight must not patch")):
            p=self.call("prepare",before=None,consent=True)
            self.assertEqual(p["phase"],"needs_options")
            self.assertFalse(self.bridge.active())
        self.assertEqual(self.plugin._read(self.appid),before)
        p=self.call("prepare",before=old_launch,consent=True)
        self.assertIn("DECKBILD_REALISM_INSPECT=1",p["launch"])
    def test_stock_live_attach_no_modification(self):
        self.running=True
        with patch.object(self.plugin,"_apply",side_effect=AssertionError("live stock must never patch")):
            p=self.call("attach")
            self.assertTrue(p["passive"]);self.assertEqual(p["selection"]["scale"],"stock")
            self.assertTrue(self.call("probe")["running"])
            with self.assertRaisesRegex(ValueError,"observer_not_loaded"):self.call("snapshot")
            self.assertEqual(self.call("release")["phase"],"released")
        self.assertFalse(self.profile.exists());self.assertTrue(self.running)
    def test_local_socket(self):
        async def exercise():
            self.plugin.lock=asyncio.Lock()
            await self.bridge.start()
            try:
                self.assertEqual(self.bridge.path.stat().st_mode&0o777,0o600)
                reader,writer=await asyncio.open_unix_connection(str(self.bridge.path))
                writer.write(json.dumps(dict(schema=1,run=RUN,op="prepare",before=self.original,consent=False)).encode()+b"\n")
                await writer.drain();r=json.loads(await reader.readline());writer.close();await writer.wait_closed()
                self.assertEqual(r,{"ok":False,"error":"invalid_consent"})
                self.assertFalse(self.profile.exists())
            finally:await self.bridge.stop()
            self.assertFalse(self.bridge.path.exists())
        asyncio.run(exercise())
    def test_unsafe_socket(self):
        self.bridge.path.symlink_to(self.home/"outside")
        async def exercise():
            with self.assertRaises(ValueError):await self.bridge.start()
        asyncio.run(exercise())
        self.assertTrue(self.bridge.path.is_symlink())
if __name__=="__main__":
    result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(FixedBridgeTests(n) for n in ("test_exact_transaction","test_legacy_observer_launch_only_roundtrip","test_exact_production_launch_contract","test_foreign_submit_gate_rejected","test_reconcile_manually_reapplied_profile","test_measurement_lease_borrowed_profile","test_live_gpu_values_when_legacy_backend_missing","test_direct_game_inputs_when_backend_missing","test_route_receipt_when_backend_missing","test_real_locator_running_game_observation","test_profile_revalidation_boundaries_fail_closed","test_live_checkpoint_survives_log_loss","test_invalid_receipt_has_precise_error","test_cache_write_failure_keeps_valid_report","test_socket_full_lifecycle_and_exact_errors","test_attach_snapshot_excludes_old_frames","test_restore_regular_profile","test_borrow_existing_observer","test_stock_before_launch_no_modification","test_stock_live_attach_no_modification","test_stock_no_steam_options_dependency","test_managed_preflight_has_no_side_effects","test_local_socket","test_unsafe_socket")))
    sys.exit(not result.wasSuccessful())
