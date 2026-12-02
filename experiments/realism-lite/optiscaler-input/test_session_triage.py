import copy,unittest
from session_observation import reduce,BACKEND,DETAILS,MAX_SAMPLES
from session_triage import triage
from test_game_observation import A,B,L,S

A=A.replace("color_state=1 depth_state=1 motion_state=1","color_state=4 depth_state=4 motion_state=4")
D="DeckBild Realism context: stage=fsr_context_details feature_frame=12 provider=3.1.6 context_flags=8 dispatch_flags=0 camera_finite=1 camera=100,0.1,1,1 color_shape=1,1,1,3 depth_shape=1,1,1,3 motion_shape=1,1,1,3 output_shape=1,1,1,3 output_scaling=0 custom_exposure=0 sharpening=0 overlay_possible=0 execution=0"
def report(*lines):return reduce(("\n".join(lines)+"\n").encode())
class TriageTests(unittest.TestCase):
    def test_reversed_planes(self):
        r=triage(report(A,B,S,L,D))
        self.assertEqual(r["issue_sample_counts"]["reversed_near_far_order"],1)
        self.assertFalse(r["runtime_approved"])
        self.assertFalse(r["execution"])
        self.assertEqual(r["missing_stages"],[])
    def test_scale_and_formats(self):
        r=triage(report(A.replace("motion_fmt=16","motion_fmt=34"),D.replace("100,0.1,1,1","100,0.1,1,0")))
        self.assertEqual(r["issue_sample_counts"]["world_unit_scale_missing_or_invalid"],1)
        self.assertNotIn("motion_format_not_supported",r["issue_sample_counts"])
        self.assertEqual(r["formats"][0]["motion"],34)
    def test_unknown_formats_flags(self):
        r=triage(report(A.replace("color_fmt=10","color_fmt=28"),D.replace("context_flags=8","context_flags=270")))
        for key in ("color_format_not_supported","display_resolution_motion","jittered_motion_needs_convention","nonlinear_input_declared"):
            self.assertEqual(r["issue_sample_counts"][key],1)
    def test_no_admission_even_clean(self):
        r=triage(report(A,B,S,L,D.replace("100,0.1,1,1","0.1,100,1,1")))
        self.assertFalse(r["runtime_approved"])
        self.assertFalse(r["actual_game_route"])
        self.assertGreater(len(r["unproven"]),0)
    def test_long_report(self):
        r=triage(report(*(A.replace("feature_frame=12",f"feature_frame={i}") for i in range(MAX_SAMPLES+9))))
        self.assertTrue(r["truncated"])
        self.assertEqual(r["retained"][BACKEND],MAX_SAMPLES)
        self.assertEqual(r["total_samples"][BACKEND],MAX_SAMPLES+9)
    def test_forgery_rejected(self):
        for change in (
            lambda r:r.update(runtime_approved=True),
            lambda r:r["samples"][BACKEND][0].update(secret="private"),
            lambda r:r["samples"][DETAILS][0].update(camera=[1,2,3,float("nan")]),
            lambda r:r["sample_counts"].update({BACKEND:200}),
            lambda r:r["samples"][BACKEND][0].update(declared_read=1),
            lambda r:r.update(full_sample_coverage=False)):
            r=report(A,B,S,L,D);change(r)
            with self.assertRaises(ValueError):triage(r)
if __name__=="__main__":unittest.main()
