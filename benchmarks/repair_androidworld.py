"""Audit saved AndroidWorld episodes and score first-answer termination."""

import argparse
import copy
import fcntl
import hashlib
import json
import pathlib
import pickle
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from gpu_policy import apply_gpu_policy

apply_gpu_policy()

from world_parallel import save

ARTIFACTS = ROOT / 'artifacts'
OUT = ARTIFACTS / 'androidworld-accessibility-and-answer-repair'
REFERENCE = 'reference-protocol-20261203'
CURRENT = (REFERENCE, 'context-history-off-20261206', 'qwen-bf16-20261206', 'thinking-on-20261206')
EARLIER = ('vision-matrix-20261203', 'vision-matrix-v2-20261203', 'full-matrix-v2-20261202')
TREE_ERRORS = ('NO_FRESH_ACCESSIBILITY_EMISSION', 'OBSERVATION_NOT_READY',
               'PREFLIGHT_NOT_READY', 'PREFLIGHT_ACCESSIBILITY_REQUIRED_FOR_INDEX',
               'Pinned accessibility servicer not found', 'AccessibilityUnavailable',
               'Could not get a11y tree.',
               'UNAVAILABLE: accessibility', 'UNAVAILABLE: Accessibility')


def read(path):
    return json.loads(path.read_text())


def load_params(run):
    common = ARTIFACTS / (REFERENCE if run in CURRENT else run) / 'common'
    selection = common / 'androidworld-selection.json'
    source = common / 'androidworld-params.pkl'
    if not selection.is_file() or not source.is_file():
        return None
    payload = source.read_bytes()
    manifest = read(selection)
    digest = manifest.get('native_params_sha256') or manifest.get('params_sha256')
    if digest != hashlib.sha256(payload).hexdigest():
        raise RuntimeError(f'Unverified AndroidWorld parameters: {source}')
    return pickle.loads(payload)


def tree_error(message):
    return next((label for label in TREE_ERRORS if label in str(message)), None)


def episode_paths(world):
    canonical = {path.name: path for path in world.iterdir()
                 if path.is_dir() and ((path / 'result.json').is_file()
                                       or (path / 'official-metadata.json').is_file())}
    unscored = {}
    for attempt in sorted((world / 'attempts').glob('*'), reverse=True):
        if (attempt / 'unscored.json').is_file() and (attempt / 'episode').is_dir():
            name = attempt.name.rsplit('-', 1)[0]
            if name in canonical:
                continue
            metadata = read(attempt / 'unscored.json').get('metadata', [])
            has_tree_error = any(tree_error(row.get('exception_info')) for row in metadata)
            if name not in unscored or (has_tree_error and not unscored[name][1]):
                unscored[name] = attempt / 'episode', has_tree_error
    return {**canonical, **{name: path for name, (path, _) in unscored.items()}}


def inspect_episode(folder, score):
    errors = Counter()
    first_answer = None
    calls = 0
    for metadata_file in (folder / 'official-metadata.json', folder / 'result.json', folder.parent / 'unscored.json'):
        if metadata_file.is_file():
            metadata = read(metadata_file)
            for row in metadata.get('metadata', [metadata]):
                error = tree_error(row.get('exception_info') or row.get('error'))
                if error:
                    errors[error] += 1
    for path in sorted(folder.glob('[0-9][0-9][0-9].json')):
        row = read(path)
        if 'raw_response' in row.get('reply', {}):
            calls += 1
        error = tree_error(row.get('error'))
        if error:
            errors[error] += 1
        action = row.get('executed_action') or {}
        if action.get('action_type') == 'answer' and first_answer is None:
            first_answer = {'step': int(path.stem), 'text': action['text'], 'log': str(path)}
    return {'original_score': score, 'tree_errors': dict(errors), 'model_calls': calls,
            'first_answer': first_answer}


