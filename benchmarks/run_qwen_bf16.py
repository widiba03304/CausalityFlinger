"""Evaluate Qwen BF16 on the pinned screen-only and screen-history protocols."""

import argparse
import concurrent.futures
import fcntl
import json
import os
import pathlib
import queue
import signal
import threading

from control_a11y_data import BASELINE, CONFIG, LEVELS, OUT as OLD_A11Y, ROOT, STEPS, key, pairs, read, save, sha
from gpu_policy import apply_gpu_policy

GPU = apply_gpu_policy()

import context_history as history
import matrix_client
import run_thinking_matrix as runner
from qwen_bf16_models import CACHE, models, prepare_weights
from run_control_a11y import verify_sources
from serve_thinking_matrix import serve

SCRIPT = pathlib.Path(__file__).resolve()
CAPS = (1, 4)
MODELS = {model['id']: model for model in models()}
OUT = BASELINE.parent / 'qwen-bf16-20261206'
ORIGINAL_CONTEXT = history.OUT
MODES = ('screenshot', 'screenshot_a11y')
LOCK_PATH = history.BASE_RUN / 'matrix.lock'


def configure():
    history.CAPS = CAPS
    history.OUT = OUT
    history.SOCKETS = OUT.parent / 'cf-bf26'
    runner.HISTORY_RUNNER = SCRIPT


def launch_receipt(model):
    pinned = read(BASELINE / model['template_id'] / 'cuda-launch.json')
    cmd = list(pinned['command'])
    cmd[cmd.index('--model') + 1] = str(CACHE / model['filename'])
    cmd[cmd.index('--alias') + 1] = model['id']
    return {**pinned, 'command': cmd}


def inputs():
    reference_hashes = verify_sources()
    dataset = read(OLD_A11Y / 'dataset.json')
    tree_path = OLD_A11Y / 'accessibility.jsonl'
    if dataset['pixel_matches'] != STEPS or sha(tree_path) != dataset['tree_sha256']:
        raise RuntimeError('Incomplete or altered accessibility input')
    for kind in ('features', 'labels'):
        if sha(BASELINE / 'common' / f'reference-{kind}.jsonl') != dataset[f'reference_{kind}_sha256']:
            raise RuntimeError(f'Frozen AndroidControl {kind} changed')
    features = list(pairs())
    windows = history.control_windows(features)
    with tree_path.open() as stream:
        trees = {key(row): row['nodes'] for row in map(json.loads, stream)}
    if len(windows) != STEPS or windows.keys() != trees.keys():
        raise RuntimeError('AndroidControl inputs are missing released examples')
    sources = [SCRIPT, runner.SERVER, runner.SCRIPT, runner.SCRIPT.with_name('world_thinking_worker.py'),
               pathlib.Path(history.__file__), SCRIPT.with_name('qwen_bf16_models.py'),
               SCRIPT.with_name('run_control_a11y.py')]
    settings = {
        'models': list(MODELS.values()), 'attached_screen_caps': list(CAPS), 'generation': CONFIG['generation'],
        'androidworld_tasks_per_model_and_condition': 116, 'androidcontrol_steps_per_level': STEPS,
        'androidcontrol_modes': list(MODES), 'conditions': {
            '1': 'Same prompt and image layout as the existing Thinking-off single-screen benchmark',
            '4': 'Current screen and up to three earlier screens, with AndroidWorld action outcomes',
        },
        'physical_gpus': [6, 7], 'runtime_ordinal_per_engine': 0, 'source_hashes': {f.name: sha(f) for f in sources},
        'reference_source_hashes': reference_hashes, 'dataset': dataset,
        'quantized_comparison': {'single_screen': str(BASELINE), 'single_screen_a11y': str(OLD_A11Y),
                                 'screen_history': str(ORIGINAL_CONTEXT)},
    }
    manifest = OUT / 'experiment.json'
    if manifest.exists() and read(manifest) != settings:
        raise RuntimeError('BF16 experiment settings or sources changed')
    save(manifest, settings)
    return features, windows, trees


def world_worker(model, slot, cap):
    import run_world_full
    from world_thinking_worker import run

    socket = history.SOCKETS / runner.model_socket(model).name

    def predict(name, observation, goal, previous, apps, feedback, *, screenshot):
        turns, frames = (previous, ()) if cap == 1 else history.world_context(screenshot, cap)
        if feedback.get('agent_core'):
            turns = previous
        return history.infer(name, observation, goal, socket, screenshot, prior=frames,
                             history=turns, apps=apps, feedback=feedback)

    run_world_full.infer = predict
    run(model, slot, history.condition(cap))


