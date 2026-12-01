import unittest
from types import SimpleNamespace
from profile_policy import select,environment,FLAGS
class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.stable=SimpleNamespace(id="stable-0.9.5",family="0.9",channel="stable")
        self.exp=SimpleNamespace(id="realism-0.9.5-0123456789ab",family="0.9",channel="realism")
        self.telemetry=SimpleNamespace(id="telemetry-0.9.5-0123456789ab",family="0.9",channel="telemetry")
        self.entries=[self.exp,self.telemetry,self.stable]
        self.permits=dict(confirmed=True,sdr=True,external_fg_off=True,hud_accepted=True,approved_id=self.exp.id)
    def test_normal_never_experimental(self):
        self.assertIs(select(self.entries,"292030","off"),self.stable)
        with self.assertRaises(ValueError):select([self.exp,self.telemetry],"292030","off")
    def test_explicit_and_no_upscaler_dependency(self):
        self.assertIs(select(self.entries,"292030","off",self.exp.id,**self.permits),self.exp)
        for k in self.permits:
            p=dict(self.permits);p[k]=False
            with self.assertRaises(ValueError):select(self.entries,"292030","off",self.exp.id,**p)
        for fg in ("xe","marco","lsfg","auto",None):
            with self.assertRaises(ValueError):select(self.entries,"292030",fg,self.exp.id,**self.permits)
        with self.assertRaises(ValueError):select(self.entries,"42","off",self.exp.id,**self.permits)
        with self.assertRaises(ValueError):select(self.entries+[self.exp],"292030","off",self.exp.id,**self.permits)
    def test_reversible_environment(self):
        base={**dict.fromkeys(FLAGS,"1"),"PROTON_LOG":"1","OTHER":"keep"}
        enabled=environment(base,preview=True)
        self.assertEqual(enabled["DECKBILD_REALISM_PREVIEW_SDR"],"1")
        self.assertNotIn("DECKBILD_REALISM_SHADOW_SDR",enabled)
        self.assertEqual(environment(enabled),{"PROTON_LOG":"1","OTHER":"keep"})
        self.assertEqual(len(base),6)
if __name__=="__main__":unittest.main()
