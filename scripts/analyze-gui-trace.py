#!/usr/bin/env python3
"""Validate real CausalityGUI scopes and their existing Android correlation IDs."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse
import collections
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
NUMBERS = {'schema', 'span', 'mono_ns', 'pid', 'tid', 'id', 'aux', 'out_known',
           'out_id', 'result_known', 'result', 'duration_ns'}


def parse_lines(lines):
    rows = []
    errors = []
    for number, line in enumerate(lines, 1):
        if 'schema=1 layer=' not in line:
            continue
        fields = dict(token.split('=', 1) for token in line[line.index('schema=1 '):].split()
                      if '=' in token)
        try:
            for key in NUMBERS:
                fields[key] = int(fields[key])
            assert fields['phase'] in {'IN', 'OUT', 'DATA'}
            for key in ('layer', 'op', 'id_kind'):
                assert fields[key]
        except (ValueError, KeyError, AssertionError):
            errors.append(f'malformed record at line {number}')
            continue
        rows.append(fields)
    return rows, errors


def scope_key(row):
    return tuple(row[key] for key in ('pid', 'tid', 'layer', 'op', 'span'))


def event_id(value):
    # InputEvent.getId() is signed Java int; native event IDs are uint32_t.
    return int(value) & 0xffffffff


def analyze(lines, metadata=None, manifest=None):
    rows, errors = parse_lines(lines)
    manifest = manifest if manifest is not None else json.loads(
        (ROOT / 'instrumentation/probes.json').read_text())
    metadata = metadata or {}
    app_pid = metadata.get('probe_pid')
    opened, complete, orphan_out = {}, [], 0
    for row in rows:
        key = scope_key(row)
        if row['mono_ns'] < row['span'] or row['duration_ns'] != row['mono_ns'] - row['span']:
            errors.append(f'invalid monotonic timestamp/duration {key}')
        if row['phase'] == 'IN':
            if key in opened:
                errors.append(f'duplicate scope {key}')
            opened[key] = row
        elif row['phase'] == 'OUT':
            start = opened.pop(key, None)
            if start is None:
                orphan_out += 1
                continue
            if row['mono_ns'] < start['mono_ns'] or row['duration_ns'] < 0:
                errors.append(f'negative scope duration {key}')
            for field in ('id_kind', 'id', 'aux'):
                if row[field] != start[field]:
                    errors.append(f'scope identity changed: {field} {key}')
            complete.append((start, row))
    completed_keys = {scope_key(start) for start, _ in complete}
    valid = [r for r in rows if scope_key(r) in completed_keys]
    counts = collections.Counter((a['layer'], a['op']) for a, _ in complete)
    layer_counts = collections.Counter(a['layer'] for a, _ in complete)
    expected_layers = sorted({p['layer'] for p in manifest})
    missing_layers = sorted(set(expected_layers) - layer_counts.keys())
    missing_ops = sorted({(p['layer'], p['operation']) for p in manifest} - counts.keys())

    def select(layer, op, phase='IN', fixture=False):
        return [r for r in valid if r['layer'] == layer and r['op'] == op
                and r['phase'] == phase and (not fixture or app_pid is None or r['pid'] == app_pid)]

    def ids(layer, op, fixture=False):
        return {event_id(r['id']) for r in select(layer, op, fixture=fixture)}

    input_chains = {}
    for kind in ('Motion', 'Key'):
        parts = [ids('InputReader', 'notify' + kind),
                 ids('InputDispatcher', 'notify' + kind), ids('InputDispatcher', 'publish'),
                 ids('InputReceiver', 'dispatchInput', True),
                 ids('ViewRoot', 'deliverInput', True), ids('ViewRoot', 'finishInput', True),
                 ids('InputReceiver', 'finishInput', True),
                 {event_id(r['out_id']) for r in select('InputDispatcher', 'ack', 'OUT')
                  if r['out_known']}]
        common = set.intersection(*parts)
        input_chains[kind.lower()] = sorted(common)

    input_ids = set(input_chains['motion']) | set(input_chains['key'])
    raw_rows = select('InputReader', 'readBatch', 'DATA')
    raw_matches = {}
    for kind, raw_type in [('motion', 0), ('key', 1)]:
        raw_times = {int(r['raw_time_ns']) for r in raw_rows
                     if int(r.get('type', -1)) == raw_type and 'raw_time_ns' in r}
        raw_matches[kind] = sorted({event_id(r['id'])
                                    for r in select('InputReader', 'notify' + kind.title())
                                    if r['aux'] in raw_times} & set(input_chains[kind]))
    bridges = [dict(input_id=event_id(r['input_id']), vsync_id=r['id'], pid=r['pid'])
               for r in select('HWUI', 'drawFrame', 'DATA', True)
               if 'input_id' in r and event_id(r['input_id']) in input_ids]
    transactions = ({r['id'] for r in select('SurfaceControl', 'apply')}
                    & {r['id'] for r in select('SurfaceFlinger', 'transaction')})
    queued = {(r['id'], r['out_id']) for r in select('BufferQueue', 'queue', 'OUT')
              if r['out_known']}
    acquired = {(r['id'], r['out_id']) for r in select('BufferQueue', 'acquire', 'OUT')
                if r['out_known']}
    buffer_pairs = queued & acquired
    timelines = [dict(input_id=event_id(r['id']), gpu_completed_ns=int(r['gpu_completed_ns']),
                      present_ns=int(r['present_ns']))
                 for r in select('InputReceiver', 'reportTimeline', 'DATA', True)
                 if 'gpu_completed_ns' in r and 'present_ns' in r]
    required_ops = [('InputReader', 'readBatch'), ('InputReader', 'notifyMotion'),
                    ('InputReader', 'notifyKey'), ('InputDispatcher', 'publish'),
                    ('InputDispatcher', 'ack'), ('InputReceiver', 'dispatchInput'),
                    ('InputReceiver', 'finishInput')]
    checks = {
        'all_layers_have_paired_io': not missing_layers,
        'required_input_operations_have_paired_io': all(counts[p] for p in required_ops),
        'raw_motion_to_app_and_ack': bool(input_chains['motion']),
        'raw_key_to_app_and_ack': bool(input_chains['key']),
        'raw_motion_timestamp_to_event_id': bool(raw_matches['motion']),
        'raw_key_timestamp_to_event_id': bool(raw_matches['key']),
        'input_to_hwui_vsync': bool(bridges),
        'transaction_to_surfaceflinger': bool(transactions),
        'buffer_queue_to_acquire': bool(buffer_pairs),
        'valid_records_and_durations': not errors,
    }
    if metadata:
        checks.update({
            'logging_disabled_by_default': metadata.get('off_before_records') == 0,
            'logging_can_be_disabled_again': metadata.get('off_after_records') == 0,
            'raw_touch_updates_screen': metadata.get('counter_after_touch') == 1,
            'raw_key_updates_screen': metadata.get('counter_after_key') == 2,
            'system_processes_stable': metadata.get('system_processes_stable') is True,
            'no_runtime_crash': metadata.get('crash_records', 1) == 0,
        })
    return {
        'passed': all(checks.values()), 'checks': checks, 'records': len(rows),
        'paired_scopes': len(complete), 'missing_layers': missing_layers,
        'operations_not_observed': [f'{a}.{b}' for a, b in missing_ops],
        'coverage': {layer: {op: counts[(layer, op)] for op in sorted(
            {p['operation'] for p in manifest if p['layer'] == layer})}
                     for layer in expected_layers},
        'input_event_chains': input_chains, 'raw_batch_to_input_ids': raw_matches,
        'input_to_frame_examples': bridges[:20],
        'matched_transaction_count': len(transactions),
        'matched_queue_frame_count': len(buffer_pairs),
        'actual_timeline_examples': timelines[:20],
        'capture_edge_scopes': {'unfinished_in': len(opened), 'orphan_out': orphan_out},
        'present_fences_supported': metadata.get('present_fences_supported'),
        'errors': errors[:30],
        'limits': ['CPU scope durations include logging overhead.',
                   'RenderEngine OUT means CPU submission, not GPU/display completion.',
                   'Only reportTimeline GPU/present fields represent actual completion times.',
                   'Capture-edge scopes are reported separately and excluded from coverage.'],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=pathlib.Path)
    parser.add_argument('--metadata', type=pathlib.Path)
    parser.add_argument('--output', type=pathlib.Path)
    args = parser.parse_args()
    metadata = json.loads(args.metadata.read_text()) if args.metadata else None
    with args.log.open(errors='replace') as handle:
        result = analyze(handle, metadata)
    formatted = json.dumps(result, indent=2) + '\n'
    if args.output:
        args.output.write_text(formatted)
    else:
        print(formatted, end='')
    print(f"{'PASS' if result['passed'] else 'FAIL'}: {result['paired_scopes']} paired scopes; "
          f"missing layers={result['missing_layers']}", file=sys.stderr)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
