import hashlib,json,runpy,tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
M=runpy.run_path(str(Path(__file__).with_name('nr-reference-compare.py')))
class Tests(unittest.TestCase):
    def test_metrics(self):
        x=np.full((64,64,3),.3,'f4');y=x.copy();y[:32]+=.1
        self.assertAlmostEqual(M['metrics'](x,y,y)['rgb_error_reduction'],1.)
        self.assertAlmostEqual(M['metrics'](x,y,y)['edit_projection'],1.)
        self.assertAlmostEqual(M['metrics'](x,y,x)['rgb_error_reduction'],0.)
        with self.assertRaises(ValueError):M['metrics'](x,x,x)
        with self.assertRaises(ValueError):M['metrics'](x,y,y[:32])
    def test_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);x=np.full((64,64,3),80,'u1');y=x.copy();y[:32]+=20
            records={}
            for n,v in [('source',x),('reference',y),('candidate',y)]:
                p=root/(n+'.png');Image.fromarray(v).save(p);records[n]={'name':p.name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
            pair=dict(scene_id='one',asset_family='fixture-one',split='holdout',**records)
            manifest=dict(schema=1,encoding='sRGB8',same_frame_verified=True,reference_kind='synthetic_fixture',pairs=[pair])
            p=root/'manifest.json'
            def evaluate():
                p.write_text(json.dumps(manifest));return M['evaluate'](root,p)
            r=evaluate();self.assertFalse(r['actual_nr_comparison']);self.assertEqual(r['holdout_count'],1)
            manifest['reference_kind']='original_nr'
            with self.assertRaises(PermissionError):evaluate()
            manifest['reference_kind']='synthetic_fixture';manifest['pairs'].append(dict(pair,scene_id='two',split='development'))
            with self.assertRaises(ValueError):evaluate()
            manifest['pairs']=[pair];manifest['same_frame_verified']=False
            with self.assertRaises(ValueError):evaluate()
            manifest['same_frame_verified']=True;pair['source']['sha256']='0'*64
            with self.assertRaises(ValueError):evaluate()
if __name__=='__main__':unittest.main()
