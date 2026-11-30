import unittest
from types import SimpleNamespace
from deckbild_telemetry_policy import select_opti_entry

class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.stable=SimpleNamespace(id="stable-0.9.5",family="0.9")
        self.test=SimpleNamespace(id="telemetry-0.9.5-0123456789ab",family="0.9")
        self.entries=[self.test,self.stable]
    def test_default_never_selects_experiment(self):
        self.assertIs(select_opti_entry(self.entries,"292030","fsr4","xefg"),self.stable)
        with self.assertRaises(ValueError):select_opti_entry([self.test],"292030","fsr4","xefg")
    def test_explicit_supported_profile(self):
        self.assertIs(select_opti_entry(self.entries,"292030","fsr4","xefg",self.test.id),self.test)
        self.assertIs(select_opti_entry(self.entries,"292030","fsr4","off",self.test.id),self.test)
    def test_scope_and_ambiguity(self):
        for app,scale,fg,version in [
            ("123","fsr4","xefg",self.test.id),("292030","fsr3","xefg",self.test.id),
            ("292030","fsr4","mako",self.test.id),("292030","fsr4","xefg",self.stable.id)]:
            with self.assertRaises(ValueError):select_opti_entry(self.entries,app,scale,fg,version)
        with self.assertRaises(ValueError):select_opti_entry(self.entries+[self.test],"292030","fsr4","xefg",self.test.id)
