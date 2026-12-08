"""Exercise installation guards and partition/mode ordering without USB access."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/flash-android16-gsi.py'
spec = importlib.util.spec_from_file_location('flash_android16_gsi', SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class FakeUSB:
    serial = '38031FDJG005TQ'

    def __init__(self, images, public_key):
        self.images = images
        self.public_key = module.sha256(public_key)
        self.mode = 'android'
        self.snapshot = 'none'
        self.slot = 'a'
        self.uploads = {}
        self.writes = []
        self.system_error = None
        self.corrupt_transfer = False
        self.properties = {'ro.product.vendor.device': 'husky',
                           'ro.build.id': 'CP1A.260305.018',
                           'ro.vendor.build.id': 'CP1A.260305.018',
                           'ro.boot.slot_suffix': '_a', 'ro.boot.flash.locked': '0',
                           'ro.bootloader': 'ripcurrent-16.4-14540574',
                           'gsm.version.baseband': 'g5300i-251202-260127-B-14784800'}

    def prop(self, name):
        return self.properties[name]

    def adb(self, *args, **kwargs):
        if args == ('shell', 'dumpsys', 'battery'):
            return 'Current Battery Service state:\n  level: 95\n', 0
        if args == ('reboot', 'fastboot'):
            self.mode = 'fastbootd'
            return '', 0
        raise AssertionError(args)

    def upload(self, local, remote):
        self.uploads[remote] = 'f' * 64 if self.corrupt_transfer else module.sha256(local)

    def remote(self, args, **kwargs):
        if args[0] == 'mkdir':
            return '', 0
        if args[0] == 'sha256sum':
            path = args[1]
            if path.endswith('/adbkey.pub'):
                digest = self.public_key
            elif path == self.images['recovery']['usb_host_recovery_zip']:
                digest = self.images['recovery']['usb_host_recovery_zip_sha256']
            else:
                digest = self.uploads[path]
            return digest + '  ' + path, 0
        raise AssertionError(args)

    def getvar(self, name):
        return {'product': 'husky', 'unlocked': 'yes', 'current-slot': self.slot,
                'is-userspace': 'yes' if self.mode == 'fastbootd' else 'no',
                'snapshot-update-status': self.snapshot,
                'version-bootloader': 'ripcurrent-16.4-14540574',
                'version-baseband': 'g5300i-251202-260127-B-14784800'}[name]

    def fastboot(self, *args, **kwargs):
        if args == ('reboot', 'bootloader'):
            self.mode = 'bootloader'
        elif args == ('reboot', 'fastboot'):
            self.mode = 'fastbootd'
        elif args == ('reboot',):
            self.mode = 'android'
            self.properties.update({'ro.build.id': 'BP4A.251205.006',
                                    'ro.build.version.release': '16',
                                    'ro.product.cpu.abi': 'arm64-v8a',
                                    'sys.boot_completed': '1'})
        elif 'flash' in args:
            partition = args[args.index('flash') + 1]
            if partition == 'vbmeta_a':
                assert self.mode == 'bootloader'
                assert '--disable-verity' in args and '--disable-verification' in args
            elif partition == 'system_a':
                assert self.mode == 'fastbootd'
                if self.system_error:
                    error, self.system_error = self.system_error, None
                    return error, 1
            else:
                raise AssertionError('Unexpected partition write: ' + partition)
            self.writes.append((partition, self.mode))
        elif args == ('delete-logical-partition', 'product_a'):
            assert self.mode == 'fastbootd'
            self.writes.append(('delete product_a', self.mode))
        elif args == ('-w',):
            assert self.mode == 'fastbootd'
            self.writes.append(('userdata', self.mode))
        else:
            raise AssertionError(args)
        return '', 0


class GsiFlashGuards(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.artifacts = self.root / 'artifacts/pixel-device'
        self.artifacts.mkdir(parents=True)
        self.key = self.root / 'system_app/local/usb-host-adbkey.pub'
        self.key.parent.mkdir(parents=True)
        self.key.write_text('public fixture key only\n')
        self.root_patch = patch.object(module, 'ROOT', self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)
        self.image = self.root / 'system.img'
        self.image.write_bytes(b'synthetic image fixture')
        digest = module.sha256(self.image)
        self.payload = dict(state='payload_inspection_passed_vintf_and_boot_pending',
                            build=dict(product='aosp_arm64', android_version='16',
                                       architecture='arm64', build_id='BP4A.251205.006'),
                            image=str(self.image), sha256=digest,
                            native_arm64_trace_present=True, usb_host_public_key_matches=True,
                            agent_privileged_permissions_verified=True,
                            packages={name: {} for name in ['CausalityAgent',
                                      'CausalityAutomationBridge', 'CausalityAgentPowerShortcut',
                                      'CausalityAgentPowerEntry']})
        self.vintf = dict(state='compatible', image_sha256=digest,
                          check_profile='gsi_vts_android16', standard_framework_checks_enabled=True,
                          actual_kernel_config_included=True, captured_vendor_apex_included=True)
        self.policy = dict(state='compatible', image_sha256=digest,
                           actual_kernel_policyvers_included=True, vendor_cil_snapshot_included=True)
        self.recovery = dict(usb_host_copy_verified=True, build_id='CP1A.260305.018',
                             usb_host_recovery_zip='/recovery/stock.zip',
                             usb_host_recovery_zip_sha256='a' * 64)
        vbmeta = bytearray(4096)
        vbmeta[:4] = b'AVB0'
        vbmeta[4:8] = (1).to_bytes(4, 'big')
        vbmeta[120:124] = (3).to_bytes(4, 'big')
        (self.artifacts / 'gsi-vbmeta.img').write_bytes(vbmeta)
        self.write('android16-image-inspection.json', self.payload)
        self.write('android16-vintf-check.json', self.vintf)
        self.write('android16-sepolicy-check.json', self.policy)
        self.write('recovery-stock.json', self.recovery)
        (self.artifacts.parent / 'aosp-build-status.json').write_text(json.dumps(
            dict(state='complete', returncode=0, arguments=['gsi', '/source'])))

    def write(self, name, value):
        (self.artifacts / name).write_text(json.dumps(value))

    def installer(self):
        images = module.validate_images(self.artifacts)
        host = FakeUSB(images, self.key)
        installer = module.Installer(host, images, self.artifacts / 'journal.json')
        return host, installer

    def test_running_build_is_rejected(self):
        (self.artifacts.parent / 'aosp-build-status.json').write_text(json.dumps(dict(state='running')))
        with self.assertRaises(ValueError):
            module.validate_images(self.artifacts)

    def test_emulator_or_wrong_os_image_is_rejected(self):
        for key, value in [('product', 'sdk_phone64_x86_64'), ('architecture', 'x86_64'),
                           ('android_version', '15')]:
            with self.subTest(key=key):
                original = self.payload['build'][key]
                self.payload['build'][key] = value
                self.write('android16-image-inspection.json', self.payload)
                with self.assertRaises(ValueError):
                    module.validate_images(self.artifacts)
                self.payload['build'][key] = original

    def test_modified_image_cannot_reuse_old_validation(self):
        self.image.write_bytes(b'changed after inspection')
        with self.assertRaises(ValueError):
            module.validate_images(self.artifacts)

    def test_agent_privileged_allowlist_must_be_verified_in_image(self):
        self.payload['agent_privileged_permissions_verified'] = False
        self.write('android16-image-inspection.json', self.payload)
        with self.assertRaises(ValueError):
            module.validate_images(self.artifacts)

    def test_vintf_kernel_and_apex_evidence_are_required(self):
        for key, value in [('state', 'failed'), ('actual_kernel_config_included', False),
                           ('captured_vendor_apex_included', False),
                           ('check_profile', 'unchecked'), ('standard_framework_checks_enabled', False)]:
            with self.subTest(key=key):
                original = self.vintf[key]
                self.vintf[key] = value
                self.write('android16-vintf-check.json', self.vintf)
                with self.assertRaises(ValueError):
                    module.validate_images(self.artifacts)
                self.vintf[key] = original

    def test_success_only_writes_system_and_vbmeta_in_correct_modes(self):
        host, installer = self.installer()
        installer.install()
        self.assertEqual([('vbmeta_a', 'bootloader'), ('system_a', 'fastbootd'),
                          ('userdata', 'fastbootd')], host.writes)
        self.assertTrue(installer.state['boot_verified'])
        self.assertEqual('boot_verified_app_tests_pending', installer.state['state'])

    def test_split_policy_compilation_is_required(self):
        self.policy['state'] = 'failed'
        self.write('android16-sepolicy-check.json', self.policy)
        with self.assertRaises(ValueError):
            module.validate_images(self.artifacts)

    def test_reviewed_fastbootd_timeout_continues_without_repeating_vbmeta(self):
        host, original = self.installer()
        host.mode = 'fastbootd'
        original.state.update(state='failed_requires_inspection', partitions_write_attempted=True,
                              partitions_written=['vbmeta_a'],
                              error='Rebooting into fastboot OKAY\n< waiting for ' + host.serial + '>',
                              events=[dict(stage='returning_to_fastbootd'), dict(stage='failed_requires_inspection')])
        original.journal.write_text(json.dumps(original.state))
        directory = '/home/minjaekim/CausalityFlinger-device/android16-gsi/' + original.images['sha256'][:20]
        host.uploads[directory + '/system.img'] = original.images['sha256']
        host.uploads[directory + '/vbmeta.img'] = original.images['vbmeta_sha256']
        resumed, directory = module.Installer.resume_reviewed_fastbootd_transition(host, original.images, original.journal)
        resumed.finish_system_install(directory)
        self.assertEqual([('system_a', 'fastbootd'), ('userdata', 'fastbootd')], host.writes)
        self.assertTrue(resumed.state['boot_verified'])

    def test_reviewed_continuation_rejects_other_partial_writes(self):
        host, original = self.installer()
        original.state.update(state='failed_requires_inspection', partitions_write_attempted=True,
                              partitions_written=['vbmeta_a', 'system_a'])
        original.journal.write_text(json.dumps(original.state))
        with self.assertRaises(ValueError):
            module.Installer.resume_reviewed_fastbootd_transition(host, original.images, original.journal)
        self.assertEqual([], host.writes)

    def test_same_build_update_preserves_userdata(self):
        host, installer = self.installer()
        host.mode = 'fastbootd'
        installer.state.update(boot_verified=True, boot_properties={
            'ro.build.id': 'BP4A.251205.006', 'ro.build.version.release': '16',
            'ro.vendor.build.id': 'CP1A.260305.018'})
        directory = '/home/minjaekim/CausalityFlinger-device/android16-gsi/' + installer.images['sha256'][:20]
        installer.finish_system_install(directory, erase_user_data=False)
        self.assertEqual([('system_a', 'fastbootd')], host.writes)
        self.assertTrue(installer.state['userdata_preserved_for_update'])

    def test_userdata_preservation_rejects_unverified_prior_os_before_writes(self):
        host, installer = self.installer()
        with self.assertRaises(ValueError):
            installer.finish_system_install('/unused', erase_user_data=False)
        self.assertEqual([], host.writes)

    def test_split_policy_proof_cannot_be_reused_for_another_image(self):
        self.policy['image_sha256'] = 'f' * 64
        self.write('android16-sepolicy-check.json', self.policy)
        with self.assertRaises(ValueError):
            module.validate_images(self.artifacts)

    def test_changed_firmware_stops_before_writes(self):
        host, installer = self.installer()
        host.properties['ro.bootloader'] = 'different firmware'
        with self.assertRaises(ValueError):
            installer.install()
        self.assertEqual([], host.writes)

    def test_wrong_fastboot_slot_stops_before_writes(self):
        host, installer = self.installer()
        host.slot = 'b'
        with self.assertRaises(ValueError):
            installer.install()
        self.assertEqual([], host.writes)

    def test_active_ota_stops_before_vbmeta_or_system_changes(self):
        host, installer = self.installer()
        host.snapshot = 'merging'
        with self.assertRaises(ValueError):
            installer.install()
        self.assertEqual([], host.writes)

    def test_corrupt_transfer_stops_before_device_reboot(self):
        host, installer = self.installer()
        host.corrupt_transfer = True
        with self.assertRaises(ValueError):
            installer.install()
        self.assertEqual([], host.writes)
        self.assertEqual('android', host.mode)

    def test_changed_host_key_stops_before_device_reboot(self):
        host, installer = self.installer()
        host.public_key = 'f' * 64
        with self.assertRaises(ValueError):
            installer.install()
        self.assertEqual([], host.writes)
        self.assertEqual('android', host.mode)

    def test_product_release_only_follows_actual_space_error(self):
        host, installer = self.installer()
        host.system_error = 'remote: Not enough space to resize partition'
        installer.install()
        self.assertEqual([('vbmeta_a', 'bootloader'), ('delete product_a', 'fastbootd'),
                          ('system_a', 'fastbootd'), ('userdata', 'fastbootd')], host.writes)

    def test_unrelated_flash_failure_never_deletes_product_or_wipes(self):
        host, installer = self.installer()
        host.system_error = 'USB transfer failed'
        with self.assertRaises(RuntimeError):
            installer.install()
        self.assertEqual([('vbmeta_a', 'bootloader')], host.writes)
        with self.assertRaises(ValueError):
            module.Installer(host, installer.images, installer.journal)

    def test_host_storage_error_never_releases_a_phone_partition(self):
        host, installer = self.installer()
        host.system_error = 'Not enough space on host to read the transfer buffer'
        with self.assertRaises(RuntimeError):
            installer.install()
        self.assertEqual([('vbmeta_a', 'bootloader')], host.writes)

    def test_execution_requires_data_erase_flag_before_any_image_or_usb_access(self):
        result = subprocess.run(['python3', str(SCRIPT), '--execute'], capture_output=True, text=True)
        self.assertEqual(2, result.returncode)
        self.assertIn('erase flag', result.stderr)


if __name__ == '__main__':
    unittest.main()
