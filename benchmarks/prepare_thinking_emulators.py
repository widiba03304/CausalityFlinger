"""Provision additional CPU-only AndroidWorld instances from an idle official AVD."""

import argparse
import concurrent.futures
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from control_a11y_data import BASELINE, ROOT, save
from gpu_policy import apply_gpu_policy

apply_gpu_policy()

from benchmark_snapshots import restore_snapshots
from serve_thinking_matrix import STORE
from world_instances import inspect, instance

ADB = ['/opt/android-sdk/platform-tools/adb', '-s', 'emulator-5554']


def inside(item, args, **kwargs):
    return subprocess.run(['docker', 'exec', *(['-i'] if kwargs.get('stdin') is not None else []),
                           '-e', f'PATH={ROOT}/benchmarks/.venv/bin:/opt/android-sdk/platform-tools:/usr/bin:/bin',
                           '-e', f'PYTHONPATH={ROOT}/benchmarks:{ROOT}/benchmarks/vendor/android_world',
                           '-e', 'CAUSALITY_GPU_DEVICES=6,7', '-w', str(ROOT), item['container'],
                           *args], check=kwargs.pop('check', True), **kwargs)


def boot(item):
    container = item['container']
    probe = inside(item, [*ADB, 'shell', 'getprop', 'sys.boot_completed'],
                   check=False, capture_output=True, text=True)
    if probe.returncode or probe.stdout.strip() != '1':
        subprocess.run(['docker', 'exec', '-d', container, 'bash',
                        str(ROOT / 'scripts/run-androidworld-instance.sh')], check=True)
    for _ in range(180):
        probe = inside(item, [*ADB, 'shell', 'getprop', 'sys.boot_completed'],
                       check=False, capture_output=True, text=True, timeout=10)
        if probe.returncode == 0 and probe.stdout.strip() == '1':
            break
        time.sleep(2)
    else:
        raise RuntimeError(f'Emulator boot timed out: {container}')
    sdk = inside(item, [*ADB, 'shell', 'getprop', 'ro.build.version.sdk'],
                 capture_output=True, text=True).stdout.strip()
    if sdk != '33':
        raise RuntimeError(f'Unexpected API level on {container}: {sdk}')
    inside(item, [*ADB, 'root'], capture_output=True)
    inside(item, [*ADB, 'wait-for-device'], capture_output=True)
    restore_snapshots(lambda args, **kwargs: inside(item, args, **kwargs))
    inside(item, [*ADB, 'shell', 'cmd', 'wifi', 'connect-network', 'AndroidWifi', 'open'],
           capture_output=True)
    print('THINKING_EMULATOR_READY', item['id'], container, flush=True)
    return item


