#!/usr/bin/env python3
"""Install a verified Android 16 GSI through the existing USB-host SSH connection."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse
import datetime
import hashlib
import json
import pathlib
import re
import shlex
import subprocess
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / 'artifacts/pixel-device'
TOOLS = '/home/minjaekim/knowledge_externalization/experiments/01_local_externalization/cache/android-sdk/platform-tools'


def sha256(path):
    value = hashlib.sha256()
    with pathlib.Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(4 * 1024**2), b''):
            value.update(block)
    return value.hexdigest()


def load(path):
    return json.loads(pathlib.Path(path).read_text())


def validate_images(artifacts=ARTIFACTS):
    status = load(artifacts.parent / 'aosp-build-status.json')
    if status.get('state') != 'complete' or status.get('returncode') != 0 or status.get('arguments', [])[:1] != ['gsi']:
        raise ValueError('The GSI build must finish successfully before installation')
    payload = load(artifacts / 'android16-image-inspection.json')
    vintf = load(artifacts / 'android16-vintf-check.json')
    policy = load(artifacts / 'android16-sepolicy-check.json')
    recovery = load(artifacts / 'recovery-stock.json')
    if payload.get('state') != 'payload_inspection_passed_vintf_and_boot_pending':
        raise ValueError('Actual image payload inspection has not passed')
    if vintf.get('state') != 'compatible' or not vintf.get('actual_kernel_config_included') or not vintf.get('captured_vendor_apex_included'):
        raise ValueError('Actual-device VINTF/kernel/APEX verification has not passed')
    if vintf.get('check_profile') != 'gsi_vts_android16' or not vintf.get('standard_framework_checks_enabled'):
        raise ValueError('GSI compatibility verification must retain the standard framework/vendor checks')
    if policy.get('state') != 'compatible' or not policy.get('actual_kernel_policyvers_included') or not policy.get('vendor_cil_snapshot_included'):
        raise ValueError('Actual vendor/system split SELinux policy compilation has not passed')
    meta = payload.get('build', {})
    for key, expected in [('product', 'aosp_arm64'), ('android_version', '16'),
                          ('architecture', 'arm64'), ('build_id', 'BP4A.251205.006')]:
        if meta.get(key) != expected:
            raise ValueError('Incorrect candidate image ' + key)
    image = pathlib.Path(payload['image'])
    actual = sha256(image)
    if payload.get('sha256') != actual or vintf.get('image_sha256') != actual or policy.get('image_sha256') != actual:
        raise ValueError('Image differs from the inspected, compatible image')
    if not payload.get('native_arm64_trace_present') or not payload.get('usb_host_public_key_matches'):
        raise ValueError('Native ARM64 tracing or trusted host key was not verified')
    if not payload.get('agent_privileged_permissions_verified'):
        raise ValueError('Agent privileged permission allowlist has not been verified in the actual image')
    required = {'CausalityAgent', 'CausalityAutomationBridge',
                'CausalityAgentPowerShortcut', 'CausalityAgentPowerEntry'}
    if not required.issubset(payload.get('packages', {})):
        raise ValueError('Required installed project APKs are missing')
    vbmeta = artifacts / 'gsi-vbmeta.img'
    header = vbmeta.read_bytes()
    if (len(header) != 4096 or header[:4] != b'AVB0' or
            int.from_bytes(header[4:8], 'big') != 1 or
            int.from_bytes(header[28:32], 'big') != 0 or
            int.from_bytes(header[112:120], 'big') != 0 or
            int.from_bytes(header[120:124], 'big') != 3):
        raise ValueError('Expected the prepared GSI vbmeta with AVB flags 3')
    if not recovery.get('usb_host_copy_verified') or recovery.get('build_id') != 'CP1A.260305.018':
        raise ValueError('Matching stock recovery image has not been verified on the USB host')
    return dict(payload=payload, image=image, sha256=actual, vbmeta=vbmeta,
                vbmeta_sha256=sha256(vbmeta), recovery=recovery)


class USBHost:
    def __init__(self, alias='minjaekim', serial='38031FDJG005TQ'):
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', alias):
            raise ValueError('Use a configured SSH host alias')
        if serial != '38031FDJG005TQ':
            raise ValueError('This installer is restricted to the reviewed physical device')
        self.alias, self.serial = alias, serial

    def remote(self, args, timeout=30, check=True):
        result = subprocess.run(['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10',
                                 self.alias, shlex.join(['timeout', str(timeout), *map(str, args)])],
                                stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                timeout=timeout + 15)
        if check and result.returncode:
            raise RuntimeError((result.stdout + result.stderr)[-6000:])
        return result.stdout + result.stderr, result.returncode

    def adb(self, *args, timeout=25, check=True):
        return self.remote([TOOLS + '/adb', '-s', self.serial, *args], timeout, check)

    def fastboot(self, *args, timeout=25, check=True):
        return self.remote([TOOLS + '/fastboot', '-s', self.serial, *args], timeout, check)

    def prop(self, name):
        return self.adb('shell', 'getprop', name)[0].strip()

    def getvar(self, name):
        output, _ = self.fastboot('getvar', name, timeout=8)
        match = re.search(r'^(?:\(bootloader\) )?' + re.escape(name) + r':\s*(\S+)', output, re.M)
        if not match:
            raise ValueError('Missing Fastboot variable: ' + name)
        return match.group(1)

    def upload(self, local, remote):
        subprocess.run(['rsync', '-a', '--partial', '--protect-args', '-e',
                        'ssh -o BatchMode=yes -o ConnectTimeout=10', str(local),
                        self.alias + ':' + remote], stdin=subprocess.DEVNULL, check=True)


def check_android_baseline(host):
    expected = {'ro.product.vendor.device': 'husky', 'ro.build.id': 'CP1A.260305.018',
                'ro.vendor.build.id': 'CP1A.260305.018',
                'ro.boot.slot_suffix': '_a', 'ro.boot.flash.locked': '0',
                'ro.bootloader': 'ripcurrent-16.4-14540574'}
    observed = {key: host.prop(key) for key in expected}
    for key, value in expected.items():
        if observed[key] != value:
            raise ValueError('Connected phone baseline changed: ' + key)
    radio = host.prop('gsm.version.baseband')
    if set(filter(None, radio.split(','))) != {'g5300i-251202-260127-B-14784800'}:
        raise ValueError('Connected phone baseband changed')
    observed['gsm.version.baseband'] = radio
    battery = host.adb('shell', 'dumpsys', 'battery')[0]
    level = re.search(r'^\s*level:\s*(\d+)', battery, re.M)
    if not level or int(level.group(1)) < 30:
        raise ValueError('Cannot confirm sufficient phone battery before installation')
    observed['battery_percent'] = int(level.group(1))
    return observed


class Installer:
    def __init__(self, host, images, journal=ARTIFACTS / 'android16-flash-status.json'):
        self.host, self.images, self.journal = host, images, pathlib.Path(journal)
        if self.journal.exists() and load(self.journal).get('partitions_write_attempted'):
            raise ValueError('An earlier flash attempt exists; inspect its journal before any retry')
        self.state = dict(state='preflight', started_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                          serial=host.serial, image_sha256=images['sha256'],
                          partitions_write_attempted=False, partitions_written=[], events=[])

    def record(self, stage, **fields):
        self.state.update(state=stage, **fields)
        self.state['updated_at_utc'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        self.state['events'].append(dict(stage=stage, at=self.state['updated_at_utc']))
        temporary = self.journal.with_suffix('.tmp')
        temporary.write_text(json.dumps(self.state, indent=2) + '\n')
        temporary.replace(self.journal)
        print(stage, flush=True)

    def wait_fastboot(self, userspace, timeout=150):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if self.host.getvar('is-userspace') == ('yes' if userspace else 'no'):
                    return
            except (RuntimeError, ValueError, subprocess.TimeoutExpired):
                pass
            time.sleep(3)
        raise TimeoutError('Device did not reach the expected Fastboot mode')

    def check_fastboot(self, userspace):
        expected = {'product': 'husky', 'unlocked': 'yes', 'current-slot': 'a',
                    'is-userspace': 'yes' if userspace else 'no'}
        for key, value in expected.items():
            if self.host.getvar(key) != value:
                raise ValueError('Fastboot device/mode changed: ' + key)
        if userspace:
            if self.host.getvar('snapshot-update-status') != 'none':
                raise ValueError('An OTA snapshot update is active; no partitions will be written')
        else:
            for key, value in [('version-bootloader', 'ripcurrent-16.4-14540574'),
                               ('version-baseband', 'g5300i-251202-260127-B-14784800')]:
                if self.host.getvar(key) != value:
                    raise ValueError('Fastboot firmware changed: ' + key)

    def install(self):
        self.record('preflight', baseline=check_android_baseline(self.host))
        directory = '/home/minjaekim/CausalityFlinger-device/android16-gsi/' + self.images['sha256'][:20]
        self.host.remote(['mkdir', '-p', directory])
        for name, path, digest in [('system.img', self.images['image'], self.images['sha256']),
                                    ('vbmeta.img', self.images['vbmeta'], self.images['vbmeta_sha256'])]:
            self.record('transferring_' + name)
            self.host.upload(path, directory + '/' + name)
            output, _ = self.host.remote(['sha256sum', directory + '/' + name], timeout=180)
            if output.split()[0] != digest:
                raise ValueError('Transferred image checksum does not match: ' + name)
        recovery = self.images['recovery']
        output, _ = self.host.remote(['sha256sum', recovery['usb_host_recovery_zip']], timeout=180)
        if output.split()[0] != recovery['usb_host_recovery_zip_sha256']:
            raise ValueError('Stock recovery archive changed on the USB host')
        output, _ = self.host.remote(['sha256sum', '/home/minjaekim/.android/adbkey.pub'])
        if output.split()[0] != sha256(ROOT / 'system_app/local/usb-host-adbkey.pub'):
            raise ValueError('USB-host public key changed after image inspection')
        check_android_baseline(self.host)
        self.record('checking_fastbootd_before_writes')
        self.host.adb('reboot', 'fastboot')
        self.wait_fastboot(True)
        self.check_fastboot(True)
        self.host.fastboot('reboot', 'bootloader')
        self.wait_fastboot(False)
        self.check_fastboot(False)
        self.record('flashing_vbmeta_a', partitions_write_attempted=True)
        self.host.fastboot('--disable-verity', '--disable-verification', 'flash', 'vbmeta_a', directory + '/vbmeta.img', timeout=180)
        self.state['partitions_written'].append('vbmeta_a')
        self.record('returning_to_fastbootd')
        self.host.fastboot('reboot', 'fastboot', timeout=150)
        self.wait_fastboot(True)
        self.check_fastboot(True)
        self.finish_system_install(directory)

    @classmethod
    def resume_reviewed_fastbootd_transition(cls, host, images, journal):
        """Continue only a reviewed vbmeta-only attempt already in fastbootd.

        Normal installation still refuses every prior write. This explicit
        recovery entry never repeats vbmeta, mode transitions, or transfers.
        """
        state = load(journal)
        stages = [event['stage'] for event in state.get('events', [])]
        if (state.get('state') != 'failed_requires_inspection' or
                state.get('partitions_written') != ['vbmeta_a'] or
                not state.get('partitions_write_attempted') or
                state.get('serial') != host.serial or
                state.get('image_sha256') != images['sha256'] or
                stages[-2:] != ['returning_to_fastbootd', 'failed_requires_inspection'] or
                'Rebooting into fastboot' not in state.get('error', '') or
                '< waiting for ' + host.serial + '>' not in state.get('error', '')):
            raise ValueError('Journal is not the reviewed vbmeta-only mode-transition timeout')
        instance = cls.__new__(cls)
        instance.host, instance.images = host, images
        instance.journal, instance.state = pathlib.Path(journal), state
        instance.check_fastboot(True)
        directory = '/home/minjaekim/CausalityFlinger-device/android16-gsi/' + images['sha256'][:20]
        recovery = images['recovery']
        expected = [(directory + '/system.img', images['sha256']),
                    (directory + '/vbmeta.img', images['vbmeta_sha256']),
                    (recovery['usb_host_recovery_zip'], recovery['usb_host_recovery_zip_sha256']),
                    ('/home/minjaekim/.android/adbkey.pub', sha256(ROOT / 'system_app/local/usb-host-adbkey.pub'))]
        for path, digest in expected:
            output, _ = host.remote(['sha256sum', path], timeout=180)
            if output.split()[0] != digest:
                raise ValueError('Reviewed continuation input changed: ' + path)
        instance.record('resuming_reviewed_fastbootd_transition', previous_error=state.get('error'), error=None)
        return instance, directory

    def finish_system_install(self, directory, *, erase_user_data=True):
        if not erase_user_data:
            before = self.state.get('boot_properties', {})
            if (not self.state.get('boot_verified') or before.get('ro.build.id') != 'BP4A.251205.006' or
                    before.get('ro.build.version.release') != '16' or
                    before.get('ro.vendor.build.id') != 'CP1A.260305.018'):
                raise ValueError('Preserving userdata requires the already verified same OS/vendor build')
        self.record('flashing_system_a')
        output, code = self.host.fastboot('flash', 'system_a', directory + '/system.img', timeout=900, check=False)
        if code and re.search(r'not enough space (?:to resize partition|for partition)', output, re.I):
            self.record('releasing_product_a_for_gsi', product_partition_release_attempted=True)
            self.host.fastboot('delete-logical-partition', 'product_a')
            self.state['partitions_written'].append('product_a (released for GSI space)')
            output, code = self.host.fastboot('flash', 'system_a', directory + '/system.img', timeout=900, check=False)
        if code:
            raise RuntimeError('System flash failed: ' + output[-6000:])
        self.state['partitions_written'].append('system_a')
        if erase_user_data:
            self.record('wiping_authorized_userdata', user_data_erase_attempted=True)
            self.host.fastboot('-w', timeout=600)
        else:
            self.record('preserving_userdata_for_same_build_update', userdata_preserved_for_update=True)
        self.record('first_boot', user_data_erased=erase_user_data or self.state.get('user_data_erased', False))
        self.host.fastboot('reboot')
        deadline = time.monotonic() + 900
        while time.monotonic() < deadline:
            try:
                if self.host.prop('sys.boot_completed') == '1':
                    break
            except (RuntimeError, subprocess.TimeoutExpired):
                pass
            time.sleep(5)
        else:
            raise TimeoutError('First boot did not complete; inspect the device before retrying writes')
        after = {key: self.host.prop(key) for key in ['ro.build.id', 'ro.build.version.release',
                 'ro.product.cpu.abi', 'ro.vendor.build.id', 'ro.bootloader', 'gsm.version.baseband']}
        if after['ro.build.id'] != 'BP4A.251205.006' or after['ro.build.version.release'] != '16' or after['ro.product.cpu.abi'] != 'arm64-v8a':
            raise ValueError('Booted OS does not match the verified Android 16 ARM64 image')
        if after['ro.vendor.build.id'] != 'CP1A.260305.018' or after['ro.bootloader'] != 'ripcurrent-16.4-14540574':
            raise ValueError('Preserved vendor/bootloader baseline changed')
        if set(filter(None, after['gsm.version.baseband'].split(','))) != {'g5300i-251202-260127-B-14784800'}:
            raise ValueError('Preserved baseband changed')
        self.record('boot_verified_app_tests_pending', boot_properties=after, boot_verified=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--erase-user-data', action='store_true')
    args = parser.parse_args()
    if args.execute and not args.erase_user_data:
        parser.error('Execution requires the already-authorized data erase flag')
    images = validate_images()
    host = USBHost()
    check_android_baseline(host)
    if not args.execute:
        print('Verified-image/device preflight passed. No partitions were written.')
        return
    installer = Installer(host, images)
    try:
        installer.install()
    except BaseException as error:
        installer.record('failed_requires_inspection', error=str(error))
        raise


if __name__ == '__main__':
    main()
