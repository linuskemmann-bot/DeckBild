import json
import unittest
from game_observation import reduce,parse,MAX_BYTES,MAX_SAMPLES,BINDINGS,LIFECYCLE,BACKEND,SUBMISSION

B="DeckBild Realism bindings: stage=fsr_host_bindings feature_frame=12 binding_generation=5 reset_observed=1 bindings_known=1 owner_verified=0 lifetime_verified=0 restore_verified=0 execution=0"
L="DeckBild Realism lifecycle: stage=fsr_list_lifecycle event=first_submit generation=9 feature_frame=12 submissions=1 observed_only=1 future_queue_verified=0 fence_verified=0 native_id_verified=0 execution=0"
S="DeckBild Realism submission: stage=actual_fsr_submission feature_frame=12 batch_lists=2 list_matched=1 direct_queue=1 same_device=1 close_observed=1 future_queue_verified=0 generation_verified=0 fence_verified=0 native_id_verified=0 execution=0"
A="DeckBild Realism backend: stage=actual_fsr_before_dispatch feature_frame=12 render=640x400 target=1280x800 color_fmt=10 depth_fmt=41 motion_fmt=16 output_fmt=10 color_size=640x400 depth_size=640x400 motion_size=640x400 output_size=1280x800 color_state=1 depth_state=1 motion_state=1 output_state=2 declared_read=1 direct_list=1 device_ok=1 fg_config_off=1 exposure_present=0 reactive_present=0 composition_present=0 reset=0 extension_chain=0 pre_exposure=1 motion_scale=-2,2 jitter=0.25,-0.5 native_id_verified=0 actual_states_verified=0 queue_verified=0 pre_ui_verified=0 execution=0"

class ObservationTests(unittest.TestCase):
    def test_exact_four_stages(self):
        r=reduce(("\n".join([A,B,S,L])).encode())
        self.assertEqual(r["malformed"],0)
        self.assertEqual(r["samples"][BACKEND][0]["target"],[1280,800])
        self.assertEqual(r["samples"][BINDINGS][0]["binding_generation"],5)
        self.assertEqual(r["samples"][LIFECYCLE][0]["generation"],9)
        self.assertEqual(r["samples"][SUBMISSION][0]["batch_lists"],2)
        self.assertTrue(r["observed_only"])
        self.assertFalse(r["runtime_approved"])
        self.assertFalse(r["execution"])
    def test_no_raw_private_fields(self):
        r=reduce(("/home/deck/private-token\n"+B+" secret=/home/deck/secret\n"+L).encode())
        self.assertEqual(r["malformed"],1)
        self.assertNotIn("/home",json.dumps(r))
        self.assertEqual(r["samples"][BINDINGS],[])
    def test_reject_unsafe_claims_and_bad_values(self):
        for row in (B.replace("execution=0","execution=1"),B+" owner_verified=0",A.replace("pre_exposure=1","pre_exposure=nan"),A.replace("640x400","99999x400",1),L.replace("first_submit","unknown"),S.replace("list_matched=1","list_matched=2")):
            with self.assertRaises(ValueError):parse(row)
    def test_bounds(self):
        with self.assertRaises(ValueError):reduce(b"x"*(MAX_BYTES+1))
        r=reduce(((B+"\n")*(MAX_SAMPLES+1)).encode())
        self.assertTrue(r["truncated"])
        self.assertEqual(len(r["samples"][BINDINGS]),MAX_SAMPLES)
    def test_missing_and_duplicate_observation_not_promoted(self):
        r=reduce((B+"\n"+B+"\n"+L).encode())
        self.assertEqual(len(r["samples"][BINDINGS]),2)
        self.assertFalse(r["actual_game_route"])
        self.assertFalse(r["runtime_approved"])
        self.assertEqual(r["samples"][BACKEND],[])

if __name__=="__main__":unittest.main()
