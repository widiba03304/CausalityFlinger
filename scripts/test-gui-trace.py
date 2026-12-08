#!/usr/bin/env python3
"""Exercise ONLY the isolated, locally built AOSP emulator and retain evidence."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import datetime
import contextlib
import hashlib
import importlib.util
import json
import pathlib
import re
import shlex
import subprocess
import time
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / 'artifacts/gui-trace'
ADB = ['docker', 'exec', 'causality-aosp-trace', 'adb', '-s', 'emulator-5556']


def adb(*args, timeout=40, binary=False, check=True):
    result = subprocess.run(ADB + list(args), capture_output=True, text=not binary,
                            timeout=timeout, check=check)
    return result.stdout


def shell(command, **kwargs):
    return adb('shell', command, **kwargs).strip()


def wait_boot():
    start = time.monotonic()
    while time.monotonic() - start < 600:
        state = subprocess.run(['docker', 'inspect', '-f', '{{.State.Running}}',
                                'causality-aosp-trace'], capture_output=True, text=True)
        if state.returncode or state.stdout.strip() != 'true':
            raise RuntimeError('Trace emulator is not running; see artifacts/gui-trace/emulator.log')
        if shell('getprop sys.boot_completed', check=False, timeout=10) == '1':
            return
        if time.monotonic() - start > 30:
            print(f'Waiting for AOSP boot: {int(time.monotonic() - start)}s', flush=True)
        time.sleep(5)
    raise RuntimeError('AOSP did not boot within 600 seconds; see emulator.log')


def devices(text):
    result = []
    for block in re.split(r'(?=add device \d+:)', text):
        match = re.match(r'add device \d+:\s+(\S+)', block)
        if match:
            result.append((match[1], block))
    return result


def axis(block, name):
    match = re.search(r'\b' + name + r'\s*:.*?min\s+(-?\d+),\s*max\s+(-?\d+)', block)
    return tuple(map(int, match.groups())) if match else None


class RawInput:
    def __init__(self):
        text = shell('getevent -lp')
        (OUT / 'input-devices.txt').write_text(text + '\n')
        all_devices = devices(text)
        self.touch, self.block = next((p, b) for p, b in all_devices
                                     if axis(b, 'ABS_MT_POSITION_X') and axis(b, 'ABS_MT_POSITION_Y'))
        self.x_range = axis(self.block, 'ABS_MT_POSITION_X')
        self.y_range = axis(self.block, 'ABS_MT_POSITION_Y')
        self.keyboard = next(p for p, b in all_devices if re.search(r'\bKEY_DOWN\b', b))
        size = re.search(r'(\d+)x(\d+)', shell('wm size'))
        self.width, self.height = map(int, size.groups())
        self.tracking = 100
        print(f'Raw touchscreen={self.touch}, keyboard={self.keyboard}, '
              f'display={self.width}x{self.height}', flush=True)

    def events(self, path, values):
        return [f'sendevent {shlex.quote(path)} {t} {c} {v}' for t, c, v in values]

    def xy(self, x, y):
        xmin, xmax = self.x_range
        ymin, ymax = self.y_range
        return (round(xmin + x * (xmax - xmin) / (self.width - 1)),
                round(ymin + y * (ymax - ymin) / (self.height - 1)))

    def gesture(self, points):
        self.tracking += 1
        x, y = self.xy(*points[0])
        down = []
        if 'ABS_MT_SLOT' in self.block:
            down += [(3, 47, 0)]
        down += [(3, 57, self.tracking), (3, 53, x), (3, 54, y)]
        pressure = axis(self.block, 'ABS_MT_PRESSURE')
        if pressure:
            # A pressure-capable device at zero is classified as hover by InputReader.
            down += [(3, 58, max(1, (pressure[0] + pressure[1]) // 2))]
        keys = [code for name, code in [('BTN_TOUCH', 330), ('BTN_TOOL_FINGER', 325)]
                if name in self.block]
        down += [(1, code, 1) for code in keys] + [(0, 0, 0)]
        commands = self.events(self.touch, down) + ['sleep 0.10']
        for point in points[1:]:
            x, y = self.xy(*point)
            commands += self.events(self.touch, [(3, 53, x), (3, 54, y), (0, 0, 0)])
            commands += ['sleep 0.035']
        up = ([(3, 58, 0)] if pressure else []) + [(3, 57, -1)]
        commands += self.events(self.touch, up + [(1, code, 0) for code in keys]
                                + [(0, 0, 0)])
        shell('\n'.join(commands))
        time.sleep(.6)

    def tap(self, x, y):
        self.gesture([(x, y)])

    def swipe(self, x0, y0, x1, y1):
        self.gesture([(round(x0 + (x1 - x0) * i / 12), round(y0 + (y1 - y0) * i / 12))
                      for i in range(13)])

    def key_down(self):
        commands = self.events(self.keyboard, [(1, 108, 1), (0, 0, 0)]) + ['sleep 0.1']
        commands += self.events(self.keyboard, [(1, 108, 0), (0, 0, 0)])
        shell('\n'.join(commands))
        time.sleep(.6)


def screenshot(name):
    (OUT / name).write_bytes(adb('exec-out', 'screencap', '-p', binary=True))


def hierarchy(name):
    shell('uiautomator dump /data/local/tmp/gui-trace.xml', timeout=45)
    text = shell('cat /data/local/tmp/gui-trace.xml')
    (OUT / name).write_text(text + '\n')
    return ET.fromstring(text)


def counter(name):
    tree = hierarchy(name + '.xml')
    for node in tree.iter('node'):
        match = re.fullmatch(r'counter=(\d+)', node.get('content-desc', ''))
        if match:
            return int(match[1])
    raise RuntimeError('Probe view is not visible in ' + name)


def target_center(description):
    tree = hierarchy('target-'+description+'.xml')
    for node in tree.iter('node'):
        if node.get('content-desc') == description:
            bounds = list(map(int, re.findall(r'-?\d+', node.get('bounds', ''))))
            return (bounds[0]+bounds[2])/2, (bounds[1]+bounds[3])/2
    raise RuntimeError('Missing visible fixture control: '+description)


def agent_action_checks(raw):
    spec = importlib.util.spec_from_file_location('agent_feedback', ROOT/'scripts/gui-agent-feedback.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    collector = module.AgentFeedbackCollector(output=OUT/'actions')
    package = 'com.example.guitraceprobe'
    results, checks = {}, {}

    def perform(label, kind='tap', *, x=None, y=None, expected_text=None,
                expected_content_desc=None, display_id=0):
        feedback = collector.run_action(kind, x=x, y=y, duration_ms=1100,
            expected_package=package, expected_text=expected_text,
            expected_content_desc=expected_content_desc, display_id=display_id, label=label)
        results[label] = {k: feedback[k] for k in ['action_id', 'artifact_directory',
            'correlation_ambiguous', 'event_ids', 'app_input_observed', 'input_acknowledged',
            'app_handled', 'input_related_frame_observed', 'goal_postcondition',
            'injected_events', 'observation_scope_mismatch']}
        print(f'Action {label}: events={len(feedback["event_ids"])} '
              f'delivery={feedback["app_input_observed"]} '
              f'swapped={feedback["input_related_frame_observed"]} '
              f'UI condition={feedback["goal_postcondition"]}', flush=True)
        return feedback

    touch = perform('injected_touch', x=raw.width/2, y=raw.height/2,
                    expected_content_desc='counter=3')
    checks['injected_input_has_native_ids'] = bool(touch['event_ids']) and not touch['correlation_ambiguous']
    checks['injected_input_reaches_target_and_ack'] = touch['app_input_observed'] and touch['input_acknowledged']
    checks['injected_input_swaps_a_related_frame'] = touch['input_related_frame_observed']
    checks['injected_touch_changes_counter'] = touch['goal_postcondition'] is True
    x, y = target_center('probe_apply')
    applied = perform('apply_text', x=x, y=y, expected_text='applied', expected_content_desc='probe_status')
    checks['semantic_button_click_and_text_edit'] = (applied['app_input_observed'] and
        applied['input_acknowledged'] and applied['goal_postcondition'] is True)
    editor = hierarchy('editor-after-apply.xml')
    checks['input_connection_result_is_agent'] = any(
        n.get('content-desc') == 'probe_editor' and n.get('text') == 'agent' for n in editor.iter('node'))
    long_press = perform('long_click', 'long_press', x=x, y=y,
                         expected_text='long_clicked', expected_content_desc='probe_status')
    checks['long_click_changes_expected_state'] = long_press['goal_postcondition'] is True
    x, y = target_center('probe_dialog')
    opened = perform('dialog_open', x=x, y=y, expected_content_desc='probe_dialog_close')
    checks['dialog_open_visible'] = opened['goal_postcondition'] is True
    checks['dialog_changes_focused_window'] = opened['command_ui_changes']['focus_changed'] is True
    x, y = target_center('probe_dialog_close')
    closed = perform('dialog_close', x=x, y=y, expected_text='dialog_closed', expected_content_desc='probe_status')
    checks['dialog_close_changes_expected_state'] = closed['goal_postcondition'] is True
    negative = perform('handled_but_wrong_goal', x=raw.width/2, y=raw.height/2,
                       expected_text='this_value_must_not_exist')
    checks['handled_and_rendered_do_not_override_wrong_goal'] = (
        negative['app_handled'] is True and negative['input_related_frame_observed'] is True
        and negative['goal_postcondition'] is False)
    invalid = perform('invalid_display', x=raw.width/2, y=raw.height/2, display_id=99)
    checks['invalid_display_injection_not_claimed_as_delivery'] = (
        bool(invalid['injected_events']) and not invalid['app_input_observed']
        and not invalid['input_related_frame_observed'] and invalid['goal_postcondition'] is None
        and any(e['result'] in {1, 2, 3} for e in invalid['injected_events']))
    (OUT/'agent-feedback-report.json').write_text(json.dumps(dict(
        passed=all(checks.values()), checks=checks, actions=results), indent=2)+'\n')
    assert all(checks.values()), checks
    return checks, results


def record_count():
    return adb('logcat', '-b', 'main', '-d', '-s', 'CausalityGUI:I', '*:S').count('schema=1 ')


def process_ids():
    return {name: shell('pidof ' + name) for name in ['system_server', 'surfaceflinger',
            'com.android.systemui', 'com.android.launcher3', 'com.example.guitraceprobe']}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    metadata = {'started_utc': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    (OUT / 'report.json').write_text(json.dumps({'passed': False, 'state': 'running',
                                               'started_utc': metadata['started_utc']}, indent=2) + '\n')
    stream = None
    log_handle = None
    try:
        provenance = json.loads((OUT / 'image-provenance.json').read_text())
        latest = json.loads((ROOT / 'artifacts/aosp-build-status.json').read_text())
        if latest.get('state') != 'complete' or latest.get('returncode') != 0:
            raise RuntimeError('Finish the instrumented AOSP build before testing.')
        stale = latest['started_at'] != provenance['build']['started_at']
        stale |= any(hashlib.sha256((ROOT / 'aosp/android-15.0.0_r1' / p).read_bytes()).hexdigest() != h
                     for p, h in provenance['source_hashes'].items())
        if stale:
            raise RuntimeError('Test images are stale. Stop causality-aosp-trace, then run '
                               'scripts/start-trace-emulator.sh after a successful rebuild.')
        metadata['build_started_utc'] = provenance['build']['started_at']
        wait_boot()
        adb('root')
        adb('wait-for-device', timeout=30)
        metadata['fingerprint'] = shell('getprop ro.build.fingerprint')
        metadata['initial_log_property'] = shell('getprop log.tag.CausalityGUI')
        sf_dump = shell('dumpsys SurfaceFlinger')
        (OUT / 'surfaceflinger.txt').write_text(sf_dump + '\n')
        present = re.search(r'\bPresentFences=(true|false)', sf_dump)
        metadata['present_fences_supported'] = (present[1] == 'true') if present else None
        for command in ['settings put global device_provisioned 1',
                        'settings put secure user_setup_complete 1',
                        'locksettings set-disabled true', 'svc power stayon true',
                        'settings put system screen_off_timeout 1800000',
                        'settings put global window_animation_scale 0',
                        'settings put global transition_animation_scale 0',
                        'settings put global animator_duration_scale 0',
                        'input keyevent KEYCODE_WAKEUP', 'wm dismiss-keyguard']:
            shell(command)
        adb('install', '--no-incremental', '-r', '/workspaces/CausalityFlinger/trace_probe/build/probe.apk', timeout=60)
        raw = RawInput()
        metadata['input'] = {'touchscreen': raw.touch, 'keyboard': raw.keyboard,
                             'x_range': raw.x_range, 'y_range': raw.y_range,
                             'width': raw.width, 'height': raw.height, 'method': 'sendevent'}
        shell("setprop log.tag.CausalityGUI ''")
        adb('logcat', '-b', 'main', '-G', '32M')
        adb('logcat', '-b', 'main', '-c')
        adb('logcat', '-b', 'crash', '-c')
        shell('am force-stop com.example.guitraceprobe')
        shell('am start -W -n com.example.guitraceprobe/.ProbeActivity')
        time.sleep(2)
        raw.tap(raw.width // 2, raw.height // 2)
        metadata['off_before_records'] = record_count()
        # Reset the fixture while logging is still off; enable before launching the new task.
        shell('am force-stop com.example.guitraceprobe')
        adb('logcat', '-b', 'main', '-c')
        log_handle = (OUT / 'logcat.txt').open('wb')
        stream = subprocess.Popen(ADB + ['logcat', '-b', 'main', '-v', 'threadtime',
                                         '-s', 'CausalityGUI:I', 'CausalityAction:I', '*:S'],
                                  stdout=log_handle, stderr=subprocess.STDOUT)
        shell('setprop log.tag.CausalityGUI D')
        # Dedicated AVD only: force client composition to exercise RenderEngine, then restore.
        shell('service call SurfaceFlinger 1008 i32 1')
        shell('am start -W -n com.example.guitraceprobe/.ProbeActivity')
        time.sleep(2)
        metadata['probe_pid'] = int(shell('pidof com.example.guitraceprobe'))
        before = process_ids()
        metadata['counter_before'] = counter('probe-before')
        assert metadata['counter_before'] == 0, metadata
        raw.tap(raw.width // 2, raw.height // 2)
        metadata['counter_after_touch'] = counter('probe-after-touch')
        assert metadata['counter_after_touch'] == 1, metadata
        raw.key_down()
        metadata['counter_after_key'] = counter('probe-after-key')
        assert metadata['counter_after_key'] == 2, metadata
        screenshot('probe.png')
        metadata['agent_feedback_checks'], metadata['agent_actions'] = agent_action_checks(raw)
        screenshot('probe-agent-actions.png')
        shell('input keyevent KEYCODE_HOME')
        time.sleep(2)
        raw.tap(raw.width // 2, raw.height // 3)
        raw.swipe(raw.width * .85, raw.height * .55, raw.width * .2, raw.height * .55)
        screenshot('launcher.png')
        # Pull the shade twice and touch its body, exercising dispatch and drawing.
        raw.swipe(raw.width // 4, 2, raw.width // 4, raw.height * .7)
        raw.swipe(raw.width // 4, 2, raw.width // 4, raw.height * .7)
        raw.tap(raw.width * .7, raw.height * .75)
        screenshot('systemui.png')
        shell('input keyevent KEYCODE_BACK')
        shell('input keyevent KEYCODE_HOME')
        # A prior run can leave a Settings subpage/dialog on top of its existing task.
        shell('am force-stop com.android.settings')
        shell('am start -W -a android.settings.SETTINGS')
        time.sleep(2)
        homepage = hierarchy('settings-home.xml')
        screenshot('settings.png')
        # Click the actual visible Network entry instead of assuming a fixed density/layout.
        matches = [n for n in homepage.iter('node')
                   if 'Network' in n.get('text', '') or '네트워크' in n.get('text', '')]
        if matches:
            bounds = list(map(int, re.findall(r'\d+', matches[0].get('bounds', ''))))
            raw.tap((bounds[0] + bounds[2]) // 2, (bounds[1] + bounds[3]) // 2)
        else:
            raw.tap(raw.width // 2, raw.height // 3)
        time.sleep(1)
        raw.tap(raw.width // 2, raw.height * .7)
        screenshot('settings-detail.png')
        time.sleep(2)
        after = process_ids()
        metadata['process_ids_before'] = before
        metadata['process_ids_after'] = after
        metadata['system_processes_stable'] = all(before[n] and before[n] == after[n] for n in before)
        shell('setprop log.tag.CausalityGUI S')
        # Flush any OUT from scopes that were active before the switch.
        time.sleep(2)
        stream.terminate()
        stream.wait(timeout=10)
        stream = None
        log_handle.close()
        log_handle = None
        shell('service call SurfaceFlinger 1008 i32 0')
        adb('logcat', '-b', 'main', '-c')
        raw.tap(raw.width // 2, raw.height // 2)
        metadata['off_after_records'] = record_count()
        crashes = adb('logcat', '-b', 'crash', '-d')
        (OUT / 'crash-log.txt').write_text(crashes)
        metadata['crash_records'] = len(re.findall(r'FATAL EXCEPTION|Fatal signal|>>> .* <<<', crashes))
        metadata['completed_utc'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        (OUT / 'metadata.json').write_text(json.dumps(metadata, indent=2) + '\n')
        spec = importlib.util.spec_from_file_location('analyze_gui_trace', ROOT / 'scripts/analyze-gui-trace.py')
        analyzer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(analyzer)
        with (OUT / 'logcat.txt').open() as handle:
            report = analyzer.analyze(handle, metadata)
        spec = importlib.util.spec_from_file_location('gui_pipeline', ROOT/'scripts/analyze-gui-pipeline.py')
        pipeline = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pipeline)
        with (OUT/'logcat.txt').open() as handle:
            rows, parse_errors = analyzer.parse_lines(handle)
        pipeline_report = pipeline.analyze_pipeline(rows, probe_pid=metadata['probe_pid'])
        (OUT/'pipeline-report.json').write_text(json.dumps(pipeline_report, indent=2)+'\n')
        report['checks']['same_input_reaches_latched_renderengine_buffer'] = pipeline_report['passed']
        report['checks']['agent_feedback_runtime_checks'] = all(metadata['agent_feedback_checks'].values())
        report['passed'] = all(report['checks'].values())
        layers = OUT / 'layers'
        layers.mkdir(exist_ok=True)
        with contextlib.ExitStack() as stack:
            handles = {layer: stack.enter_context((layers / (layer + '.log')).open('w'))
                       for layer in report['coverage']}
            with (OUT / 'logcat.txt').open() as handle:
                for line in handle:
                    match = re.search(r'\blayer=(\w+)\s', line)
                    if match and match[1] in handles:
                        handles[match[1]].write(line)
        (OUT / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps({'passed': report['passed'], 'checks': report['checks'],
                          'operations_not_observed': report['operations_not_observed'],
                          'paired_scopes': report['paired_scopes']}, indent=2), flush=True)
        return 0 if report['passed'] else 1
    except BaseException as error:
        metadata['failure'] = str(error)
        (OUT / 'report.json').write_text(json.dumps({'passed': False, 'state': 'failed',
                                                   'failure': str(error)}, indent=2) + '\n')
        raise
    finally:
        shell('setprop log.tag.CausalityGUI S', check=False)
        shell('service call SurfaceFlinger 1008 i32 0', check=False)
        if stream is not None:
            stream.terminate()
            stream.wait(timeout=10)
        if log_handle is not None:
            log_handle.close()
        (OUT / 'metadata.json').write_text(json.dumps(metadata, indent=2) + '\n')


if __name__ == '__main__':
    raise SystemExit(main())
