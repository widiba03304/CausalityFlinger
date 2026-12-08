#!/usr/bin/env python3
"""Join one input's actual IDs through CPU submission; never infer display completion."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse
import collections
import importlib.util
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('gui_trace_schema', ROOT / 'scripts/analyze-gui-trace.py')
SCHEMA = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SCHEMA)
PENDING_TIME = (1 << 63) - 1


def integer(value, default=None):
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


def event(value):
    number = integer(value)
    return SCHEMA.event_id(number) if number is not None else None


def txid(value):
    number = integer(value)
    return number & ((1 << 64) - 1) if number is not None else None


def value(scope, key, default=None):
    for row in reversed(scope['data']):
        if key in row:
            return row[key]
    return default


def number(scope, key, default=None):
    return integer(value(scope, key), default)


def complete_scopes(rows):
    groups = collections.defaultdict(list)
    malformed = 0
    for row in rows:
        try:
            groups[SCHEMA.scope_key(row)].append(row)
        except KeyError:
            malformed += 1
    scopes, invalid, unpaired = [], 0, 0
    for records in groups.values():
        starts = [r for r in records if r.get('phase') == 'IN']
        ends = [r for r in records if r.get('phase') == 'OUT']
        if len(starts) != 1 or len(ends) != 1:
            unpaired += 1
            continue
        start, end = starts[0], ends[0]
        try:
            identities_match = all(r[k] == start[k] for r in records for k in ('id_kind', 'id', 'aux'))
            times_valid = (end['mono_ns'] >= start['mono_ns'] and all(
                r['mono_ns'] >= r['span'] and r['duration_ns'] == r['mono_ns'] - r['span']
                and start['mono_ns'] <= r['mono_ns'] <= end['mono_ns'] for r in records))
        except (KeyError, TypeError):
            identities_match, times_valid = False, False
        if not identities_match or not times_valid:
            invalid += 1
            continue
        scopes.append({'start': start, 'end': end,
                       'data': [r for r in records if r.get('phase') == 'DATA']})
    return scopes, {'malformed': malformed, 'invalid': invalid, 'unpaired': unpaired}


def success(scope):
    return scope['end'].get('result_known') == 1 and scope['end'].get('result') == 0


def inside(inner, outer):
    return (inner['start']['pid'] == outer['start']['pid']
            and outer['start']['mono_ns'] <= inner['start']['mono_ns']
            and inner['end']['mono_ns'] <= outer['end']['mono_ns'])


def analyze_pipeline(rows, probe_pid=None):
    """Return global coverage separately from strict, same-input submission chains.

    ``passed`` requires at least one complete input-to-RenderEngine submission chain
    and an associated present-fence capability observation, not physical display success.
    Input events without a new frame are retained as partial chains; not every input
    is expected to invalidate a View. Caller-owned row dictionaries are never changed.
    """
    scopes, rejected = complete_scopes(rows)
    by_op = collections.defaultdict(list)
    for scope in scopes:
        s = scope['start']
        by_op[(s['layer'], s['op'])].append(scope)

    def get(layer, op):
        return by_op[(layer, op)]

    origins, edges = [], collections.defaultdict(set)
    for op in ('notifyMotion', 'notifyKey'):
        for scope in get('InputReader', op):
            eid = event(scope['start']['id'])
            if eid:
                origins.append({'kind': 'reader', 'event_id': eid,
                                'source_scope_span': scope['start']['span']})
    for scope in get('InputDispatcher', 'inject'):
        eid = event(scope['start']['id'])
        entries = set()
        for row in scope['data']:
            parent, child = event(row.get('source_event_id')), event(row.get('entry_id'))
            if parent == eid and child is not None:
                entries.add(child)
        if eid is not None:
            origins.append({'kind': 'injected', 'event_id': eid,
                            'source_scope_span': scope['start']['span'],
                            'entry_event_ids': sorted(entries),
                            'injection_result': scope['end'].get('result')
                            if scope['end'].get('result_known') else None})
    for scope in get('InputDispatcher', 'splitMotion'):
        for row in scope['data']:
            parent, child = event(row.get('parent_event_id')), event(row.get('child_event_id'))
            if integer(row.get('split_valid')) == 1 and parent is not None and child is not None:
                edges[parent].add(child)

    def descendants(root):
        seen, pending = set(), [root]
        while pending:
            node = pending.pop()
            if node not in seen:
                seen.add(node)
                pending.extend(edges[node] - seen)
        return seen

    receiver, publish, ack = collections.defaultdict(list), collections.defaultdict(list), {}
    for scope in get('InputReceiver', 'dispatchInput'):
        s = scope['start']
        receiver[(event(s['id']), s['pid'])].append(scope)
    for scope in get('InputDispatcher', 'publish'):
        if success(scope):
            publish[(event(scope['start']['id']), scope['start']['aux'])].append(scope)
    for scope in get('InputDispatcher', 'ack'):
        if scope['end'].get('out_known'):
            ack[(event(scope['end']['out_id']), scope['start']['id'])] = scope
    app_ops = {}
    for layer, op in [('ViewRoot', 'deliverInput'), ('ViewRoot', 'finishInput'),
                      ('InputReceiver', 'finishInput')]:
        app_ops[(layer, op)] = {(event(s['start']['id']), s['start']['pid'])
                                for s in get(layer, op)}

    def delivery(eid, pid):
        if not all((eid, pid) in ids for ids in app_ops.values()):
            return None
        for received in receiver[(eid, pid)]:
            seq = received['start']['aux']
            for sent in publish[(eid, seq)]:
                target_pid = number(sent, 'target_pid')
                response = ack.get((eid, seq))
                if ((target_pid is None or target_pid == pid) and response is not None
                        and sent['start']['mono_ns'] <= received['start']['mono_ns']
                        and response['start']['mono_ns'] >= received['start']['mono_ns']):
                    return {'dispatch_seq': seq, 'handled': response['start']['aux'],
                            'receiver_span': received['start']['span']}
        return None

    draws = collections.defaultdict(list)
    renders = collections.defaultdict(list)
    buffers = collections.defaultdict(list)
    sf_transactions = collections.defaultdict(list)
    latches = collections.defaultdict(list)
    composites = collections.defaultdict(list)
    engine_buffers = collections.defaultdict(list)
    present = collections.defaultdict(list)
    surface_stats = collections.defaultdict(list)
    applies = {txid(s['start']['id']) for s in get('SurfaceControl', 'apply') if success(s)}

    for scope in get('HWUI', 'drawFrame'):
        eid = event(value(scope, 'input_id'))
        if eid and (probe_pid is None or scope['start']['pid'] == probe_pid):
            draws[eid].append(scope)
    for scope in get('HWUI', 'render'):
        s = scope['start']
        if (scope['end'].get('out_known') and success(scope) and number(scope, 'did_swap') == 1
                and number(scope, 'did_draw') == 1 and number(scope, 'error') == 0
                and number(scope, 'skipped') == 0):
            renders[(s['pid'], s['id'])].append(scope)
    for scope in get('SurfaceControl', 'setBuffer'):
        if scope['end'].get('out_known') and success(scope) and number(scope, 'buffer_id'):
            buffers[(scope['start']['pid'], scope['end']['out_id'])].append(scope)
    for scope in get('SurfaceFlinger', 'transaction'):
        if success(scope):
            v = number(scope, 'vsync_id')
            members = {txid(scope['start']['id'])} | {
                txid(r['merged_transaction_id']) for r in scope['data'] if 'merged_transaction_id' in r}
            frames = {integer(r['frame_number']) for r in scope['data'] if 'frame_number' in r}
            for transaction in members:
                for frame in frames:
                    sf_transactions[(v, transaction, frame)].append(scope)
    for scope in get('SurfaceFlinger', 'latch'):
        if (scope['end'].get('out_known') and number(scope, 'new_buffer_latched') == 1
                and number(scope, 'buffer_present') == 1):
            latches[(scope['start']['id'], scope['end']['out_id'],
                     number(scope, 'active_buffer_id'))].append(scope)
    for scope in get('SurfaceFlinger', 'composite'):
        composites[(scope['start']['pid'], scope['start']['id'])].append(scope)
    for scope in get('RenderEngine', 'submitLayers'):
        if success(scope):
            for bid in {integer(r['input_buffer_id']) for r in scope['data'] if 'input_buffer_id' in r}:
                engine_buffers[bid].append(scope)
    for scope in get('SurfaceFlinger', 'presentFence'):
        present[(scope['start']['pid'], scope['start']['id'])].append(scope)
    for scope in get('HWUI', 'surfaceStats'):
        s = scope['start']
        surface_stats[(s['pid'], s['id'], s['aux'])].append(scope)

    def gpu_observation(pid, frame, surface, vsync):
        for scope in surface_stats[(pid, frame, surface)]:
            timestamp = number(scope, 'gpu_completed_ns')
            if (number(scope, 'frame_info_found') == 1 and number(scope, 'vsync_id') == vsync
                    and number(scope, 'gpu_completed_known') == 1 and timestamp is not None
                    and 0 < timestamp < PENDING_TIME):
                return {'status': 'known', 'gpu_completed_ns': timestamp,
                        'source': 'HWUI.surfaceStats.buffer_acquire_timestamp'}
        return {'status': 'unknown', 'gpu_completed_ns': None}

    def presentation_observation(candidates, composite):
        observations = []
        for scope in candidates:
            if not inside(scope, composite):
                continue
            supported, known = number(scope, 'present_fences_supported'), number(scope, 'present_time_known')
            timestamp = number(scope, 'present_time_ns')
            status = 'unknown'
            if supported == 0:
                status = 'unsupported'
            elif (supported == 1 and known == 1 and number(scope, 'present_fence_valid') == 1
                  and timestamp is not None and 0 < timestamp < PENDING_TIME):
                status = 'known'
            observations.append({'display_id': scope['start']['aux'], 'status': status,
                                 'supported': supported, 'present_time_ns': timestamp if status == 'known' else None})
        # No layer-to-display routing is recorded; don't choose a display on multi-display captures.
        if len({o['display_id'] for o in observations}) > 1:
            return {'status': 'ambiguous_display', 'observations': observations}
        if observations:
            return dict(observations[0], observations=observations)
        return {'status': 'unknown', 'observations': []}

    stages = ['input_origin', 'app_delivery_and_ack', 'hwui_frame_attribution', 'successful_swap',
              'surface_transaction', 'surfaceflinger_transaction', 'new_buffer_latched',
              'renderengine_submission', 'present_fence_observation']
    stage_totals = collections.Counter()
    events, chain_examples, unique_chains = [], [], set()
    ambiguous_routes, ambiguous_examples = 0, []
    complete_count, display_known, gpu_known = 0, 0, 0
    all_display_statuses = set()
    for origin in sorted(origins, key=lambda o: (o['event_id'], o['source_scope_span'])):
        root = origin['event_id']
        # A MotionEvent source ID can be reused by separate injection calls. Only
        # this exact injection scope's recorded queue entries belong to this origin.
        eligible = (set().union(*(descendants(e) for e in origin['entry_event_ids']))
                    if origin['kind'] == 'injected' else descendants(root))
        lineage = eligible | {root}
        reached = {'input_origin'}
        event_chains = []
        for leaf in sorted(eligible):
            for draw in draws[leaf]:
                pid, vsync = draw['start']['pid'], draw['start']['id']
                if draw['start']['mono_ns'] < origin['source_scope_span']:
                    continue
                delivered = delivery(leaf, pid)
                if delivered is None:
                    continue
                reached.update(['app_delivery_and_ack', 'hwui_frame_attribution'])
                for render in renders[(pid, vsync)]:
                    if not inside(render, draw) or render['start']['tid'] != draw['start']['tid']:
                        continue
                    recorded_input = event(value(render, 'input_id'))
                    if recorded_input is not None and recorded_input != leaf:
                        continue
                    reached.add('successful_swap')
                    frame = render['end']['out_id']
                    for buffer in buffers[(pid, frame)]:
                        transaction = txid(buffer['start']['id'])
                        sf_matches = sf_transactions[(vsync, transaction, frame)]
                        if transaction in applies:
                            reached.add('surface_transaction')
                        for received_tx in sf_matches:
                            sf_transaction = txid(received_tx['start']['id'])
                            if transaction not in applies and sf_transaction not in applies:
                                continue
                            reached.update(['surface_transaction', 'surfaceflinger_transaction'])
                            layer, bid = number(buffer, 'layer_id'), number(buffer, 'buffer_id')
                            for latch in latches[(layer, frame, bid)]:
                                # Receiving this transaction precedes latching this exact buffer.
                                if latch['start']['mono_ns'] < received_tx['start']['mono_ns']:
                                    continue
                                reached.add('new_buffer_latched')
                                if number(latch, 'vsync_known') != 1:
                                    continue
                                sf_vsync = number(latch, 'vsync_id')
                                sf_pid = latch['start']['pid']
                                for composite in composites[(sf_pid, sf_vsync)]:
                                    if composite['start']['mono_ns'] < latch['start']['mono_ns']:
                                        continue
                                    engines = [s for s in engine_buffers[bid] if inside(s, composite)]
                                    if not engines:
                                        continue
                                    reached.add('renderengine_submission')
                                    key = (root, origin['source_scope_span'], leaf, pid, vsync,
                                           draw['start']['span'],
                                           frame, transaction, bid, sf_vsync)
                                    if key in unique_chains:
                                        continue
                                    unique_chains.add(key)
                                    presentation = presentation_observation(present[(sf_pid, sf_vsync)], composite)
                                    if presentation['observations']:
                                        reached.add('present_fence_observation')
                                    gpu = gpu_observation(pid, frame, number(render, 'surface_id'), vsync)
                                    entry = {
                                        'origin_event_id': root, 'dispatched_event_id': leaf,
                                        'source_scope_span': origin['source_scope_span'],
                                        'hwui_draw_span': draw['start']['span'],
                                        'event_lineage_ids': sorted(lineage), 'app_pid': pid,
                                        'dispatch_seq': delivered['dispatch_seq'], 'handled': delivered['handled'],
                                        'app_vsync_id': vsync, 'frame_number': frame,
                                        'transaction_id': transaction, 'sf_transaction_id': sf_transaction,
                                        'layer_id': layer, 'buffer_id': bid, 'sf_vsync_id': sf_vsync,
                                        'renderengine_output_buffer_id': engines[0]['start']['id'],
                                        'submission_chain_complete': True,
                                        'gpu_completion': gpu, 'display_completion': presentation,
                                    }
                                    event_chains.append(entry)
        # Two CanvasContexts may reuse the same pid/frame/vsync tuple. Without
        # an explicit HWUI-surface-to-SF-layer key, multiple surviving targets
        # are alternatives, not evidence that one input reached both buffers.
        targets = collections.defaultdict(set)
        for chain in event_chains:
            targets[chain['hwui_draw_span']].add((chain['layer_id'], chain['buffer_id']))
        ambiguous_draws = {span for span, values in targets.items() if len(values) > 1}
        verified = []
        for chain in event_chains:
            if chain['hwui_draw_span'] in ambiguous_draws:
                ambiguous_routes += 1
                if len(ambiguous_examples) < 10:
                    ambiguous_examples.append(dict(chain, submission_chain_complete=False,
                                                   reason='ambiguous_hwui_surface_to_layer'))
            else:
                verified.append(chain)
                all_display_statuses.add(chain['display_completion']['status'])
                if len(chain_examples) < 30:
                    chain_examples.append(chain)
        event_chains = verified
        if ambiguous_draws and not verified:
            reached.difference_update(stages[4:])
        # An input can be delivered without producing a new frame.
        if any(delivery(leaf, pid) for leaf in eligible for eid, pid in receiver if eid == leaf
               and (probe_pid is None or pid == probe_pid)):
            reached.add('app_delivery_and_ack')
        for stage in reached:
            stage_totals[stage] += 1
        complete_count += bool(event_chains)
        display_known += sum(c['display_completion']['status'] == 'known' for c in event_chains)
        gpu_known += sum(c['gpu_completion']['status'] == 'known' for c in event_chains)
        if len(events) < 100:
            events.append(dict(origin, lineage_ids=sorted(lineage),
                               reached_stages=[s for s in stages if s in reached],
                               last_observed_stage=next(s for s in reversed(stages) if s in reached),
                               submission_chain_count=len(event_chains)))

    global_stages = {f'{layer}.{op}': len(values) for (layer, op), values in sorted(by_op.items())}
    checks = {
        'complete_input_to_renderengine_chain': complete_count > 0,
        'linked_present_fence_capability_observed': stage_totals['present_fence_observation'] > 0,
        'valid_complete_scope_records': rejected['malformed'] == 0 and rejected['invalid'] == 0,
    }
    display_status = ('known_for_some_frames' if display_known else
                      'unsupported' if all_display_statuses == {'unsupported'} else 'unknown')
    return {
        'passed': all(checks.values()), 'verification_scope': 'same_input_to_cpu_submission_and_fence_capability',
        'checks': checks, 'observed_complete_scopes_by_operation': global_stages,
        'input_event_count': len(origins), 'input_events_with_complete_submission_chain': complete_count,
        'input_event_stage_counts': {stage: stage_totals[stage] for stage in stages},
        'scope_records_excluded': rejected, 'same_input_chain_examples': chain_examples,
        'ambiguous_route_count': ambiguous_routes, 'ambiguous_route_examples': ambiguous_examples,
        'input_event_details': events, 'actual_gpu_completion_count': gpu_known,
        'actual_display_completion_count': display_known, 'display_completion_status': display_status,
        'limits': [
            'Global operation coverage does not establish a same-input chain.',
            'PASS means CPU submission plus linked fence-capability observation, not task/display success.',
            'No physical presentation timestamp is inferred from CPU OUT, fence FD, or frame production.',
            'Some inputs legitimately produce no new frame; missing links remain partial/unverified.',
            'Legacy latch has no current SF vsync ID; no presentation association is inferred from time alone.',
            'Multiple physical displays need explicit layer-to-display routing before selecting completion.',
            'Multiple SF-layer candidates for one HWUI frame are rejected as ambiguous.',
            'Hardware-only composition may bypass RenderEngine and is not a complete route in this checker.',
            'Dirty regions and Android input-frame attribution do not prove a semantic or pixel change.',
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=pathlib.Path)
    parser.add_argument('--probe-pid', type=int)
    parser.add_argument('--output', type=pathlib.Path)
    args = parser.parse_args()
    with args.log.open(errors='replace') as handle:
        rows, errors = SCHEMA.parse_lines(handle)
    report = analyze_pipeline(rows, args.probe_pid)
    report['parse_errors'] = errors
    if errors:
        report['passed'] = False
    formatted = json.dumps(report, indent=2) + '\n'
    if args.output:
        args.output.write_text(formatted)
    else:
        print(formatted, end='')
    print(f"{'PASS' if report['passed'] else 'FAIL'}: "
          f"{report['input_events_with_complete_submission_chain']} input events linked through submission; "
          f"display={report['display_completion_status']}", file=sys.stderr)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
