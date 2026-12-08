"""Verify physical-device flashing guards without accessing USB hardware."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/flash-husky.sh'


class FlashGuards(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.out = self.root / 'output'
        self.out.mkdir()
        for name in ['android-info.txt', 'boot.img', 'system.img', 'vendor.img']:
            (self.out / name).touch()
        self.metadata('aosp_husky')
        self.log = self.root / 'fastboot.log'
        fake = self.root / 'fastboot'
        fake.write_text('''#!/usr/bin/env python3
import os, sys
from pathlib import Path
a=sys.argv[1:]
with Path(os.environ['FAKE_LOG']).open('a') as f: f.write(' '.join(a)+'\\n')
if a == ['devices']: print('TEST_SERIAL\\tfastboot')
elif 'getvar' in a:
    key=a[-1]
    values={'product':os.environ.get('FAKE_PRODUCT','husky'),
            'unlocked':os.environ.get('FAKE_UNLOCKED','yes'),
            'version-bootloader':'test', 'version-baseband':'test'}
    print('(bootloader) '+key+': '+values[key], file=sys.stderr)
elif a == ['-s','TEST_SERIAL','flashall','-w']: pass
else: sys.exit(99)
''')
        fake.chmod(0o755)
        self.env = dict(os.environ, PATH=str(self.root) + ':' + os.environ['PATH'],
                        FAKE_LOG=str(self.log))

    def metadata(self, product):
        (self.out / 'causality-build.json').write_text(json.dumps(
            dict(product=product, build_id='BP1A.250505.005.B1')))

    def run_flash(self, *args):
        return subprocess.run(['bash', str(SCRIPT), 'TEST_SERIAL', str(self.out), *args],
                              env=self.env, capture_output=True, text=True)

    def assert_no_write(self):
        log = self.log.read_text() if self.log.exists() else ''
        self.assertNotIn('flashall', log)
        self.assertNotIn('flashing unlock', log)

    def test_default_only_reads(self):
        result = self.run_flash()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_no_write()

    def test_wrong_model_rejected(self):
        self.env['FAKE_PRODUCT'] = 'shiba'
        self.assertNotEqual(self.run_flash('--execute', '--erase-user-data',
                                          '--baseline-reviewed').returncode, 0)
        self.assert_no_write()

    def test_locked_bootloader_rejected(self):
        self.env['FAKE_UNLOCKED'] = 'no'
        self.assertNotEqual(self.run_flash().returncode, 0)
        self.assert_no_write()

    def test_emulator_build_rejected_before_usb(self):
        self.metadata('sdk_phone64_x86_64')
        self.assertNotEqual(self.run_flash().returncode, 0)
        self.assertFalse(self.log.exists())

    def test_execution_requires_both_acknowledgements(self):
        for args in [('--execute',), ('--execute', '--erase-user-data'),
                     ('--execute', '--baseline-reviewed')]:
            self.assertNotEqual(self.run_flash(*args).returncode, 0)
            self.assert_no_write()

    def test_explicit_execution_preserves_target_serial(self):
        result = self.run_flash('--execute', '--erase-user-data', '--baseline-reviewed')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('-s TEST_SERIAL flashall -w', self.log.read_text())


if __name__ == '__main__':
    unittest.main()
