#!/usr/bin/env python3
"""Collect bounded action evidence; task success requires an explicit UI postcondition."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse
import contextlib
import decimal
import fcntl
import hashlib
import importlib.util
import json
import pathlib
import re
import shlex
import subprocess
import time
import uuid
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('gui_trace_parser', ROOT/'scripts/analyze-gui-trace.py')
TRACE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(TRACE)


def marker_times(lines, action_id):
    result = {}
    for line in lines:
        if 'CausalityAction:' not in line or f'action_id={action_id} ' not in line:
            continue
        timestamp = re.match(r'\s*(\d+\.\d+)\s', line)
        payload_timestamp = re.search(r'\bmono_ns=(\d+)\b', line)
        phase = re.search(r'\bphase=(BEGIN|END)\b', line)
        if phase and (payload_timestamp or timestamp):
            result[phase[1]] = (int(payload_timestamp[1]) if payload_timestamp else
                               int(decimal.Decimal(timestamp[1]) * 1000000000))
    return result


def summarize_hierarchy(xml, expected_package=None, expected_text=None, expected_content_desc=None):
    tree = ET.fromstring(xml)
    nodes = [dict(node.attrib) for node in tree.iter('node')]
    candidates = [n for n in nodes if not expected_package or n.get('package') == expected_package]
    has_condition = expected_text is not None or expected_content_desc is not None
    condition = any((expected_text is None or n.get('text') == expected_text) and
                    (expected_content_desc is None or n.get('content-desc') == expected_content_desc)
                    for n in candidates) if has_condition else None
    return dict(semantic_sha256=hashlib.sha256(json.dumps(nodes, sort_keys=True).encode()).hexdigest(),
                node_count=len(nodes), observed_packages=sorted({n.get('package', '') for n in nodes}),
                expected_package_visible=bool(candidates) if expected_package else None,
                postcondition=condition)


def analyze_action(lines, action, before=None, after=None):
    """Keep interval-based attribution separate from Android's native identity links."""
    lines = list(lines)
    rows, errors = TRACE.parse_lines(lines)
    starts, groups, ends = {}, {}, {}
    for row in rows:
        key = TRACE.scope_key(row)
        groups.setdefault(key, []).append(row)
        if row['phase'] == 'IN':
            starts[key] = row
        elif row['phase'] == 'OUT':
            ends[key] = row
    complete = {k: v for k, v in groups.items() if k in starts and k in ends}
    times = marker_times(lines, action['action_id'])
    event_ids = set()
    event_start_ns = {}
    injected = []
    if 'BEGIN' in times and 'END' in times:
        for key, group in complete.items():
            first = starts[key]
            if first['layer'] != 'InputDispatcher' or first['op'] != 'inject':
                continue
            if not times['BEGIN'] <= first['mono_ns'] <= times['END']:
                continue
            fields = {k: v for row in group if row['phase'] == 'DATA' for k, v in row.items()}
            kind = action['kind']
            if kind in {'tap', 'long_press', 'swipe'}:
                if fields.get('event_type') != '2':
                    continue
                if 'x' not in fields or 'y' not in fields:
                    continue
                x, y = float(fields['x']), float(fields['y'])
                masked = int(fields.get('action', -1)) & 255
                if kind == 'swipe':
                    if not (min(action['x'], action['x2'])-.1 <= x <= max(action['x'], action['x2'])+.1
                            and min(action['y'], action['y2'])-.1 <= y <= max(action['y'], action['y2'])+.1):
                        continue
                    expected_xy = ((action['x'], action['y']) if masked == 0 else
                                   ((action['x2'], action['y2']) if masked == 1 else None))
                    if expected_xy and (abs(x-expected_xy[0]) > .1 or abs(y-expected_xy[1]) > .1):
                        continue
                elif abs(x-action['x']) > .1 or abs(y-action['y']) > .1:
                    continue
            elif kind == 'key' and (fields.get('event_type') != '1' or
                                    int(fields.get('key_code', -1)) != action['key_code']):
                continue
            if int(fields.get('display_id', -1)) != action.get('display_id', 0):
                continue
            eid = TRACE.event_id(first['id'])
            event_ids.add(eid)
            event_start_ns[eid] = max(event_start_ns.get(eid, 0), first['mono_ns'])
            injected.append(dict(event_id=eid, action=int(fields.get('action', -1)),
                                 result=ends[key]['result'] if ends[key]['result_known'] else None,
                                 sync_mode=first['aux'], result_scope=fields.get('result_scope')))

    # Follow explicitly logged event splits rather than silently losing or inventing ancestry.
    changed = True
    while changed:
        changed = False
        for key in complete:
            first, last = starts[key], ends[key]
            if first['layer'] == 'InputDispatcher' and first['op'] == 'splitMotion' and last['out_known']:
                if TRACE.event_id(first['id']) in event_ids:
                    child = TRACE.event_id(last['out_id'])
                    if child not in event_ids:
                        event_ids.add(child)
                        event_start_ns[child] = max(event_start_ns.get(TRACE.event_id(first['id']), 0),
                                                    first['mono_ns'])
                        changed = True

    valid = [row for group in complete.values() for row in group]
    packages = {}
    for key, group in complete.items():
        first = starts[key]
        if first['layer'] == 'ViewRoot' and first['op'] == 'deliverInput':
            for row in group:
                if row['phase'] == 'DATA' and 'package' in row:
                    packages[first['pid']] = row['package']
    expected_package = action.get('expected_package')
    receivers = [r for r in valid if r['layer'] == 'InputReceiver' and r['op'] == 'dispatchInput'
                 and r['phase'] == 'IN' and TRACE.event_id(r['id']) in event_ids
                 and r['mono_ns'] >= event_start_ns[TRACE.event_id(r['id'])]]
    targets = [r for r in receivers if not expected_package or packages.get(r['pid']) == expected_package]
    target_pids = {r['pid'] for r in targets}
    delivery = []
    for receiver in targets:
        eid, seq = TRACE.event_id(receiver['id']), receiver['aux']
        publications = [r for r in valid if r['layer'] == 'InputDispatcher' and r['op'] == 'publish'
                        and r['phase'] == 'IN' and r['aux'] == seq and TRACE.event_id(r['id']) == eid]
        acks = [r for r in valid if r['layer'] == 'InputDispatcher' and r['op'] == 'ack'
                and r['phase'] == 'OUT' and r['id'] == seq and r['out_known']
                and TRACE.event_id(r['out_id']) == eid]
        if publications:
            delivery.append(dict(event_id=eid, dispatch_seq=seq, pid=receiver['pid'],
                                 package=packages.get(receiver['pid']),
                                 ack_observed=bool(acks),
                                 handled=bool(acks[0]['result']) if acks and acks[0]['result_known'] else None))
    frames = [dict(input_id=TRACE.event_id(r['input_id']), vsync_id=r['id'], pid=r['pid'])
              for r in valid if r['layer'] == 'HWUI' and r['op'] == 'drawFrame' and r['phase'] == 'DATA'
              and 'input_id' in r and TRACE.event_id(r['input_id']) in event_ids
              and r['pid'] in target_pids and r['mono_ns'] >= event_start_ns[TRACE.event_id(r['input_id'])]]
    submitted = []
    for key, group in complete.items():
        first, last = starts[key], ends[key]
        if first['layer'] != 'HWUI' or first['op'] != 'render' or not last['out_known']:
            continue
        data = {k: v for row in group if row['phase'] == 'DATA' for k,v in row.items()}
        matches = [f for f in frames if f['pid'] == first['pid'] and f['vsync_id'] == first['id']]
        if matches and data.get('did_draw') == '1' and data.get('did_swap') == '1' and data.get('error') == '0':
            submitted.append(dict(matches[0], frame_number=last['out_id']))
    views = []
    for key, group in complete.items():
        first = starts[key]
        if first['layer'] == 'View' and first['op'] == 'dispatchTouch' and first['pid'] in target_pids \
                and TRACE.event_id(first['id']) in event_ids:
            data = {k: v for row in group if row['phase'] == 'DATA' for k, v in row.items()}
            views.append({k: data.get(k) for k in ('view_instance', 'view_id', 'resource',
                         'view_class', 'package', 'bounds_l', 'bounds_t', 'bounds_r', 'bounds_b')})
    expected_count = 2 if action['kind'] in {'tap', 'key'} else None
    # Exact concurrency-free attribution is not available inside Android. Report the assumption.
    expected_pair = ([e['action'] & 255 for e in injected].count(0) == 1 and
                     [e['action'] & 255 for e in injected].count(1) == 1)
    ambiguous = (not {'BEGIN', 'END'} <= times.keys() or not injected or not expected_pair or
                 (expected_count is not None and len(injected) != expected_count))
    return dict(
        action_id=action['action_id'], action=action,
        correlation_mode='serialized_command_interval_and_event_fields',
        native_action_id_propagated=False, concurrent_external_input_excluded=False,
        correlation_ambiguous=ambiguous, markers=times, injected_events=injected,
        event_ids=sorted(event_ids), delivery=delivery, target_views=views,
        app_input_observed=bool(delivery),
        input_acknowledged=bool(delivery) and all(d['ack_observed'] for d in delivery),
        app_handled=any(d['handled'] is True for d in delivery) if delivery else None,
        input_related_render_attempts=frames, render_attempt_observed=bool(frames),
        input_related_frames=submitted, input_related_frame_observed=bool(submitted),
        command_ui_changes=dict(
            semantic_tree_changed=(before['semantic_sha256'] != after['semantic_sha256'])
                if before and after and before.get('semantic_sha256') and after.get('semantic_sha256') else None,
            screenshot_changed=(before['png_sha256'] != after['png_sha256'])
                if before and after and before.get('png_sha256') and after.get('png_sha256') else None,
            focus_changed=(before.get('focused_window') != after.get('focused_window'))
                if before and after and before.get('focused_window') and after.get('focused_window') else None),
        observation_display_id=0, observation_scope_mismatch=action.get('display_id', 0) != 0,
        goal_postcondition=after.get('postcondition') if after and action.get('display_id', 0) == 0 else None,
        errors=errors,
        limits=['An ACK or frame does not establish task success.',
                'Input attribution assumes serialized collector commands; matching external input can be ambiguous.',
                'Screenshot/tree changes can be unrelated to the command.',
                'A stable accessibility tree does not establish app idleness or display presentation.'])


