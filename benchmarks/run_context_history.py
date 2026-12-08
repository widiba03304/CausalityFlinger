"""Queue full AndroidWorld and AndroidControl context-window comparisons."""

import argparse
import collections
import concurrent.futures
import contextlib
import fcntl
import json
import os
import pathlib
import queue
import signal
import threading

from control_a11y_data import BASELINE, CONFIG, LEVELS, OUT as OLD_A11Y, ROOT, STEPS, key, pairs, read, save, sha
from gpu_policy import ALLOWED, apply_gpu_policy

GPU_POLICY = apply_gpu_policy()

import context_history as history
import run_thinking_matrix as runner
from run_control_a11y import make_summary, verify_sources

GEMMA_LANES = 4
SHARDS = ('screenshot', 'screenshot_a11y')


def prepare(cuda_gpus, host_cuda_fanout):
    baseline = verify_sources()
    dataset = read(OLD_A11Y / 'dataset.json')
    if dataset['pixel_matches'] != STEPS or sha(OLD_A11Y / 'accessibility.jsonl') != dataset['tree_sha256']:
        raise RuntimeError('Verified accessibility data required')
    for kind in ('features', 'labels'):
        if sha(BASELINE / 'common' / f'reference-{kind}.jsonl') != dataset[f'reference_{kind}_sha256']:
            raise RuntimeError('Reference AndroidControl inputs changed')
    features = list(pairs())
    windows = history.control_windows(features)
    with (OLD_A11Y / 'accessibility.jsonl').open() as stream:
        trees = {key(row): row['nodes'] for row in map(json.loads, stream)}
    if len(windows) != STEPS or windows.keys() != trees.keys():
        raise RuntimeError('AndroidControl coverage mismatch')
    files = [pathlib.Path(__file__), runner.SCRIPT, runner.SERVER,
             runner.SCRIPT.with_name('world_thinking_worker.py'), pathlib.Path(history.__file__),
             runner.SCRIPT.with_name('run_control_a11y.py')]
    manifest = {
        'thinking_off_baseline': str(BASELINE), 'thinking_off_a11y_baseline': str(OLD_A11Y),
        'reference_source_hashes': baseline,
        'source_hashes': {path.name: sha(path) for path in files},
        'models': CONFIG['models'], 'generation': CONFIG['generation'],
        'thinking_tokens': 0, 'screen_caps_including_current': list(history.CAPS),
        'text_token_budget': history.TEXT_BUDGET, 'physical_gpus': sorted(set(cuda_gpus) | {7}),
        'cuda_physical_gpus': sorted(cuda_gpus), 'authorized_host_cuda_fanout': host_cuda_fanout,
        'runtime_ordinal_per_engine': 0, 'gemma_vulkan_physical_gpu': 7,
        'androidworld_tasks_per_condition': 116, 'androidcontrol_steps_per_level': STEPS,
        'androidworld_history': 'Up to eight previous assistant actions and execution outcomes',
        'androidcontrol_history': 'Full released prior actions, with no current action label',
        'androidcontrol_modes': list(SHARDS),
    }
    path = history.OUT / 'experiment.json'
    if path.is_file() and read(path) != manifest:
        raise RuntimeError('Context experiment provenance changed')
    save(path, manifest)
    return features, windows, trees


def worker(model, slot, cap):
    # This process alone runs the context actor with the official task and scoring harness.
    import run_world_full
    from world_thinking_worker import run

    lane = 1 if model == runner.GEMMA and slot == 5 else 0
    sock = history.SOCKETS / runner.model_socket(model, lane).name

    def predict(model_id, observation, goal, _previous, apps, feedback, *, screenshot):
        turns, frames = history.world_context(screenshot, cap)
        if feedback.get('agent_core'):
            turns = _previous
        return history.infer(model_id, observation, goal, sock, screenshot,
                             prior=frames, history=turns, apps=apps, feedback=feedback)

    run_world_full.infer = predict
    run(model, slot, history.condition(cap))


