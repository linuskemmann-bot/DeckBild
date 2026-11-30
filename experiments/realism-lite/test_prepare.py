import importlib.util
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('prepare', Path(__file__).with_name('prepare-vkbasalt.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Profiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.src = self.root/'source.fx'
        self.src.write_text('uniform float Strength < > = 0.35;')
        self.dest = self.root/'profiles'

    def generate(self, appid='292030', preset='lite', sdr=True):
        return m.prepare(self.src, self.dest, appid, preset, sdr)

    def test_presets_and_idempotence(self):
        for name, strength in m.PRESETS.items():
            with self.subTest(preset=name):
                launch = self.generate(preset=name)
                folder = self.dest/'292030'/name
                self.assertIn('> = '+strength+';', (folder/'DeckBildRealismLite.fx').read_text())
                self.assertIn('effects = realism', (folder/'vkBasalt.conf').read_text())
                self.assertEqual(launch.count('%command%'), 1)
                self.assertEqual(launch, self.generate(preset=name))

    def test_require_sdr(self):
        with self.assertRaises(ValueError): self.generate(sdr=False)
        self.assertFalse(self.dest.exists())

    def test_invalid_appid(self):
        for appid in ('../etc', '0', 'a', '1\n2'):
            with self.assertRaises(ValueError): self.generate(appid=appid)
        self.assertFalse(self.dest.exists())

    def test_different_file_not_overwritten(self):
        self.generate()
        path = self.dest/'292030/lite/vkBasalt.conf'
        path.write_text('foreign content')
        with self.assertRaises(ValueError): self.generate()
        self.assertEqual(path.read_text(), 'foreign content')

    def test_bad_template(self):
        self.src.write_text('invalid')
        with self.assertRaises(ValueError): self.generate()
        self.assertFalse(self.dest.exists())

    def test_profile_symlink(self):
        self.dest.mkdir()
        (self.dest/'292030').symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError): self.generate()
        self.assertFalse((self.root/'lite').exists())

    def test_isolation(self):
        a, b = self.generate(), self.generate(appid='1174180')
        self.assertNotEqual(a,b)
        self.assertTrue((self.dest/'1174180/lite/vkBasalt.conf').is_file())

    def test_log_symlink(self):
        self.generate()
        (self.dest/'292030/lite/vkBasalt.log').symlink_to(self.src)
        with self.assertRaises(ValueError): self.generate()


if __name__ == '__main__': unittest.main()