class AgentFeedbackCollector:
    def __init__(self, output=None, container='causality-aosp-trace', serial='emulator-5556'):
        self.output = pathlib.Path(output or ROOT/'artifacts/gui-actions')
        self.adb_prefix = ['docker', 'exec', container, 'adb', '-s', serial]
        safe_device = re.sub(r'[^A-Za-z0-9_-]', '_', container+'-'+serial)
        self.lock_path = ROOT/'aosp-runtime'/('agent-collector-'+safe_device+'.lock')

    def adb(self, *args, binary=False, timeout=60):
        return subprocess.run(self.adb_prefix+list(args), capture_output=True,
                              text=not binary, timeout=timeout, check=True).stdout

    def shell(self, command, **kwargs):
        return self.adb('shell', command, **kwargs).strip()

    def snapshot(self, folder, name, expected_text=None, expected_content_desc=None,
                 expected_package=None):
        record = {'errors': []}
        try:
            png = self.adb('exec-out', 'screencap', '-p', binary=True)
            (folder/(name+'.png')).write_bytes(png)
            record['png_sha256'] = hashlib.sha256(png).hexdigest()
        except (subprocess.SubprocessError, OSError) as error:
            record['errors'].append('screenshot: '+str(error))
        try:
            self.shell('uiautomator dump /data/local/tmp/agent-trace.xml', timeout=45)
            xml = self.shell('cat /data/local/tmp/agent-trace.xml')
            (folder/(name+'.xml')).write_text(xml+'\n')
            record.update(summarize_hierarchy(xml, expected_package, expected_text, expected_content_desc))
        except (subprocess.SubprocessError, OSError, ET.ParseError) as error:
            record['errors'].append('hierarchy: '+str(error))
            record['postcondition'] = None
        try:
            windows = self.shell('dumpsys window')
            (folder/(name+'.windows.txt')).write_text(windows+'\n')
            focus = re.search(r'mCurrentFocus=(.*)', windows)
            record['focused_window'] = focus[1] if focus else None
        except subprocess.SubprocessError as error:
            record['errors'].append('window: '+str(error))
        record['host_observed_monotonic_ns'] = time.monotonic_ns()
        return record

    def run_action(self, kind, *, x=None, y=None, x2=None, y2=None, duration_ms=1000,
                   key_code=None, display_id=0, expected_package=None,
                   expected_text=None, expected_content_desc=None, label=None):
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        with self.lock_path.open('a+') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            return self._run_action_locked(kind, x=x, y=y, x2=x2, y2=y2, duration_ms=duration_ms,
                key_code=key_code, display_id=display_id, expected_package=expected_package,
                expected_text=expected_text, expected_content_desc=expected_content_desc, label=label)

    def _run_action_locked(self, kind, *, x, y, x2, y2, duration_ms,
                           key_code, display_id, expected_package,
                           expected_text, expected_content_desc, label):
        action_id = uuid.uuid4().hex
        folder = self.output/action_id
        folder.mkdir(parents=True)
        action = dict(action_id=action_id, kind=kind, display_id=display_id,
                      expected_package=expected_package, expected_text=expected_text,
                      expected_content_desc=expected_content_desc, label=label)
        prefix = ['input', '-d', str(int(display_id))]
        if kind == 'tap':
            command = prefix+['tap', str(float(x)), str(float(y))]
            action.update(x=float(x), y=float(y))
        elif kind in {'long_press', 'swipe'}:
            x2 = x if kind == 'long_press' else x2
            y2 = y if kind == 'long_press' else y2
            command = prefix+['swipe', str(float(x)), str(float(y)), str(float(x2)),
                              str(float(y2)), str(int(duration_ms))]
            action.update(x=float(x), y=float(y), x2=float(x2), y2=float(y2))
        elif kind == 'key':
            command = prefix+['keyevent', str(int(key_code))]
            action['key_code'] = int(key_code)
        else:
            raise ValueError('Unsupported action: '+kind)
        previous = None
        stream = None
        try:
            previous = self.shell('getprop log.tag.CausalityGUI')
            abi = self.shell('getprop ro.product.cpu.abi')
            marker = ROOT/'trace_probe/build'/('trace-marker-'+abi)
            if not marker.is_file():
                raise RuntimeError('Build the trace fixture/markers first: scripts/build-trace-probe.sh')
            self.adb('push', str(marker).replace(str(ROOT), '/workspaces/CausalityFlinger', 1),
                     '/data/local/tmp/causality-trace-marker')
            self.shell('chmod 755 /data/local/tmp/causality-trace-marker')
            before = self.snapshot(folder, 'before')
            self.shell('setprop log.tag.CausalityGUI D')
            with (folder/'logcat.txt').open('wb') as log:
                stream = subprocess.Popen(self.adb_prefix+['logcat', '-b', 'main', '-T', '1',
                    '-v', 'threadtime', '-v', 'monotonic', '-v', 'usec',
                    '-s', 'CausalityGUI:I', 'CausalityAction:I', '*:S'], stdout=log, stderr=subprocess.STDOUT)
                time.sleep(.25)
                # Unique markers and native event fields identify candidates; no global action property is used.
                begin = '/data/local/tmp/causality-trace-marker '+action_id+' BEGIN'
                end = '/data/local/tmp/causality-trace-marker '+action_id+' END'
                self.shell('set -e\n'+begin+'\n'+shlex.join(command)+'\n'+end)
                time.sleep(.6)
                initial_after = self.snapshot(folder, 'after-first', expected_text, expected_content_desc,
                                              expected_package)
                time.sleep(.25)
                after = self.snapshot(folder, 'after', expected_text, expected_content_desc, expected_package)
                after['semantic_tree_stable_two_samples'] = (
                    initial_after['semantic_sha256'] == after['semantic_sha256']
                    if initial_after.get('semantic_sha256') and after.get('semantic_sha256') else None)
                time.sleep(.2)
                stream.terminate()
                stream.wait(timeout=10)
                stream = None
            with (folder/'logcat.txt').open() as handle:
                feedback = analyze_action(handle, action, before, after)
            feedback.update(before=before, after=after, artifact_directory=str(folder))
            (folder/'feedback.json').write_text(json.dumps(feedback, indent=2)+'\n')
            return feedback
        except BaseException as error:
            (folder/'feedback.json').write_text(json.dumps(dict(action_id=action_id, action=action,
                state='collector_error', error=str(error), app_input_observed=None,
                input_acknowledged=None, goal_postcondition=None), indent=2)+'\n')
            raise
        finally:
            if stream is not None:
                stream.terminate()
                stream.wait(timeout=10)
            if previous is not None:
                self.shell('setprop log.tag.CausalityGUI '+shlex.quote(previous))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kind', choices=['tap', 'long_press', 'swipe', 'key'])
    parser.add_argument('--x', type=float)
    parser.add_argument('--y', type=float)
    parser.add_argument('--x2', type=float)
    parser.add_argument('--y2', type=float)
    parser.add_argument('--key-code', type=int)
    parser.add_argument('--duration-ms', type=int, default=1000)
    parser.add_argument('--display-id', type=int, default=0)
    parser.add_argument('--expected-package')
    parser.add_argument('--expected-text')
    parser.add_argument('--expected-content-desc')
    args = vars(parser.parse_args())
    kind = args.pop('kind')
    feedback = AgentFeedbackCollector().run_action(kind, **args)
    print(json.dumps(feedback, indent=2))
    return 1 if feedback['goal_postcondition'] is False else 0


if __name__ == '__main__':
    raise SystemExit(main())