def smoke(model, cap):
    from PIL import Image, ImageDraw

    run = history.condition(cap) / model / 'inference'
    run.mkdir(parents=True, exist_ok=True)
    obs = {'width': 480, 'height': 800, 'elements': []}
    frames = []
    for i, color in enumerate(('#c9e4ef', '#fedbeb', '#fff2c2', '#dcf1d5')[:cap]):
        image = Image.new('RGB', (obs['width'], obs['height']), color)
        ImageDraw.Draw(image).text((100, 100), f'Screen {i + 1}', fill='black')
        path = run / f'probe-{i}.png'
        image.save(path)
        frames.append(path)
    prior = [(cap - 1 - i, path, obs) for i, path in enumerate(frames[:-1])]
    sock = history.SOCKETS / runner.model_socket(model).name
    reply = history.infer(model, obs, 'The user query: Wait.\nCurrent step query: Wait.',
                          sock, frames[-1], prior=prior, purpose='reference_control')
    if reply['status'] != 'ok' or reply['thinking']['enabled'] or reply['thinking']['observed_chars']:
        raise RuntimeError(f'{model} {cap}-screen Thinking-off inference probe failed')
    save(run / 'probe.json', {'excluded_from_scores': True, 'reply': reply})
    for filename in ('cuda-launch.json', 'lane-0.json'):
        save(run / filename, read(OUT / model / 'inference' / filename))


def report():
    lines = ['# Qwen3.5 BF16 Thinking-off', '',
             '각 칸은 성공률과 채점 수다. 최대 4장 조건의 괄호는 동일 단계·과제의 1장 BF16 대비 차이(%p)다.', '',
             '| 모델 | 최대 화면 | 상태 | World | 화면 High | 화면 Low | 화면+트리 High | 화면+트리 Low |',
             '| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |']
    results = []

    def cell(rate, n, total, delta=None):
        if not n:
            return f'0/{total}'
        suffix = f' ({delta:+.2f})' if delta is not None else ''
        return f'{rate:.2%}{suffix} · {n}/{total}'

    for model in MODELS:
        for cap in CAPS:
            folder = history.condition(cap) / model
            state_path = folder / 'state.json'
            state = read(state_path) if state_path.exists() else {'stage': 'queued'}
            path = folder / 'androidworld/summary.json'
            world = read(path) if path.exists() else {}
            n, rate = world.get('valid_official_trials', 0), world.get('official_success_rate')
            delta = None
            if cap == 4 and n:
                previous = read(history.condition(1) / model / 'androidworld/summary.json')['rows']
                baseline = {r['task_template']: r for r in previous}
                changes = []
                for row in world['rows']:
                    if row.get('exception_info') or row.get('is_successful') is None:
                        continue
                    old = baseline[row['task_template']]
                    if any(old[k] != row[k] for k in ('goal', 'instance_id', 'task_template')):
                        raise RuntimeError(f"Mismatched AndroidWorld task for {model}: {row['task_template']}")
                    changes.append(row['is_successful'] - old['is_successful'])
                if len(changes) != n:
                    raise RuntimeError('Unexpected unpaired World result')
                delta = 100 * sum(changes) / n
            values = [model, str(cap), state['stage'], cell(rate, n, 116, delta)]
            result = {'model': model, 'frames': cap, **state, 'world_steps': n, 'world_rate': rate,
                      'world_delta_pp': delta, 'control': {}}
            for mode in MODES:
                for level in LEVELS:
                    path = folder / mode / f'{level}-0.json'
                    data = read(path) if path.exists() else {'steps': 0}
                    steps = data['steps']
                    delta = None
                    if cap == 4 and steps:
                        if data['paired_steps'] != steps:
                            raise RuntimeError('Unexpected unpaired Control result')
                        delta = 100 * (data['context_success'] - data['baseline_success']) / steps
                    result['control'][f'{mode}/{level}'] = {**data, 'delta_pp': delta}
                    values.append(cell(data.get('step_accuracy'), steps, STEPS, delta))
            lines.append('| ' + ' | '.join(values) + ' |')
            results.append(result)
    links = ['[양자화 1장 점수](../reference-protocol-20261203/report.md)',
             '[양자화 1장 접근성 점수](../androidcontrol-a11y-20261204/comparison.md)',
             '[양자화 4장 점수](../context-history-off-20261206/progress.md)']
    lines.extend(('', ' · '.join(links)))
    save(OUT / 'progress.json', {'rows': results})
    part = OUT / 'progress.md.part'
    part.write_text('\n'.join(lines) + '\n')
    part.replace(OUT / 'progress.md')
    return all(row['stage'] == 'completed' for row in results)


