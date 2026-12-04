"""Export only synthetic fixture environment and lease, never user launch options."""
import json,sys,unittest
from pathlib import Path
from test_checkpoint_bridge import FixedBridgeTests,RUN
from live_measurement_lease import NAME,PAT
out=Path(sys.argv.pop(1))
class Contract(FixedBridgeTests):
    def test_emit(self):
        old=self.apply("fsr3","off",self.original)
        p=self.call("prepare",before=old,consent=True)
        self.call("confirm",options=p["launch"]);self.call("arm",options=p["launch"])
        raw=(self.target/NAME).read_text()
        assert PAT.fullmatch(raw.encode()) and PAT.fullmatch(raw.encode())[1].decode()==RUN
        env=dict(token.split("=",1) for token in p["launch"].split()[:2])
        assert env=={"DECKBILD_REALISM_INSPECT":"1","DECKBILD_REALISM_SUBMIT_OBSERVE":"1"}
        env["SteamAppId"]=self.appid
        self.call("release")
        assert not (self.target/NAME).exists()
        self.call("restore_plan",options=p["launch"]);self.call("restore_confirm",options=old)
        assert not self.bridge.active()
        out.write_text(json.dumps({"environment":env,"lease":raw,"run":RUN},indent=2))
if __name__=="__main__":
    r=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([Contract("test_emit")]))
    sys.exit(not r.wasSuccessful())
