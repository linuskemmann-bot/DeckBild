import copy,hashlib,runpy,unittest
from pathlib import Path
import numpy as np
A=runpy.run_path(str(Path(__file__).parent/'model-promotion.py'))
class Gate(unittest.TestCase):
    def setUp(self):
        self.sha=hashlib.sha256(np.asarray([0.,1.],dtype='<f4').tobytes()).hexdigest()
        self.m={'x':{'weights':[0.,1.],'parameters':2,'sha256':self.sha,'runtime_approved':False}}
        self.t={'preselected':'x','pareto':['x'],'models':{'x':{'sha256':self.sha,'validation_gate':True}}}
        self.h={'preselected':'x','preselected_gate':True,'gates':{'x':True},'cases':{'a':{'x':{'gate':True}}}}
        self.p={'model_sha256':self.sha,'actual_gpu_readback':True,'bypass_exact':True,'alpha_exact':True,'output_max_error':.001}
        self.hw={'model_sha256':self.sha,'physical_deck':True,'actual_game_route':True,'safe_rollback':True,'start_and_resume_passed':True,'native_frame_identity_verified':True,'output_extent':[1280,800],'p95_correction_ms':1.9,'min_available_mib':2200}
        self.r={'model_sha256':self.sha,'pre_ui_verified':True,'queue_owner_verified':True,'resource_state_verified':True,'lifetime_verified':True,'color_encoding_verified':True}
    def assess(self):return A['assess'](self.t,self.h,self.m,self.p,self.hw,self.r)
    def test_complete_research_fixture(self):
        x=self.assess();self.assertTrue(x['promote']);self.assertFalse(x['automatic_release'])
    def test_missing_all(self):
        x=A['assess'](self.t,self.h,self.m);self.assertEqual(x['reasons'],['gpu_parity','physical_game_budget','scene_route'])
    def test_quality(self):
        self.h['cases']['a']['x']['gate']=False;self.assertIn('independent_quality',self.assess()['reasons'])
    def test_preselection(self):
        self.h['preselected']='y';self.assertIn('independent_quality',self.assess()['reasons'])
    def test_validation(self):
        self.t['pareto']=[];self.assertIn('validation_gate',self.assess()['reasons'])
    def test_integrity(self):
        self.m['x']['weights'][0]=2;self.assertEqual(self.assess()['reasons'],['model_integrity'])
    def test_parity(self):
        self.p['model_sha256']='bad';self.assertIn('gpu_parity',self.assess()['reasons'])
    def test_parity_too_large(self):
        self.p['output_max_error']=.003;self.assertIn('gpu_parity',self.assess()['reasons'])
    def test_software(self):
        self.hw['physical_deck']=False;self.assertIn('physical_game_budget',self.assess()['reasons'])
    def test_standalone(self):
        self.hw['actual_game_route']=False;self.assertIn('physical_game_budget',self.assess()['reasons'])
    def test_gpu_budget(self):
        self.hw['p95_correction_ms']=2.01;self.assertIn('physical_game_budget',self.assess()['reasons'])
    def test_memory(self):
        self.hw['min_available_mib']=1024;self.assertIn('physical_game_budget',self.assess()['reasons'])
    def test_nonfinite(self):
        self.hw['p95_correction_ms']=float('nan');self.assertIn('physical_game_budget',self.assess()['reasons'])
    def test_missing_native(self):
        self.hw['native_frame_identity_verified']=False;self.assertIn('physical_game_budget',self.assess()['reasons'])
    def test_route(self):
        self.r['pre_ui_verified']=False;self.assertIn('scene_route',self.assess()['reasons'])
    def test_no_candidate(self):
        self.t['preselected']=None;self.assertEqual(self.assess()['reasons'],['no_validation_candidate'])
if __name__=='__main__':unittest.main()