def audit(output):
    from android_world import registry
    from android_world.task_evals.information_retrieval import information_retrieval, proto_utils

    tasks = registry.TaskRegistry().get_registry(registry.TaskRegistry.ANDROID_WORLD_FAMILY)
    rows = []
    targets = []
    summaries = []
    repairs = output / 'reruns'
    for run in (*CURRENT, *EARLIER):
        root = ARTIFACTS / run
        params = load_params(run)
        for world in sorted((*root.glob('*/androidworld'), *root.glob('frames-*/*/androidworld'))):
            condition = world.parent.relative_to(root).as_posix()
            results = Counter()
            for name, folder in sorted(episode_paths(world).items()):
                metadata = folder / 'official-metadata.json'
                result = folder / 'result.json'
                original = read(metadata).get('is_successful') if metadata.is_file() else (
                    read(result).get('official_agent_success') if result.is_file() else None)
                row = inspect_episode(folder, original)
                row.update(run=run, condition=condition, task=name, episode=str(folder))
                repair = repairs / run / condition / 'androidworld' / name / 'result.json'
                invalid_zero = original == 0 and row['model_calls'] == 0 and bool(row['tree_errors'])
                first_score = None if invalid_zero else original
                if invalid_zero:
                    row['scoring_error'] = 'accessibility_no_model_call'
                    results['excluded_no_model_zeroes'] += 1
                if row['tree_errors'] and original != 1:
                    if repair.is_file():
                        row['rerun_score'] = read(repair)['official_agent_success']
                    else:
                        targets.append(row)
                first = row['first_answer']
                if first is not None:
                    if params is not None and name in params and issubclass(tasks[name], information_retrieval.InformationRetrieval):
                        task = tasks[name](copy.deepcopy(params[name]))
                        proto_utils.initialize_proto(task.task, task.params)
                        try:
                            first_score = float(bool(first['text']) and proto_utils.check_agent_answer(first['text'], task.task))
                        except ValueError:
                            first_score = 0.0
                        row['first_answer_official_match'] = bool(first_score)
                        results['first_answers_verified'] += 1
                    else:
                        results['action_task_first_answer_unverified'] += 1
                row['first_answer_score'] = first_score
                row['corrected_score'] = row.get('rerun_score', first_score)
                row['new_correct_first_answer'] = first_score == 1 and original != 1
                for key in ('original_score', 'first_answer_score', 'corrected_score'):
                    if row[key] is not None:
                        results[f'{key}_episodes'] += 1
                        results[f'{key}_sum'] += row[key]
                results['new_correct_first_answers'] += row['new_correct_first_answer']
                results['tree_affected'] += bool(row['tree_errors'] and original != 1)
                results['rerun_completed'] += 'rerun_score' in row
                if first is not None or row['tree_errors']:
                    rows.append(row)
            if results:
                summaries.append({'run': run, 'condition': condition, **results})
    save(output / 'audit.json', {'conditions': summaries, 'episodes': rows, 'pending_replays': targets})
    lines = ['# AndroidWorld 접근성 재실행과 첫 답변 채점', '',
             '첫 답변은 실제 제출 로그를 AndroidWorld의 정보 검색 채점 함수로 비교했다. 모델은 채점 데이터를 받지 않는다.',
             '트리 수집 실패로 모델 호출 없이 기록된 기존 0점은 교정 점수의 분모에서 제외했다. 유효한 재실행 결과가 도착하면 해당 점수를 반영한다.',
             '', '| 평가 | 모델·조건 | 기존 점수 | 첫 답변 종료 점수 | 재실행 반영 점수 | 새 정답 | 트리 영향 | 호출 없이 0점 | 재실행 완료 |',
             '| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for entry in summaries:
        def cell(k):
            return f"{entry.get(k+'_sum', 0):g}/{entry.get(k+'_episodes', 0)}"

        lines.append(f"| {entry['run']} | {entry['condition']} | {cell('original_score')} | {cell('first_answer_score')} | {cell('corrected_score')} | {entry['new_correct_first_answers']} | {entry['tree_affected']} | {entry.get('excluded_no_model_zeroes', 0)} | {entry['rerun_completed']} |")
    temp = output / 'report.md.part'
    temp.write_text('\n'.join(lines) + '\n')
    temp.replace(output / 'report.md')
    print(f"{len(targets)} pending accessibility replays; {sum(r['new_correct_first_answers'] for r in summaries)} new correct first answers")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=pathlib.Path, default=OUT)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / 'audit.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        audit(args.output)


if __name__ == '__main__':
    main()
