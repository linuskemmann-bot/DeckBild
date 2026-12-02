"""Test the actual candidate backend in a disposable game/library fixture.
Real passive DLL, simulated original support files and installer provisioning.
No game launch, no device/runtime approval.
"""
import sys,unittest,shutil,configparser
from pathlib import Path
from unittest.mock import patch

root=Path(sys.argv.pop(1)).resolve()
sys.path[:0]=[str(root/'tests'),str(root),str(root/'py_modules')]
from test_transitions import TransitionTests,INI,main,library,files
from realism_pin import ID,DLL_SHA,ORIGIN

class Observation(TransitionTests):
    appid='292030'
    def setUp(self):
        super().setUp()
        base=self.patcher.library.version_dir(self.entry.id)/library.FILES_DIRNAME
        (base/'OptiScaler.ini').write_bytes(INI+b'\n[Log]\nLogToFile=false\nLogLevel=1\nSingleFile=false\nLogFileName=original.log\n')
        entry=library.Installed(ID,'realism','0.9.5','20261116','0.9',ORIGIN,DLL_SHA,'experimental')
        candidate=self.patcher.library.version_dir(entry.id)/library.FILES_DIRNAME
        shutil.copytree(base,candidate)
        shutil.copyfile(root/'realism/OptiScaler.dll',candidate/'OptiScaler.dll')
        files.write_json(candidate.parent/library.ENTRY_FILENAME,library.entry_json(entry))
        p=patch('realism_install.ensure',return_value=ID)
        p.start();self.addCleanup(p.stop)
    def read_log(self):
        p=configparser.RawConfigParser()
        p.optionxform=str
        p.read_string((self.target/'OptiScaler.ini').read_text(encoding='utf-8-sig'))
        return {k:p.get('Log',k) for k in main.OBSERVATION_LOG}
    def activate(self,scale,options):
        x=self.plugin._apply(self.appid,scale,'off',options,None,ID)
        self.assertTrue(x['files_ready'])
        self.plugin._finish(self.appid,x['launch'])
        self.assertEqual(self.read_log(),main.OBSERVATION_LOG)
        self.assertEqual(x['launch'].count('DECKBILD_REALISM_INSPECT=1'),1)
        self.assertFalse(any(k in x['launch'] for k in ('DECKBILD_REALISM_AUTO_MODEL=', 'DECKBILD_REALISM_GPU_TIMING=', 'DECKBILD_REALISM_NATIVE_STAGE=', 'DECKBILD_REALISM_PREVIEW_SDR=')))
        return x
    def test_roundtrip(self):
        orig=self.apply('fsr3','off',self.original);before=self.read_log()
        a=self.activate('fsr3',orig);self.assertEqual(a['observation_log_before'],before)
        b=self.activate('fsr3',a['launch']);self.assertEqual(b['observation_log_before'],before)
        off=self.apply('fsr3','off',b['launch']);self.assertEqual(self.read_log(),before)
        self.assertNotIn('DECKBILD_REALISM_INSPECT',off);self.reset(off)
    def test_reject(self):
        for scale,fg,appid in [('stock','off',self.appid),('xess','off',self.appid),('fsr3','xe',self.appid),('fsr3','off','42')]:
            with self.assertRaises(ValueError):self.plugin._apply(appid,scale,fg,self.original,None,ID)
        self.assertFalse(self.profile.exists())
    def test_external_change(self):
        orig=self.apply('fsr3','off',self.original);a=self.activate('fsr3',orig)
        conf=self.target/'OptiScaler.ini';conf.write_text(conf.read_text().replace('LogLevel=2','LogLevel=4'))
        with self.assertRaisesRegex(ValueError,'extern geändert'):self.plugin._apply(self.appid,'fsr3','off',a['launch'])
        self.assertEqual(self.read_log()['LogLevel'],'4')
    def test_duplicate(self):
        sample=INI+b'\n[Log]\nLogToFile=false\nLogLevel=1\nLogLevel=2\nSingleFile=false\nLogFileName=original.log\n'
        with self.assertRaises(ValueError):main.observation_log(sample,enable=True)

if __name__=='__main__':
    suite=unittest.TestSuite(Observation(n) for n in ('test_roundtrip','test_reject','test_external_change','test_duplicate'))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(not result.wasSuccessful())
