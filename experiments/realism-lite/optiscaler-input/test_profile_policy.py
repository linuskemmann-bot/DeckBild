import unittest
from types import SimpleNamespace
from profile_policy import select,environment,FLAGS,NATIVE_FLAGS,NATIVE_AUTO_FLAGS,FG_DIAGNOSTIC_FLAGS,native_profile,select_auto_model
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
    def native(self,**changes):
        args=dict(entries=self.entries,base={**dict.fromkeys(FLAGS+NATIVE_FLAGS,"old"),"PROTON_LOG":"1"},
                  app_id="292030",scale="stock",fg="off",requested=self.exp.id,dll_name="dxgi.dll",
                  renderer="dx12",native_host_verified=True,**self.permits)
        args.update(changes)
        return native_profile(**args)
    def test_native_route_is_exclusive_and_reversible(self):
        entry,env=self.native()
        self.assertIs(entry,self.exp)
        self.assertEqual(env,{"PROTON_LOG":"1",**dict.fromkeys(NATIVE_FLAGS,"1")})
        self.assertEqual(environment(env),{"PROTON_LOG":"1"})
        self.assertEqual(environment(env,preview=True),{"PROTON_LOG":"1","DECKBILD_REALISM_INSPECT":"1","DECKBILD_REALISM_PREVIEW_SDR":"1"})
    def test_native_route_rejects_unverified_conditions(self):
        cases=dict(app_id="42",scale="fsr4",fg="xe",requested=None,dll_name="d3d12.dll",renderer="dx11",
                   native_host_verified=False,confirmed=False,sdr=False,external_fg_off=False,hud_accepted=False,
                   approved_id="other",entries=[self.exp,self.exp])
        for key,value in cases.items():
            with self.subTest(key=key),self.assertRaises(ValueError):self.native(**{key:value})
        with self.assertRaises(ValueError):self.native(native_host_verified="true")
    def test_auto_color_not_in_existing_profile(self):
        base={**dict.fromkeys(NATIVE_AUTO_FLAGS,"1"),"OTHER":"keep"}
        self.assertEqual(environment(base),{"OTHER":"keep"})
        _,env=self.native(base=base)
        self.assertEqual(env,{"OTHER":"keep",**dict.fromkeys(NATIVE_FLAGS,"1")})
        self.assertTrue(all(k not in environment(base,preview=True) for k in NATIVE_AUTO_FLAGS))
    def test_auto_color_native_requires_separate_verified_host(self):
        args=dict(auto_color=True,auto_host_verified=True,sdr=False)
        entry,env=self.native(**args)
        self.assertIs(entry,self.exp)
        self.assertEqual(env,{"PROTON_LOG":"1",NATIVE_FLAGS[0]:"1",NATIVE_AUTO_FLAGS[0]:"1"})
        self.assertEqual(environment(env),{"PROTON_LOG":"1"})
        for changes in (dict(auto_host_verified=False),dict(auto_host_verified="true"),dict(sdr=True),
                        dict(auto_color="true"),dict(fg="xe"),dict(confirmed=False),dict(hud_accepted=False),
                        dict(external_fg_off=False),dict(scale="fsr4"),dict(approved_id="old")):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                self.native(**{**args,**changes})
    def test_fg_diagnostic_flag_never_leaks_into_managed_profile(self):
        base={FG_DIAGNOSTIC_FLAGS[0]:"1","OTHER":"keep"}
        self.assertEqual(environment(base),{"OTHER":"keep"})
        self.assertNotIn(FG_DIAGNOSTIC_FLAGS[0],environment(base,preview=True))
        self.assertNotIn(FG_DIAGNOSTIC_FLAGS[0],self.native(base=base)[1])
    def test_dual_model_explicit_approval_and_scrub(self):
        args=dict(entries=self.entries,app_id="292030",fg="off",requested=self.exp.id,confirmed=True,
                  auto_color=True,external_fg_off=True,hud_accepted=True,approved_id=self.exp.id,dual_host_verified=True)
        self.assertIs(select_auto_model(**args),self.exp)
        for k in ("confirmed","auto_color","external_fg_off","hud_accepted","dual_host_verified"):
            with self.subTest(k=k),self.assertRaises(ValueError):select_auto_model(**{**args,k:False})
        for k,v in (("app_id","42"),("fg","xe"),("requested",None),("approved_id","old")):
            with self.subTest(k=k),self.assertRaises(ValueError):select_auto_model(**{**args,k:v})
        self.assertEqual(environment({"DECKBILD_REALISM_AUTO_MODEL":"1","OTHER":"keep"}),{"OTHER":"keep"})
    def test_native_planning_does_not_mutate_input(self):
        base={"OTHER":"keep",NATIVE_FLAGS[0]:"old"}
        self.native(base=base)
        self.assertEqual(base,{"OTHER":"keep",NATIVE_FLAGS[0]:"old"})
if __name__=="__main__":unittest.main()
