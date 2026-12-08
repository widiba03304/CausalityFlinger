import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('system_app_sync', ROOT / 'scripts/sync-system-app.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class SystemAppSyncTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.source = Path(self.temp.name)
        (self.source / 'build').mkdir()
        (self.source / 'build/envsetup.sh').write_text('# fixture\n')
        for path in module.PRODUCTS.values():
            target = self.source / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text('# original product\n')
        image = self.source / module.GSI_IMAGE_BP
        image.parent.mkdir(parents=True, exist_ok=True)
        image.write_text('android_system_image {\n    name: "aosp_system_image",\n'
                         '    deps: [\n        "Settings",\n    ],\n}\n')

    def tearDown(self):
        self.temp.cleanup()

    def sync(self, product='emulator'):
        with contextlib.redirect_stdout(io.StringIO()):
            module.sync(self.source, product)

    def test_repeat_sync_preserves_mtime_and_unrelated_files(self):
        destination = self.source / 'packages/apps/CausalityAgent'
        destination.mkdir(parents=True)
        unrelated = destination / 'local-note.txt'
        unrelated.write_text('keep')
        cache = self.source / 'out/cache-marker'
        cache.parent.mkdir()
        cache.write_text('keep build cache')
        self.sync()
        manifest = destination / 'AndroidManifest.xml'
        product = self.source / module.PRODUCTS['emulator']
        before = (manifest.stat().st_mtime_ns, product.stat().st_mtime_ns)
        self.sync()
        self.assertEqual(before, (manifest.stat().st_mtime_ns, product.stat().st_mtime_ns))
        self.assertEqual(1, product.read_text().count(module.INHERIT))
        self.assertEqual('keep', unrelated.read_text())
        self.assertEqual('keep build cache', cache.read_text())
        self.assertFalse((destination / 'build').exists())
        bridge = self.source / 'packages/apps/CausalityAutomationBridge'
        self.assertTrue((bridge / 'AndroidManifest.xml').is_file())
        self.assertFalse((bridge / 'build').exists())

    def test_product_selection_is_scoped(self):
        self.sync('husky')
        self.assertIn(module.INHERIT, (self.source / module.PRODUCTS['husky']).read_text())
        self.assertNotIn(module.INHERIT, (self.source / module.PRODUCTS['emulator']).read_text())

    def test_gsi_includes_apps_without_changing_device_products(self):
        self.sync('gsi')
        self.assertIn(module.INHERIT, (self.source / module.PRODUCTS['gsi']).read_text())
        image = self.source / module.GSI_IMAGE_BP
        before = image.read_text()
        for name in module.GSI_APPS:
            self.assertEqual(1, before.count('"' + name + '"'))
        self.assertIn('"Settings"', before)
        stamp = image.stat().st_mtime_ns
        self.sync('gsi')
        self.assertEqual(before, image.read_text())
        self.assertEqual(stamp, image.stat().st_mtime_ns)
        for product in ['emulator', 'husky']:
            self.assertNotIn(module.INHERIT, (self.source / module.PRODUCTS[product]).read_text())

    def test_arm64_stages_native_and_keeps_unchanged_output(self):
        self.sync('gsi')
        target = self.source / 'packages/apps/CausalityAgent/native-prebuilt/arm64-v8a/libcausality_llama.so'
        self.assertEqual((ROOT / 'system_app/build/native/arm64-v8a/libcausality_llama.so').read_bytes(), target.read_bytes())
        stamp = target.stat().st_mtime_ns
        self.sync('gsi')
        self.assertEqual(stamp, target.stat().st_mtime_ns)

    def test_missing_arm64_native_fails_before_staging(self):
        with patch.object(module, 'ROOT', self.source / 'missing-workspace'):
            with self.assertRaisesRegex(ValueError, 'Build local JNI first'):
                self.sync('gsi')
        self.assertFalse((self.source / 'packages').exists())

    def test_missing_product_fails_before_staging(self):
        (self.source / module.PRODUCTS['emulator']).unlink()
        with self.assertRaises(ValueError):
            self.sync()
        self.assertFalse((self.source / 'packages').exists())


if __name__ == '__main__':
    unittest.main()
