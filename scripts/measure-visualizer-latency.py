#!/usr/bin/env python3
"""Measure accepted DOWN -> overlay frame submission without screenshot readback."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse
import fcntl
import hashlib
import json
from pathlib import Path
import re
import statistics
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ADB = ['docker', 'exec', 'causality-aosp-trace', 'adb', '-s', 'emulator-5556']


def adb(*args):
    return subprocess.check_output([*ADB, *args], cwd=ROOT).decode(errors='replace')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label', required=True, choices=['before', 'after'])
    parser.add_argument('--sdk', action='store_true')
    parser.add_argument('--close-session', help='Close a known interrupted measurement session before running')
    args = parser.parse_args()
    lock = (ROOT / 'aosp-runtime/.automation-bridge-test.lock').open('w')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    out = ROOT / 'artifacts/automation-bridge' / ('latency-' + args.label)
    out.mkdir(parents=True, exist_ok=True)
    apk_dir = ROOT / 'automation_bridge/build'
    sdk_apk = apk_dir / 'sdk/CausalityAutomationBridge.apk'
    product_apk = apk_dir / 'CausalityAutomationBridge.apk'
    if args.sdk or not product_apk.is_file() or (sdk_apk.is_file() and sdk_apk.stat().st_mtime_ns > product_apk.stat().st_mtime_ns):
        apk_dir /= 'sdk'
    for name in ['CausalityAutomationBridge.apk', 'CausalityAutomationBridgeTests.apk']:
        adb('install', '--no-incremental', '-r', '/workspaces/CausalityFlinger/' + str((apk_dir / name).relative_to(ROOT)))
    adb('root')
    adb('wait-for-device')
    adb('shell', 'input', 'keyevent', '224')
    adb('shell', 'wm', 'dismiss-keyguard')
    cleanup = ['-e', 'closeSession', args.close_session] if args.close_session else []
    result = adb('shell', 'am', 'instrument', '-w', *cleanup,
                 'com.causalityflinger.bridge.tests/com.causalityflinger.bridge.VisualizationLatency')
    (out / 'instrumentation.log').write_text(result)
    if 'status=passed' not in result or 'steps=12' not in result:
        raise SystemExit(result)
    session = re.search(r'INSTRUMENTATION_RESULT: session=(\S+)', result).group(1)
    lines = [line for line in adb('logcat', '-d', '-v', 'epoch', '-s', 'CausalityBridge:I', '*:S').splitlines()
             if session in line]
    (out / 'trace.log').write_text('\n'.join(lines) + '\n')
    actions = {}
    for line in lines:
        row = json.loads(line[line.index('{'):])
        actions.setdefault(row['action_id'], {}).setdefault(row['state'], int(row['mono_ns']))
    samples = []
    for action, events in actions.items():
        commits = [ts for event, ts in events.items() if event.startswith('COMMITTED_')]
        draws = [ts for event, ts in events.items() if event in ('DRAWN_INPUT_STARTED','DRAWN_POINTER_MOVED','DRAWN_INPUT_FINISHED')]
        accepted = events.get('DOWN_ACCEPTED')
        if accepted is None or not commits or not draws:
            raise SystemExit(f'Missing timings for {action}: {events}')
        samples.append({
            'action_id': action,
            'down_to_publish_ms': (events['ENQUEUED_INPUT_STARTED'] - accepted) / 1e6,
            'down_to_apply_ms': (events['APPLIED_INPUT_STARTED'] - accepted) / 1e6,
            'down_to_draw_ms': (min(draws) - accepted) / 1e6,
            'down_to_frame_commit_ms': (min(commits) - accepted) / 1e6,
        })
    assert len(samples) == 12, samples
    metrics = {}
    for key in samples[0]:
        if key == 'action_id':
            continue
        values = sorted(s[key] for s in samples)
        metrics[key] = {'median': statistics.median(values), 'p95': values[-1], 'max': max(values)}
    report = {'status': 'passed', 'label': args.label, 'samples': samples, 'metrics': metrics,
              'apk_build': 'sdk' if apk_dir.name == 'sdk' else 'soong',
              'apk_sha256': hashlib.sha256((apk_dir / 'CausalityAutomationBridge.apk').read_bytes()).hexdigest(),
              'measurement': '12 real actions, accepted DOWN to overlay CPU draw and GPU frame commit; no screen readback in loop',
              'limitation': 'Frame commit is buffer submission, not display presentation or end-to-end panel latency.'}
    (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(metrics, indent=2))


if __name__ == '__main__':
    main()
