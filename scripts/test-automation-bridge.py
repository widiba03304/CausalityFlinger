#!/usr/bin/env python3
"""Test Bridge IPC, actual injected input and on-screen visualization on the isolated AOSP AVD."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse
import datetime
import fcntl
import hashlib
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'artifacts/automation-bridge'
ADB = ['docker', 'exec', 'causality-aosp-trace', 'adb', '-s', 'emulator-5556']


def adb(*args, **kwargs):
    return subprocess.check_output([*ADB, *args], cwd=ROOT, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk', action='store_true', help='Use the isolated fast SDK build instead of Soong APKs')
    parser.add_argument('--build', action='store_true', help='Build Bridge/test APKs first without changing AOSP caches')
    parser.add_argument('--demo', action='store_true', help='Record just the tap/swipe demonstrations')
    parser.add_argument('--showcase', action='store_true', help='Record ten taps, long press, directional swipes, key, native dialog and BACK steps')
    parser.add_argument('--visual-only', action='store_true', help='Run preview/cancel, anchored ripple/capture, held press, and moving-cursor regressions')
    parser.add_argument('--accessibility-only', action='store_true', help='Run the real accessibility observation/element-action cases')
    parser.add_argument('--animations', action='store_true', help='Temporarily enable animator duration during this run, then restore it')
    args = parser.parse_args()
    if sum((args.demo,args.showcase,args.visual_only,args.accessibility_only))>1:
        parser.error('--demo, --showcase and --visual-only are separate runs')
    recording=args.demo or args.showcase
    lock = (ROOT / 'aosp-runtime/.automation-bridge-test.lock').open('w')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    OUT.mkdir(parents=True, exist_ok=True)
    if args.build:
        subprocess.run(['bash', 'scripts/build-automation-bridge.sh'], cwd=ROOT, check=True)
        args.sdk = True
    prefix = 'showcase' if args.showcase else 'demo' if args.demo else 'accessibility' if args.accessibility_only else 'visual' if args.visual_only else 'device'
    apks = ['CausalityAutomationBridge.apk', 'CausalityAutomationBridgeTests.apk', 'BridgeUntrustedProbe.apk']
    apk_dir = ROOT / 'automation_bridge/build'
    sdk_apk = apk_dir / 'sdk' / apks[0]
    # Small rendering iterations use the SDK build. Do not reinstall an older
    # product APK over the newer cursor when the caller omits --sdk.
    if args.sdk or not (apk_dir / apks[0]).is_file() or (sdk_apk.is_file() and sdk_apk.stat().st_mtime_ns > (apk_dir / apks[0]).stat().st_mtime_ns):
        apk_dir = apk_dir / 'sdk'
    apk_paths = {name: apk_dir / name for name in apks}
    if (ROOT / 'automation_bridge/build/sdk' / apks[2]).is_file():
        apk_paths[apks[2]] = ROOT / 'automation_bridge/build/sdk' / apks[2]
    for name in apks:
        path = apk_paths[name]
        if not path.is_file():
            raise SystemExit(f'Missing {path}; run the build script first.')
        adb('install', '--no-incremental', '-r', '/workspaces/CausalityFlinger/' + str(path.relative_to(ROOT)))
    subprocess.run(['python3','scripts/enable-bridge-accessibility.py'],cwd=ROOT,check=True)
    fixture = ROOT / 'trace_probe/build/probe.apk'
    if not fixture.is_file():
        raise SystemExit('Build the trace probe first.')
    adb('install', '--no-incremental', '-r', '/workspaces/CausalityFlinger/trace_probe/build/probe.apk')
    adb('root')
    adb('wait-for-device')
    adb('shell', 'input', 'keyevent', '224')
    adb('shell', 'wm', 'dismiss-keyguard')
    adb('shell', 'cmd', 'locale', 'set-app-locales', 'com.causalityflinger.bridge', '--locales', 'ko-KR')
    started_device_epoch = int(adb('shell', 'date', '+%s').strip())
    animator_scale = adb('shell', 'settings', 'get', 'global', 'animator_duration_scale').decode().strip()
    classes = 'com.causalityflinger.bridge.BridgeTests'
    if args.visual_only:
        classes = ','.join(classes + '#' + name for name in [
            'testTapOverlayAtActualCoordinatesAndCleanCapture', 'testLongPressAndKeyInput',
            'testSwipeCursorFollowsAcceptedMovesAndReleasesAtEndpoint',
            'testCancelDuringPreviewNeverInjects','testRippleStaysAtPreviousClickAndIsExcludedFromCapture',
            'testApproachHasIntermediateUnpressedPositionsBeforeClick','testCancelDuringApproachNeverTouches',
            'testApproachDeadlineNeverTouches','testTargetChangeDuringApproachNeverTouchesWrongApp',
            'testAnimationDisabledStillClicksAtDestination'])
    if args.accessibility_only:
        names=re.findall(r'^    public void (testAccessibility\w+)\(', (ROOT/'automation_bridge/tests/src/com/causalityflinger/bridge/BridgeTests.java').read_text(),re.M)
        classes=','.join('com.causalityflinger.bridge.BridgeTests#'+name for name in names)
    recorder = None
    recording_token=str(time.time_ns())
    remote_video = '/data/local/tmp/causality-bridge-'+prefix+'-'+recording_token+'.mp4'
    remote_pid = '/data/local/tmp/causality-record-'+recording_token+'.pid'
    video_info=None
    if recording:
        classes = ''
        adb('shell', 'am', 'start', '-W', '-n', 'com.example.guitraceprobe/.ProbeActivity')
        command='echo $$ > '+shlex.quote(remote_pid)+'; exec screenrecord --size 672x1496 --bit-rate 3000000 --time-limit 90 '+shlex.quote(remote_video)
        recorder = subprocess.Popen([*ADB, 'shell', 'sh', '-c', shlex.quote(command)],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(.5)
    try:
        if args.animations:
            adb('shell', 'settings', 'put', 'global', 'animator_duration_scale', '1')
        if recording:
            result = adb('shell', 'am', 'instrument', '-w', '-e', 'showcase',str(args.showcase).lower(),
                         r'com.causalityflinger.bridge.tests/com.causalityflinger.bridge.BridgeTests\$Demo')
        else:
            result = adb('shell', 'am', 'instrument', '-w', '-e', 'class', classes,
                         'com.causalityflinger.bridge.tests/android.test.InstrumentationTestRunner')
    finally:
        if args.animations or not recording:
            if animator_scale == 'null':
                adb('shell', 'settings', 'delete', 'global', 'animator_duration_scale')
            else:
                adb('shell', 'settings', 'put', 'global', 'animator_duration_scale', animator_scale)
        if recorder is not None:
            time.sleep(.3)
            if recorder.poll() is None:
                try:
                    pid=adb('shell','cat',remote_pid).decode().strip()
                    if pid.isdecimal():adb('shell','kill','-2',pid)
                except subprocess.CalledProcessError:pass
            recording_exit=recorder.wait(timeout=15)
            if recording_exit!=0:
                raise RuntimeError(f'Screen recording failed with exit code {recording_exit}')
            adb('pull', remote_video, '/workspaces/CausalityFlinger/artifacts/automation-bridge/'+prefix+'.mp4')
            adb('shell','rm','-f',remote_pid,remote_video)
            if shutil.which('ffprobe'):
                video_info=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
                    '-show_entries','stream=width,height:format=duration','-of','json',str(OUT/(prefix+'.mp4'))]))
                if float(video_info['format']['duration'])<=1 or not video_info['streams']:
                    raise RuntimeError('Screen recording contains no usable video')
    (OUT / (prefix + '-tests.log')).write_bytes(result)
    text = result.decode(errors='replace')
    all_tests=re.findall(r'^    public void (test\w+)\(', (ROOT/'automation_bridge/tests/src/com/causalityflinger/bridge/BridgeTests.java').read_text(), re.M)
    expected = 10 if args.showcase else 2 if args.demo else len(names) if args.accessibility_only else 10 if args.visual_only else len(all_tests)
    if (recording and ('status=passed' not in text or f'steps={expected}' not in text)) or (not recording and f'OK ({expected} tests)' not in text):
        raise SystemExit(text)
    adb('pull', '/data/user/0/com.causalityflinger.bridge/files/evidence',
        '/workspaces/CausalityFlinger/artifacts/automation-bridge/')
    # Only this component's logs; retain device-clock metadata for cross-boot scope.
    logs = adb('logcat', '-d', '-v', 'epoch', '-s', 'CausalityBridge:I', '*:S').decode(errors='replace')
    lines = []
    for line in logs.splitlines():
        try:
            if float(line.split()[0]) >= started_device_epoch:
                lines.append(line)
        except (ValueError, IndexError):
            pass
    (OUT / (prefix + '-trace.log')).write_text('\n'.join(lines) + '\n')
    report = {
        'status': 'passed', 'tests': 0 if recording else expected, 'demo_steps': expected if recording else 0, 'protocol_version': '0.2',
        'started_device_epoch':started_device_epoch,'test_cases':[] if recording else classes.split(',') if args.visual_only or args.accessibility_only else all_tests,
        'fixture_sha256':hashlib.sha256(fixture.read_bytes()).hexdigest(),
        'video_info':video_info,'video_sha256':hashlib.sha256((OUT/(prefix+'.mp4')).read_bytes()).hexdigest() if recording else None,
        'tested_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'device': 'emulator-5556', 'boot_count': adb('shell', 'settings', 'get', 'global', 'boot_count').decode().strip(),
        'fingerprint': adb('shell', 'getprop', 'ro.build.fingerprint').decode().strip(),
        'bridge_apk_path': adb('shell', 'pm', 'path', 'com.causalityflinger.bridge').decode().strip(),
        'app_uids': adb('shell', 'pm', 'list', 'packages', '-U', 'com.causalityflinger').decode().splitlines(),
        'apk_build': 'sdk' if apk_dir.name == 'sdk' else 'soong',
        'visual_style': 'cursor-v10-approach', 'animations_temporarily_enabled': args.animations,
        'animator_scale_restored_to': animator_scale,
        'apk_sha256': {name: hashlib.sha256(apk_paths[name].read_bytes()).hexdigest() for name in apks},
        'scope': ['input API accepts steps', 'physical-screen marker coordinates'] + ([
                  'held press captured before actual release', 'accepted MOVE cursor tracking and endpoint',
                  'clean capture excludes a still-visible cursor', 'preview commit precedes input by at least 240ms',
                  'cancellation during preview injects zero events', 'ripple stays at prior click and is excluded from capture',
                  'unpressed travel precedes arrival and input', 'cancel/deadline/target change during approach'] if args.visual_only else [] if recording else [
                  'real target app receives input', 'clean capture excludes a still-visible overlay', 'non-focusable click-through',
                  'duplicates never replay', 'cancel/expiry/stale target',
                  'completed and uncertain actions survive Bridge process restart', 'unsigned client denied',
                  'preview commit precedes input by at least 240ms', 'cancellation during preview injects zero events',
                  'anchored ripple excluded from model capture', 'native button, long click, dialog and BACK',
                  'actual vertical/horizontal scrolling', '12 non-BACK key codes and native editing',
                  'eight swipe directions, tiny swipe, tap grid and hold boundaries', 'unsupported/invalid requests inject zero events']),
        'not_implemented': ['text entry', 'general LLM task runtime', 'past trace retrieval'],
    }
    (OUT / (prefix + '-validation.json')).write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(f'PASS: {expected} ' + ('recorded demo steps' if recording else 'device tests') + f'; artifacts in {OUT}')


if __name__ == '__main__':
    main()