def smoke(model, lane=0):
    from PIL import Image, ImageDraw

    name = model['id']
    path = history.OUT / name / 'inference'
    obs = {'width': 1080, 'height': 2400, 'elements': []}
    screens = []
    for i, color in enumerate(('#c9e4ef', '#fedbeb', '#fff2c2', '#dcf1d5')):
        image = Image.new('RGB', (obs['width'], obs['height']), color)
        ImageDraw.Draw(image).text((200, 400), f'Screen {i + 1}', fill='black')
        frame = path / f'probe-{i}.png'
        image.save(frame)
        screens.append(frame)
    sock = history.SOCKETS / runner.model_socket(name, lane).name
    replies = []
    for cap in history.CAPS:
        prior = [(len(screens) - 1 - i, screens[i], obs)
                 for i in range(len(screens) - cap, len(screens) - 1)]
        reply = history.infer(name, obs, 'The user query: Wait.\nCurrent step query: Wait.',
                              sock, screens[-1], prior=prior, purpose='reference_control')
        images = reply['image_input']['screens']
        if len({image['sha256'] for image in images}) != cap:
            raise RuntimeError('Multi-screen probe received duplicate images')
        if reply['thinking']['enabled'] or reply['thinking']['budget'] or reply['thinking']['observed_chars']:
            raise RuntimeError('The context model emitted reasoning with Thinking disabled')
        if reply['status'] != 'ok':
            raise RuntimeError(f"Real four-screen probe did not produce an executable response: {reply.get('error')}")
        replies.append(reply)
    save(path / 'context-probe.json', {'excluded_from_scores': True, 'replies': replies})
    print('CONTEXT_SMOKE_OK', name, [r['image_input']['screen_count'] for r in replies], flush=True)


def report():
    rows = []
    lines = [
        '# Thinking-off 화면 1장 → 최대 4장과 이전 행동 이력', '',
        '같은 모델의 동일 과제·단계를 기존 Thinking-off 결과와 비교한다.',
        '각 칸은 기존 점수 → 4장 조건 점수, 차이(%p), 비교 수 / 전체 수 순으로 표시한다.', '',
        '| 모델 | 최대 화면 수 | 상태 | World | 화면 High | 화면 Low | 화면+트리 High | 화면+트리 Low |',
        '| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |',
    ]

    def paired(n, before, after, total):
        if not n:
            return {'paired': 0, 'total': total, 'baseline_rate': None, 'context_rate': None, 'delta_pp': None}
        return {'paired': n, 'total': total, 'baseline_rate': before / n,
                'context_rate': after / n, 'delta_pp': 100 * (after - before) / n}

    def cell(result):
        n, total = result['paired'], result['total']
        if not n:
            return f'0/{total}'
        before, after = result['baseline_rate'], result['context_rate']
        return f"{before:.2%} → {after:.2%} ({result['delta_pp']:+.2f}) · {n}/{total}"

    def world_pairs(name, world):
        samples = []
        for trial in world.get('rows', []):
            if trial.get('exception_info') or trial.get('is_successful') is None:
                continue
            task = trial['task_template']
            baseline_trial = read(BASELINE / name / 'androidworld' / task / 'official-metadata.json')
            if (any(trial[k] != baseline_trial[k] for k in ('goal', 'task_template', 'instance_id'))
                    or baseline_trial.get('exception_info') or baseline_trial.get('is_successful') is None):
                raise RuntimeError(f'AndroidWorld baseline task mismatch at {name}/{task}')
            samples.append((baseline_trial['is_successful'], trial['is_successful']))
        return paired(len(samples), sum(x for x, _ in samples), sum(y for _, y in samples), 116)

    for model in CONFIG['models']:
        name = model['id']
        status = history.OUT / name / 'state.json'
        stage = read(status)['stage'] if status.exists() else 'queued'
        for cap in history.CAPS:
            folder = history.condition(cap) / name
            path = folder / 'androidworld' / 'summary.json'
            world = read(path) if path.is_file() else {}
            n, rate = world.get('valid_official_trials', 0), world.get('official_success_rate')
            comparison = world_pairs(name, world)
            values = [name, str(cap), stage, cell(comparison)]
            row = {'model': name, 'frames': cap, 'stage': stage, 'world_valid': n,
                   'world_rate': rate if n == 116 else None, 'world_comparison': comparison, 'control': {}}
            full = n == 116
            for mode in SHARDS:
                for level in LEVELS:
                    counts = collections.Counter()
                    for part in (folder / mode).glob(f'{level}-[0-9].json'):
                        counts.update({k: v for k, v in read(part).items() if isinstance(v, int)})
                    steps = counts.pop('steps', 0)
                    if steps > STEPS:
                        raise RuntimeError('AndroidControl coverage exceeds the released split')
                    full &= steps == STEPS
                    summary = make_summary(counts, steps)
                    condition = f'{mode}/{level}'
                    if counts['paired_steps'] != steps:
                        raise RuntimeError('AndroidControl checkpoint lacks its paired Thinking-off score')
                    comparison = paired(steps, counts['baseline_success'], counts['context_success'], STEPS)
                    row['control'][condition] = {**summary, 'comparison': comparison}
                    values.append(cell(comparison))
            if full:
                values[2] = row['stage'] = 'completed'
            lines.append('| ' + ' | '.join(values) + ' |')
            rows.append(row)
    save(history.OUT / 'progress.json', {'rows': rows})
    temp = history.OUT / 'progress.md.part'
    temp.write_text('\n'.join(lines) + '\n')
    temp.replace(history.OUT / 'progress.md')
    return all(row['stage'] == 'completed' for row in rows)


