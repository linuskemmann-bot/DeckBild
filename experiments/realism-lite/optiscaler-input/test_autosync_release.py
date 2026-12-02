import base64,hashlib,json,os,tempfile,unittest,urllib.error,sys
from pathlib import Path
from unittest.mock import patch
root=Path(sys.argv.pop(1)).resolve()
sys.path[:0]=[str(root/'py_modules'),str(root/'tests'),str(root)]
from game_observation import reduce
from test_game_observation import A,B,L,S
from observation_sync import ObservationOutbox,LabConnection,REPO,REPO_ID,FOLDER,encode
from test_transitions import TransitionTests,main

def report():return reduce(('\n'.join((A,B,L,S))+'\n').encode())
class Fake(LabConnection):
    def __init__(self):self.connected=True;self.files={};self.calls=[];self.private=True;self.id=REPO_ID;self.fail=False
    def config(self):return {'repo':REPO,'token':'test_only_not_real'} if self.connected else None
    def request(self,cfg,method,suffix='',data=None):
        self.calls.append((method,suffix))
        if self.fail:raise TimeoutError()
        if not suffix:return {'id':self.id,'private':self.private,'visibility':'private' if self.private else 'public','full_name':REPO,'default_branch':'main'}
        path=suffix.split('?')[0]
        if method=='GET':
            if path not in self.files:raise urllib.error.HTTPError('',404,'',None,None)
            return {'type':'file','content':base64.b64encode(self.files[path]).decode()}
        raw=base64.b64decode(data['content']);self.files[path]=raw
        return {'content':{'path':path.removeprefix('/contents/'),'sha':hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()}}
class SyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.settings=Path(self.tmp.name)/'DeckBild';self.settings.mkdir();self.box=ObservationOutbox(self.settings);self.fake=Fake();self.box.sync=self.fake
    def test_roundtrip(self):
        key=self.box.enqueue(report());self.assertEqual(len(self.box.pending()),1)
        self.fake.connected=False;self.assertEqual(self.box.send_one(key),'waiting_connection');self.assertEqual(self.fake.calls,[])
        self.fake.connected=True;self.fake.fail=True
        with self.assertRaises(TimeoutError):self.box.send_one(key)
        self.box=ObservationOutbox(self.settings);self.box.sync=self.fake;self.fake.fail=False
        self.assertEqual(self.box.send_one(key),'uploaded');self.assertEqual(self.box.enqueue(report()),key);self.assertEqual(self.box.send_one(key),'uploaded');self.assertEqual(len(self.fake.files),1);self.assertEqual(self.box.pending(),[])
        self.assertEqual(next(iter(self.fake.files)),FOLDER+key+'.json');self.assertEqual(next(iter(self.fake.files.values())),encode(report()))
    def test_public_and_identity_denied(self):
        k=self.box.enqueue(report());self.fake.private=False
        with self.assertRaises(ValueError):self.box.send_one(k)
        self.fake.private=True;self.fake.id=999
        with self.assertRaises(ValueError):self.box.send_one(k)
        self.assertFalse(any(m=='PUT' for m,_ in self.fake.calls))
    def test_receipt_recovery(self):
        k=self.box.enqueue(report());self.fake.files[FOLDER+k+'.json']=encode(report());self.assertEqual(self.box.send_one(k),'uploaded');self.assertFalse(any(m=='PUT' for m,_ in self.fake.calls))
    def test_conflict_and_modified_queue(self):
        k=self.box.enqueue(report());self.fake.files[FOLDER+k+'.json']=b'other'
        with self.assertRaises(ValueError):self.box.send_one(k)
        self.assertEqual(len(self.box.pending()),1);self.box.pending()[0].write_bytes(b'{}')
        with self.assertRaises(ValueError):self.box.send_one(k)
    def test_strict_report(self):
        for change in (lambda r:r.update(token='secret'),lambda r:r.update(runtime_approved=True),lambda r:r['samples']['actual_fsr_before_dispatch'][0].update(secret='/home/deck'),lambda r:r.update(full_sample_coverage=True)):
            r=report();change(r)
            with self.assertRaises(ValueError):self.box.enqueue(r)
    def test_readonly_lab_credentials(self):
        d=self.settings.parent/'DeckBild Lab';d.mkdir();p=d/'private-upload.json';p.write_text(json.dumps({'repo':REPO,'token':'ghu_test_only_fake_token'}));p.chmod(0o600);s=LabConnection(self.settings);self.assertTrue(s.config());before=p.read_bytes();self.assertEqual(s.config()['repo'],REPO);self.assertEqual(p.read_bytes(),before);p.chmod(0o644);self.assertIsNone(s.config());p.chmod(0o600);p.write_text(json.dumps({'repo':'public/repo','token':'ghu_test_only_fake_token'}));self.assertIsNone(s.config())
    def test_symlink_and_hardlink_rejected(self):
        d=self.settings.parent/'DeckBild Lab';d.mkdir();other=d/'other';other.write_text(json.dumps({'repo':REPO,'token':'ghu_test_only_fake_token'}));other.chmod(0o600);p=d/'private-upload.json';p.symlink_to(other);self.assertIsNone(LabConnection(self.settings).config());p.unlink();os.link(other,p);self.assertIsNone(LabConnection(self.settings).config())
    def test_invalid_confirmation(self):
        k=self.box.enqueue(report());original=self.fake.request
        def req(cfg,method,suffix='',data=None):
            result=original(cfg,method,suffix,data)
            if method=='PUT':result['content']['sha']='wrong'
            return result
        self.fake.request=req
        with self.assertRaises(ValueError):self.box.send_one(k)
        self.assertEqual(len(self.box.pending()),1)
        self.fake.request=original;self.assertEqual(self.box.send_one(k),'uploaded')
    def test_worker_actual_submit(self):
        with patch.object(main.Plugin,'_read',return_value={}),patch.object(main.Plugin,'_observation_box',return_value=self.box),patch.object(main.Plugin,'_observation_export',return_value=report()),patch.object(main.runtime,'processes',return_value=[]):
            self.fake.connected=False
            plugin=main.Plugin()
            self.assertEqual(plugin._observation_submit('292030',True)['upload_state'],'idle')
            self.assertEqual(len(self.box.pending()),0)
            self.box.enqueue(report()) # legacy already persisted receipt
            r=plugin._observation_submit('292030',True);self.assertEqual(r['upload_state'],'waiting_connection');self.assertEqual(r['pending'],1)
            self.fake.connected=True
            r=plugin._observation_submit('292030',True);self.assertEqual(r['upload_state'],'uploaded');self.assertEqual(r['uploaded'],1)
            self.assertEqual(len(self.fake.files),1)
    def test_no_diagnosis_no_upload(self):
        with patch.object(main.Plugin,'_read',return_value={}),patch.object(main.Plugin,'_observation_box',return_value=self.box),patch.object(main.Plugin,'_observation_export',side_effect=ValueError('not enabled')),patch.object(main.runtime,'processes',return_value=[]):
            self.assertEqual(main.Plugin()._observation_submit('292030',True)['upload_state'],'idle');self.assertFalse(self.fake.calls)
if __name__=='__main__':unittest.main(verbosity=2)
