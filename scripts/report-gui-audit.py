#!/usr/bin/env python3
"""Join the source audit with execution evidence without treating source-only branches as tested."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import datetime
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'artifacts/gui-trace'


def main():
    source = json.loads((ROOT/'instrumentation/pipeline-audit.json').read_text())
    scopes = json.loads((OUT/'report.json').read_text())
    pipeline = json.loads((OUT/'pipeline-report.json').read_text())
    actions = json.loads((OUT/'agent-feedback-report.json').read_text())
    metadata = json.loads((OUT/'metadata.json').read_text())
    counts = {layer+'.'+op: count for layer, ops in scopes['coverage'].items() for op,count in ops.items()}
    feedback = [json.loads((Path(action['artifact_directory'])/'feedback.json').read_text())
                for action in actions['actions'].values()]
    host_markers = bool(feedback) and all({'BEGIN','END'} <= f['markers'].keys() for f in feedback)
    host_snapshots = bool(feedback) and all(not f['before']['errors'] and not f['after']['errors']
                                          for f in feedback)
    steps = []
    for step in source['steps']:
        no = step['step']
        observed = {op: counts.get(op,0) for op in step['layer_ops']}
        note = step['remaining_gap']
        if no == 1:
            status = 'runtime_verified' if host_markers else 'not_verified'
        elif no == 3:
            status = 'virtual_evdev_boundary_only'
        elif no == 15:
            status = 'runtime_verified' if host_snapshots else 'not_verified'
        elif no == 30:
            status = 'runtime_verified' if actions['passed'] else 'not_verified'
        elif no == 28 and not metadata.get('present_fences_supported'):
            status = 'not_observed_display_fences_unsupported'
        elif observed and all(observed.values()):
            status = 'runtime_operations_observed'
        elif any(observed.values()):
            status = 'partially_observed'
        else:
            status = 'source_checked_not_exercised'
        if no == 13:
            note = 'Public InputConnection API calls verified in an EditText fixture. Software keyboard service IPC remains untested.'
        if no == 29:
            note = 'Fence capability/state observed at runtime; actual display presentation remains unsupported.'
        steps.append(dict(step=no,title=step['title'],status=status,
                          operation_pairs=observed,limitations=note))
    report = dict(
        generated_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        passed=scopes['passed'] and pipeline['passed'] and actions['passed'],
        source_steps=len(steps),runtime_steps=sum(s['status'] in {'runtime_verified','runtime_operations_observed'}
                                                for s in steps),
        scope_summary=dict(layers=len(scopes['coverage']),paired_scopes=scopes['paired_scopes'],
                           operations_not_observed=scopes['operations_not_observed']),
        same_input_submission_chains=pipeline['input_events_with_complete_submission_chain'],
        gpu_completions=pipeline['actual_gpu_completion_count'],
        display_completions=pipeline['actual_display_completion_count'],
        display_completion_status=pipeline['display_completion_status'],
        agent_runtime_checks=actions['checks'],steps=steps,
        limits=['Operation presence is counted separately from same-input causal links.',
                'Runtime observations do not cover every error/skip reason or toolkit override.',
                'Hardware IRQ/touch-controller and optical display output were not tested.'])
    (OUT/'step-by-step-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in {'steps','agent_runtime_checks'}},indent=2))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