def evaluate(model, gpu, lanes, devices, workers, features, windows, trees, host_cuda_fanout=False):
    name = model['id']
    state = history.OUT / name / 'state.json'
    if state.is_file() and read(state)['stage'] == 'completed':
        return
    for attempt in range(1, 4):
        if runner.STOP.is_set():
            return
        save(state, {'stage': 'starting', 'physical_gpu': gpu, 'attempt': attempt})
        try:
            with contextlib.ExitStack() as stack:
                checks = [stack.enter_context(runner.inference(
                    model, gpu, lane, host_cuda_fanout=host_cuda_fanout, with_history=True))
                          for lane in range(lanes)]
                smoke(model)
                save(state, {'stage': 'running', 'physical_gpu': gpu, 'attempt': attempt})
                abort = threading.Event()

                def check(lane):
                    checks[lane]()
                    if abort.is_set():
                        raise RuntimeError('Sibling context worker exited')

                def world():
                    for cap in history.CAPS:
                        runner.world_group(name, devices, workers, lambda: check(0), cap)

                def control(lane):
                    for cap in history.CAPS:
                        runner.control_lane(name, lane, lanes, lambda: check(lane),
                                            features, trees, cap, windows)

                with concurrent.futures.ThreadPoolExecutor(max_workers=lanes + 1) as pool:
                    jobs = [pool.submit(world), *(pool.submit(control, lane) for lane in range(lanes))]
                    try:
                        for job in concurrent.futures.as_completed(jobs):
                            job.result()
                    finally:
                        abort.set()
        except Exception as error:
            stage = 'paused' if runner.STOP.is_set() else 'retrying' if attempt < 3 else 'failed'
            save(state, {'stage': stage, 'physical_gpu': gpu, 'attempt': attempt, 'error': str(error)})
            print('CONTEXT_' + stage.upper(), name, repr(error), flush=True)
            if not runner.STOP.wait(5):
                continue
        else:
            save(state, {'stage': 'completed', 'physical_gpu': gpu})
        break


