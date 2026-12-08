"""Synthetic CPU regression tests: no GPU or real-render evidence."""
import importlib.util,json,tempfile,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('verifier',Path(__file__).with_name('verify-model.py'))
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)

def log(w,mode):
    lines=['adapter_vendor=5140 physical_amd_requested=0 source_provider=3.1.4']
    if mode=='internal':lines+=([v.SCHEDULE]+[v.RECORDED+x for x in v.LABELS])*4 if w==64 else [v.BYPASS]*4
    if mode=='standalone' and w==64:lines+=['DB_V11_STANDALONE_RECORDED_9']*4
    return '\n'.join(lines+[f'SOURCE_FRAME {i} reset={int(i%2==0)} retired=1 input_unchanged=1' for i in range(4)]+['V2_SOURCE_FSR_FIXTURE_PASS 4 fixture_only=1 runtime_approved=0'])+'\n'

class Verify(unittest.TestCase):
    def test_six_valid_logs(self):
        for w in (64,80):
            for mode in v.MODES:v.verify_log(log(w,mode),w,mode)
    def test_literal_backslash_n(self):
        with self.assertRaises(ValueError):v.verify_log(log(64,'internal').replace('\nDB_V11_RECORDED','\\nDB_V11_RECORDED'),64,'internal')
    def test_reordered_jobs(self):
        s=log(64,'internal').replace(v.RECORDED+'pack\n'+v.RECORDED+'stem',v.RECORDED+'stem\n'+v.RECORDED+'pack',1)
        with self.assertRaises(ValueError):v.verify_log(s,64,'internal')
    def test_duplicate_job(self):
        with self.assertRaises(ValueError):v.verify_log(log(64,'internal').replace(v.RECORDED+'pack',v.RECORDED+'pack\n'+v.RECORDED+'pack',1),64,'internal')
    def test_unexpected_active(self):
        with self.assertRaises(ValueError):v.verify_log(log(80,'internal').replace(v.BYPASS,v.SCHEDULE,1),80,'internal')
    def test_unretired(self):
        with self.assertRaises(ValueError):v.verify_log(log(64,'internal').replace('retired=1','retired=0',1),64,'internal')
    def test_duplicate_frame(self):
        with self.assertRaises(ValueError):v.verify_log(log(64,'internal').replace('SOURCE_FRAME 1','SOURCE_FRAME 0'),64,'internal')
    def fixture(self,r):
        for w in (64,80):
            for m in v.MODES:
                (r/f'{m}-{w}.log').write_text(log(w,m))
                for f in range(4):(r/f'{m}-{w}-{f}.f32').write_bytes(bytes([int(w==64 and m!='plain')])*(w*2*128*16))
    def test_positive_report(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d);self.fixture(r);v.main(r);p=json.loads((r/'parity.json').read_text());self.assertEqual((p['status'],p['full_frame_pairs'],p['actual_model_jobs']),('passed',8,36));self.assertFalse(list(r.glob('*.f32')))
    def test_failure_retains_all_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d);self.fixture(r);(r/'internal-64-0.f32').write_bytes(b'\x02'*(64*2*128*16));(r/'internal-80.log').write_text(log(80,'internal').replace(v.BYPASS,v.SCHEDULE,1))
            with self.assertRaises(ValueError):v.main(r)
            p=json.loads((r/'parity.json').read_text());self.assertEqual((p['status'],p['full_frame_pairs'],len(p['rows']),len(p['errors'])),('failed',7,8,2));self.assertNotIn('actual_model_jobs',p);self.assertEqual(len(list(r.glob('*.f32'))),24)
if __name__=='__main__':unittest.main(verbosity=2)