def prepare_worker_runtime(source, item):
    if inside(item, ['test', '-x', '/usr/bin/ffmpeg'], check=False).returncode:
        inside(item, ['ln', '-s', str(ROOT / 'benchmarks/.tools/bin/ffmpeg'), '/usr/bin/ffmpeg'])
    probe = ['python', '-c', 'from android_world import registry']
    result = inside(item, probe, check=False, capture_output=True, text=True)
    if result.returncode == 0:
        return
    if 'libgthread-2.0.so.0' not in result.stderr and 'libglib-2.0.so.0' not in result.stderr:
        raise RuntimeError(result.stderr)
    with tempfile.TemporaryDirectory(prefix='causality-world-runtime-') as directory:
        for library in ('libgthread-2.0.so.0', 'libglib-2.0.so.0'):
            subprocess.run(['docker', 'cp', '-L',
                            f"{source['container']}:/lib/x86_64-linux-gnu/{library}", directory], check=True)
            subprocess.run(['docker', 'cp', f'{directory}/{library}',
                            f"{item['container']}:/usr/local/lib/{library}"], check=True)
    inside(item, ['/sbin/ldconfig'], capture_output=True, text=True)
    inside(item, probe, capture_output=True, text=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--slots', type=int, nargs='+', default=[4, 5])
    parser.add_argument('--manifest', type=Path, default=STORE / 'emulators.json')
    args = parser.parse_args()
    if len(set(args.slots)) != len(args.slots) or any(slot < 4 for slot in args.slots):
        parser.error('Expansion slots must be unique and at least 4')
    source = instance(0)
    original = inspect(source)
    cache = BASELINE.parent
    expanded = cache / 'androidworld-thinking-instances'
    expanded.mkdir(exist_ok=True)
    template = expanded / 'template-AndroidWorldAvd.avd'
    startup = ['docker', 'exec', '-d', '-e', 'CAUSALITY_WORLD_SLOT=0', source['container'], 'bash',
               str(ROOT / 'scripts/run-androidworld-instance.sh')]
    if not template.is_dir():
        with (ROOT / 'benchmarks/runtime/full-world-slot-0.lock').open() as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            live_pattern = '^/opt/android-sdk/emulator/qemu/.*-avd AndroidWorldAvd'
            running = inside(source, ['pgrep', '-f', live_pattern], capture_output=True, check=False)
            if running.returncode == 0:
                inside(source, [*ADB, 'emu', 'kill'], capture_output=True)
            try:
                for _ in range(60):
                    check = inside(source, ['pgrep', '-f', live_pattern], capture_output=True, check=False)
                    if check.returncode == 1:
                        break
                    time.sleep(.5)
                else:
                    raise RuntimeError('Reference slot did not shut down for a consistent clone')
                partial = template.with_suffix('.part')
                if partial.exists():
                    raise RuntimeError('A previous cold clone is incomplete')
                inside(source, ['cp', '-a', '--reflink=auto', '--sparse=always',
                                source['avd_home'] + '/AndroidWorldAvd.avd', str(partial)])
                inside(source, ['mv', str(partial), str(template)])
            finally:
                subprocess.run(startup, check=True)
            restored = dict(os.environ, CAUSALITY_WORLD_SLOT='0', CAUSALITY_GPU_DEVICES='6,7')
            subprocess.run([sys.executable, str(ROOT / 'scripts/gui-benchmarks.py'), 'start'],
                           env=restored, check=True)

    new = []
    for slot in args.slots:
        base = expanded / f'slot-{slot}'
        home = base / 'avd'
        target = home / 'AndroidWorldAvd.avd'
        container = f'causality-thinking-world-{slot}'
        item = {'id': slot, 'container': container, 'avd_home': str(home),
                'android_user_home': str(base / 'android-user'), 'tmp': str(base / 'tmp')}
        check = subprocess.run(['docker', 'inspect', container], capture_output=True, text=True)
        if check.returncode:
            home.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                inside(source, ['cp', '-a', '--reflink=auto', '--sparse=always', str(template), str(target)])
                inside(source, ['rm', '-f', str(target / 'hardware-qemu.ini.lock'), str(target / 'multiinstance.lock')])
            (home / 'AndroidWorldAvd.ini').write_text(
                f'avd.ini.encoding=UTF-8\npath={target}\ntarget=android-33\n')
            command = ['docker', 'run', '-d', '--name', container,
                    '--label', 'causalityflinger.role=thinking-world',
                    '--label', f'causalityflinger.world_slot={slot}',
                    '--device=/dev/kvm', '--user', '0:0', '--shm-size=2g', '--cpus=6', '--memory=12g']
            for binding in original['HostConfig']['Binds']:
                command.extend(['-v', binding])
            for key, value in {'ANDROID_AVD_HOME': home, 'ANDROID_USER_HOME': item['android_user_home'],
                               'TMPDIR': item['tmp'], 'CAUSALITY_WORLD_SLOT': slot,
                               'AVD_NAME': 'AndroidWorldAvd'}.items():
                command.extend(['-e', f'{key}={value}'])
            subprocess.run([*command, '-w', str(ROOT), '--entrypoint', 'sleep', original['Image'], 'infinity'],
                           check=True, stdout=subprocess.DEVNULL)
            check = subprocess.run(['docker', 'inspect', container], check=True, capture_output=True, text=True)
        info = json.loads(check.stdout)[0]
        if (info['Config'].get('Labels', {}).get('causalityflinger.role') != 'thinking-world'
                or info['HostConfig'].get('DeviceRequests')
                or any('nvidia' in d['PathInContainer'] for d in info['HostConfig']['Devices'])):
            raise RuntimeError(f'Unexpected emulator container: {container}')
        new.append(item)
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(new)) as pool:
        list(pool.map(lambda item: prepare_worker_runtime(source, item), new))
        ready = list(pool.map(boot, new))
    save(args.manifest, {'instances': ready, 'api': 33, 'gpu_devices_exposed': []})


if __name__ == '__main__':
    main()