def matrix(features, windows, trees, cuda_gpus, host_cuda_fanout):
    runner.cache_control_images()
    slots = queue.Queue()
    gemma_slots = queue.Queue()
    expansion = history.BASE_RUN / 'emulators.json'
    available = {row['id'] for row in read(expansion)['instances']} if expansion.is_file() else set()
    for slot in (0, 1, 2, *([4] if 4 in available else [])):
        slots.put(slot)
    for slot in (3, *([5] if 5 in available else [])):
        gemma_slots.put(slot)
    workers = gemma_slots.qsize()
    active = sorted(set(cuda_gpus) | {7}, key=lambda gpu: (gpu != 6, gpu))
    qwen_workers = max(1, min(2, slots.qsize() // max(1, len(set(cuda_gpus) - {7}))))
    save(history.OUT / 'active-layout.json', {
        'cuda_physical_gpus': sorted(cuda_gpus), 'gemma_vulkan_physical_gpu': 7,
        'gemma_lanes': GEMMA_LANES, 'qwen_world_workers_per_model': qwen_workers,
        'runtime_ordinal_per_engine': 0, 'authorized_host_cuda_fanout': host_cuda_fanout,
    })
    models = {model['id']: model for model in CONFIG['models']}
    remaining = iter(models[name] for name in reversed(models) if name != runner.GEMMA)
    initial = {gpu: next(remaining, None) for gpu in active if gpu != 7}
    pending = queue.Queue()
    for model in remaining:
        pending.put(model)

    def gpu_lane(gpu):
        if gpu == 7:
            evaluate(models[runner.GEMMA], gpu, GEMMA_LANES, gemma_slots, workers, features, windows, trees)
        if gpu not in cuda_gpus:
            return
        fanout = host_cuda_fanout and gpu not in ALLOWED
        if initial.get(gpu) and not runner.STOP.is_set():
            evaluate(initial[gpu], gpu, 1, slots, qwen_workers, features, windows, trees, fanout)
        while not runner.STOP.is_set():
            try:
                model = pending.get_nowait()
            except queue.Empty:
                return
            evaluate(model, gpu, 1, slots, qwen_workers, features, windows, trees, fanout)

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(active)) as pool:
        jobs = [pool.submit(gpu_lane, gpu) for gpu in active]
        while not all(job.done() for job in jobs):
            report()
            concurrent.futures.wait(jobs, timeout=30, return_when=concurrent.futures.ALL_COMPLETED)
        for job in jobs:
            job.result()
    return report()


def queued_run(cuda_gpus, host_cuda_fanout):
    if GPU_POLICY['container'] or GPU_POLICY['physical_devices'] != '6,7':
        raise RuntimeError('Start the queue on the host with physical GPUs 6 and 7 selected')
    history.OUT.mkdir(exist_ok=True)
    history.SOCKETS.mkdir(exist_ok=True)
    link = ROOT / 'artifacts' / history.OUT.name
    if not link.exists():
        link.symlink_to(history.OUT, target_is_directory=True)
    if link.resolve() != history.OUT:
        raise RuntimeError('Context experiment link points at different storage')
    state = history.OUT / 'queue.json'
    lock_path = history.BASE_RUN / 'matrix.lock'

    def update(stage, **details):
        save(state, {'stage': stage, 'pid': os.getpid(), 'waits_for': str(lock_path),
                     'frames': list(history.CAPS), 'physical_gpus': sorted(set(cuda_gpus) | {7}), **details})
        print('CONTEXT_QUEUE', stage, flush=True)

    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: runner.STOP.set())
    with (history.OUT / 'queue.lock').open('a') as own_lock, lock_path.open('a') as baseline_lock:
        fcntl.flock(own_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            prepare(cuda_gpus, host_cuda_fanout)
            report()
            update('queued')
            while not runner.STOP.is_set():
                try:
                    fcntl.flock(baseline_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    runner.STOP.wait(10)
            if runner.STOP.is_set():
                update('paused')
                return 130
            data = prepare(cuda_gpus, host_cuda_fanout)
            update('running')
            completed = matrix(*data, cuda_gpus, host_cuda_fanout)
            update('completed' if completed else 'paused' if runner.STOP.is_set() else 'incomplete')
            return 0 if completed else 1
        except Exception as error:
            update('failed', error=str(error))
            raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('queue', 'world'))
    parser.add_argument('--model', choices=[model['id'] for model in CONFIG['models']])
    parser.add_argument('--slot', type=int, choices=range(6))
    parser.add_argument('--frames', type=int, choices=history.CAPS)
    parser.add_argument('--cuda-gpus', nargs='+', type=int, choices=sorted(runner.HOST_CUDA_GPUS),
                        default=sorted(ALLOWED))
    parser.add_argument('--authorize-benchmark-host-cuda', action='store_true')
    args = parser.parse_args()
    if args.command == 'queue':
        if len(set(args.cuda_gpus)) != len(args.cuda_gpus):
            parser.error('Duplicate physical CUDA GPU')
        if not args.authorize_benchmark_host_cuda and not set(args.cuda_gpus) <= ALLOWED:
            parser.error('Additional CUDA GPUs require --authorize-benchmark-host-cuda')
        raise SystemExit(queued_run(args.cuda_gpus, args.authorize_benchmark_host_cuda))
    if args.model is None or args.slot is None or args.frames is None:
        parser.error('A World worker requires a model, emulator slot, and frame cap')
    worker(args.model, args.slot, args.frames)
