import unittest
import torch
from history_robustness import perturb,grouped,passes
class HistoryRobustnessTests(unittest.TestCase):
    def setUp(self):
        x=torch.ones((4,3,8,12))*.25;y=x.clone()
        f=torch.ones((4,11,8,12));f[:,:3]=x
        f[0,6:10]=0
        self.c=("fixture",(x,y,f,[],[]),torch.zeros((4,8,12),dtype=torch.long))
    def test_exact_feature_subset(self):
        c=self.c;original=c[1][2].clone()
        for mode,cs in grouped([c]).items():
            _,(x,y,f,idx,mask),ids=cs[0]
            self.assertTrue(torch.equal(f[:,:6],original[:,:6]))
            self.assertTrue(torch.equal(f[:,10:],original[:,10:]))
            self.assertTrue(torch.equal(x,c[1][0]))
            self.assertIs(idx,c[1][3]);self.assertIs(mask,c[1][4])
            if mode!="clean":self.assertLess(float(f[:,9].sum()),float(original[:,9].sum()))
            if mode=="none":self.assertEqual(float(f[:,6:10].sum()),0)
        self.assertTrue(torch.equal(c[1][2],original))
    def test_unchanged_model_cannot_promote(self):
        result={"clean":{"gate":{"passed":True},"stats":{"max_temporal_delta":0.0},"rows":[{"mae":.01,"temporal":.001}]}}
        self.assertFalse(passes(result,result)["passed"])
        better={"clean":{"gate":{"passed":True},"stats":{"max_temporal_delta":0.0},"rows":[{"mae":.009,"temporal":.001}]}}
        self.assertTrue(passes(better,result)["passed"])
        better["clean"]["stats"]["max_temporal_delta"]=.0003
        self.assertFalse(passes(better,result)["passed"])
