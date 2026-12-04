"""Run the actual released Lab client with candidate host while game is running."""
import asyncio,json,os,sys,unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
lab=Path(sys.argv.pop(2)).resolve()
from test_checkpoint_bridge import FixedBridgeTests,RUN,A,B,L,S,D,main
CLIENT=r'''
import asyncio,json,sys
from pathlib import Path
from fixed_measurement import Bridge,render_inputs
from observation_transport import final_receipt
from fixed_report import gameplay
async def run():
    b=Bridge(Path(sys.argv[1])/"DeckBild Lab")
    report,t=await final_receipt(b,sys.argv[2],False)
    d={"duration_s":120,"segments":[],"segments_total":0,"performance_status":"missing",
       "observation_status":"passed" if report["full_sample_coverage"] else "partial",
       "observation":report,"observation_transport":t}
    d["render_inputs"]=render_inputs(d)
    gameplay(d)
    assert report["execution"] is False and report["runtime_approved"] is False
    print(json.dumps({"transport":t,"counts":report["sample_counts"],"status":d["observation_status"]}))
asyncio.run(run())
'''
class Pair(FixedBridgeTests):
    def test_running_game_socket(self):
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
        async def exercise():
            self.plugin.lock=asyncio.Lock()
            await self.bridge.start()
            try:
                self.call("prepare",before=p["launch"],consent=True)
                self.call("confirm",options=p["launch"]);self.call("arm",options=p["launch"])
                self.running=True
                log=target/"DeckBildFSRObservation.log"
                log.write_text("\n".join((A,B,L,S,D))+"\n")
                with self.assertRaisesRegex(ValueError,"Beende das Spiel"):self.plugin._game(self.appid)
                self.call("probe")
                self.assertIn("checkpoint_report",self.bridge.state())
                before={f.name:f.read_bytes() for f in target.iterdir() if f.is_file()}
                with patch.object(self.plugin,"_apply",side_effect=AssertionError("must not mutate")), patch.object(self.plugin,"_reset",side_effect=AssertionError("must not mutate")):
                    proc=await asyncio.create_subprocess_exec(sys.executable,"-c",CLIENT,str(self.home),RUN,
                        cwd=str(lab),env={**os.environ,"PYTHONPATH":str(lab)},
                        stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
                    try:out,err=await asyncio.wait_for(proc.communicate(),35)
                    finally:
                        if proc.returncode is None:proc.kill();await proc.wait()
                    self.assertEqual(proc.returncode,0,err.decode()[-2000:])
                    receipt=json.loads(out)
                    self.assertEqual(receipt["transport"],{"source":"final_log","cache":"saved","attempts":1})
                    self.assertEqual(receipt["status"],"passed")
                    self.assertEqual(receipt["counts"]["actual_fsr_before_dispatch"],1)
                    self.assertEqual(self.call("release")["phase"],"released")
                self.assertTrue(self.running)
                self.assertEqual(self.plugin._read(self.appid),profile_before)
                self.assertEqual({f.name:f.read_bytes() for f in target.iterdir() if f.is_file()},before)
                print("PASS actual locator, real socket, published Lab client, live snapshot, no game-file mutation")
            finally:await self.bridge.stop()
        with patch.object(main.steam,"find_game",return_value=self.game), patch.object(self.plugin,"_patcher",return_value=self.patcher), patch.object(main.runtime,"processes",side_effect=lambda app:[1] if self.running else []), patch.object(self.patcher,"_running_executable",side_effect=lambda candidates:target/"witcher3.exe" if self.running else None):
            asyncio.run(exercise())
if __name__=="__main__":
    r=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([Pair("test_running_game_socket")]))
    sys.exit(not r.wasSuccessful())