def evaluate(model, gpu, slots, data):
    name = model['id']
    features, windows, trees = data
    for cap in CAPS:
        folder = history.condition(cap) / name
        state = folder / 'state.json'
        if state.exists() and read(state)['stage'] == 'completed':
            continue
        for attempt in range(1, 4):
            if runner.STOP.is_set():
                return
            save(state, {'stage': 'starting', 'physical_gpu': gpu, 'attempt': attempt})
            try:
                entry = [str(SCRIPT), 'serve', '--frames', str(cap)]
                with runner.inference(model, gpu, with_history=True, cuda_launch=launch_receipt(model),
                                      adapter_entry=entry) as healthy:
                    smoke(name, cap)
                    save(state, {'stage': 'running', 'physical_gpu': gpu, 'attempt': attempt})
                    abort = threading.Event()

                    def check():
                        healthy()
                        if abort.is_set():
                            raise matrix_client.BackendUnavailable('Sibling BF16 evaluator stopped')

                    def baseline(mode, level):
                        return history.condition(1) / name / mode / level if cap == 4 else None

                    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                        jobs = [pool.submit(runner.world_group, name, slots, 2, check, cap),
                                pool.submit(runner.control_lane, name, 0, 1, check, features, trees, cap,
                                            windows, paired_baseline=baseline)]
                        try:
                            for job in concurrent.futures.as_completed(jobs):
                                job.result()
                        finally:
                            abort.set()
            except Exception as error:
                stage = 'paused' if runner.STOP.is_set() else 'retrying' if attempt < 3 else 'failed'
                save(state, {'stage': stage, 'physical_gpu': gpu, 'attempt': attempt, 'error': str(error)})
                print('BF16_' + stage.upper(), name, cap, repr(error), flush=True)
                if stage != 'retrying' or runner.STOP.wait(5):
                    return
            else:
                save(state, {'stage': 'completed', 'physical_gpu': gpu, 'attempt': attempt})
                break


def evaluate_all(data):
    runner.cache_control_images()
    slots = queue.Queue()
    for slot in range(4):
        slots.put(slot)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(evaluate, MODELS[name], gpu, slots, data)
                for gpu, name in ((6, 'qwen3.5-4b-bf16'), (7, 'qwen3.5-2b-bf16'))]
        while not all(job.done() for job in jobs):
            report()
            concurrent.futures.wait(jobs, timeout=30)
        for job in jobs:
            job.result()
    return report()


def queue_run():
    if GPU['container'] or GPU['physical_devices'] != '6,7':
        raise RuntimeError('BF16 evaluation requires the host with physical GPUs 6 and 7')
    OUT.mkdir(exist_ok=True)
    history.SOCKETS.mkdir(exist_ok=True)

    def update(stage, **detail):
        save(OUT / 'queue.json', {'stage': stage, 'pid': os.getpid(), 'physical_gpus': [6, 7],
                                 'waits_for': str(LOCK_PATH), **detail})
        print('BF16_QUEUE', stage, flush=True)

    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: runner.STOP.set())
    with (OUT / 'queue.lock').open('a') as lock, LOCK_PATH.open('a') as active:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            data = inputs()
            report()
            update('queued')
            while not runner.STOP.is_set():
                try:
                    fcntl.flock(active, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    runner.STOP.wait(15)
            if runner.STOP.is_set():
                update('paused')
                return 130
            update('verifying_models')
            prepare_weights()
            update('running')
            done = evaluate_all(data)
            update('completed' if done else 'paused' if runner.STOP.is_set() else 'incomplete')
            return 0 if done else 1
        except Exception as error:
            update('failed', error=str(error))
            raise


if __name__ == '__main__':
    configure()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('queue', 'serve', 'world'))
    parser.add_argument('--model', choices=MODELS)
    parser.add_argument('--frames', type=int, choices=CAPS)
    parser.add_argument('--slot', type=int, choices=range(4))
    parser.add_argument('--gpu', type=int, choices=(6, 7))
    parser.add_argument('--lane', type=int, choices=(0,), default=0)
    parser.add_argument('--port', type=int)
    parser.add_argument('--uuid')
    parser.add_argument('--context-history', action='store_true')
    args = parser.parse_args()
    if args.command == 'queue':
        raise SystemExit(queue_run())
    if args.model is None or args.frames is None:
        parser.error('Supply a BF16 model and screen cap')
    if args.command == 'world':
        if args.slot is None:
            parser.error('Specify the emulator slot')
        world_worker(args.model, args.slot, args.frames)
    else:
        if not (args.context_history and args.gpu is not None and args.port and args.uuid):
            parser.error('Supply the bound host CUDA configuration')
        serve(MODELS[args.model], args.gpu, args.lane, args.port, args.uuid,
              context_history=True, single_screen_baseline=args.frames == 1)
