#!/usr/bin/env python3
"""Compare the Android instrumentation fixture with the benchmark entry points."""

import argparse
import base64
import hashlib
import json
import pathlib
import re
import sys

from gpu_policy import apply_gpu_policy

apply_gpu_policy()
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'benchmarks'))

import agent_core
import matrix_policy


def verify(output):
    lines = output.splitlines()
    proof_lines = [line.split('=', 1)[1] for line in lines if line.startswith('INSTRUMENTATION_STATUS: shared_agent_parity=')]
    if len(proof_lines) != 1 or 'FAILURES!!!' in output or not re.search(r'^OK \(', output, re.M):
        raise RuntimeError('Expected a passing Android instrumentation run with one parity fixture')
    proof = json.loads(base64.b64decode(proof_lines[0], validate=True))
    request = proof['request']
    request['feedback']['agent_core'] = agent_core.VERSION
    compiled = matrix_policy.compile_request(request)
    for field in ('system', 'user', 'schema'):
        if compiled[field] != proof[field]:
            raise RuntimeError(f'Android and benchmark {field} differ')
    for expected in proof['decisions']:
        actual = matrix_policy.parse(expected['raw'], compiled, request['observation'])
        termination = actual.pop('_termination')
        history = actual.pop('_history')
        if actual != expected['action'] or history != expected['history'] or termination != expected['termination']:
            raise RuntimeError(f'Android and benchmark decisions differ for {expected["raw"]}')
    if agent_core.screen_changed(request['observation'], request['observation']) is not False:
        raise RuntimeError('Identical observations must have no visible changes')
    if agent_core.screen_changed(request['observation'], proof['after']) is not True:
        raise RuntimeError('Changed scroll content must be reported')
    return {'status': 'passed', 'agent_core': compiled['version'], 'profile': request['profile'],
            'system_sha256': hashlib.sha256(compiled['system'].encode()).hexdigest(),
            'prompt_sha256': hashlib.sha256(compiled['user'].encode()).hexdigest(),
            'schema_equal': True, 'decisions': proof['decisions'],
            'screen_effect': {'same_observation': False, 'changed_scroll_content': True}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('instrumentation_log', type=pathlib.Path)
    parser.add_argument('--report', type=pathlib.Path)
    args = parser.parse_args()
    result = verify(args.instrumentation_log.read_text())
    payload = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(payload)
    print(payload, end='')


if __name__ == '__main__':
    main()
