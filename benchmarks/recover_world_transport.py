"""Recover AndroidWorld device connectivity and archive retryable fixture errors."""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from gpu_policy import apply_gpu_policy

apply_gpu_policy()

import argparse
import json
import re
import subprocess
import time

from world_parallel import save

ADB_TRANSPORT_ERROR = re.compile(
    r"\badb: device offline\b|\badb: device ['\"]emulator-5554['\"] not found\b"
)
ADB = ('/opt/android-sdk/platform-tools/adb', '-s', 'emulator-5554')
AVD_WIFI = 'AndroidWifi'


def ensure_reference_network():
    """Restore the benchmark network between episodes, outside task initialization."""
    def shell(*args):
        return subprocess.check_output([*ADB, 'shell', *args], text=True, timeout=6)

    def connected():
        status = shell('cmd', 'wifi', 'status')
        return (f'Wifi is connected to "{AVD_WIFI}"' in status
                and 'inet ' in shell('ip', '-4', 'addr', 'show', 'wlan0'))

    if shell('settings', 'get', 'global', 'airplane_mode_on').strip() == '0' and connected():
        return
    shell('cmd', 'connectivity', 'airplane-mode', 'disable')
    shell('svc', 'wifi', 'enable')
    shell('cmd', 'wifi', 'connect-network', AVD_WIFI, 'open')
    deadline = time.monotonic() + 35
    while time.monotonic() < deadline:
        if connected():
            print('WORLD_WIFI_RECONNECTED', AVD_WIFI, flush=True)
            return
        time.sleep(1)
    raise RuntimeError(f'AndroidWorld emulator did not connect to {AVD_WIFI}')


def retry_reason(name, trace):
    if ADB_TRANSPORT_ERROR.search(trace):
        return 'adb_transport'
    if ('in get_a11y_forest' in trace and 'agent.reset(start_on_home_screen)' in trace
            and trace.rstrip().endswith('RuntimeError: Could not get a11y tree.')):
        return 'accessibility_reset'
    if (name == 'SimpleSmsReplyMostRecent' and '/single/sms.py' in trace
            and 'in initialize_task' in trace and 'self._get_received_messages(env.controller)[0]' in trace
            and trace.rstrip().endswith('IndexError: list index out of range')):
        return 'sms_fixture_missing'
    return None


def archive_errors(world, task_names):
    candidates = {}
    for name in task_names:
        folder = world / name
        metadata_file = folder / 'official-metadata.json'
        if not metadata_file.exists():
            continue
        metadata = json.loads(metadata_file.read_text())
        if metadata.get('is_successful') is not None:
            continue
        reason = retry_reason(name, metadata.get('exception_info') or '')
        if reason is None:
            continue
        if metadata['task_template'] != name:
            raise RuntimeError(f'Wrong task identity in {metadata_file}')
        candidates[name] = reason
    if not candidates:
        return None, []

    archive = world / 'transport-attempts' / str(time.time_ns())
    (archive / 'official-checkpoints').mkdir(parents=True)
    save(archive / 'manifest.json', {'reason': 'Retryable evaluator setup or transport failure',
                                     'tasks': list(candidates), 'failure_types': candidates})
    for name in candidates:
        checkpoint = world / 'official-checkpoints' / name
        if checkpoint.exists():
            checkpoint.rename(archive / 'official-checkpoints' / name)
        (world / name).rename(archive / name)
    return archive, list(candidates)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model-id', required=True)
    args = parser.parse_args()
    config = json.loads((ROOT / 'config/gui-benchmark-standard.json').read_text())
    if args.model_id not in {model['id'] for model in config['models']}:
        parser.error('unknown model')
    base = pathlib.Path(config['storage'])
    world = base / args.model_id / 'androidworld'
    if not world.exists():
        print('WORLD_TRANSPORT_RETRY no prior attempts')
        return
    suite = json.loads((base / 'common/androidworld-selection.json').read_text())
    task_names = [task['name'] for task in suite['tasks']]
    if len(task_names) != 116 or any(not isinstance(name, str) or not name.isidentifier() for name in task_names):
        raise RuntimeError('Invalid fixed official task list')
    archive, candidates = archive_errors(world, task_names)
    if candidates:
        from run_world_reference import aggregate
        if any((world / name / 'official-metadata.json').exists() for name in task_names):
            aggregate(world, task_names)
        else:
            # An all-transport-error round has no score to aggregate.
            for filename in ('summary.json', 'official-per-task.json'):
                path = world / filename
                if path.exists():
                    path.rename(archive / filename)
    print(f'WORLD_TRANSPORT_RETRY {args.model_id}: {len(candidates)} archived at {archive}', flush=True)


if __name__ == '__main__':
    main()
