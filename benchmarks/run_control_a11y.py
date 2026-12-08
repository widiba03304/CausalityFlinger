"""Run the full AndroidControl reference with additional current-screen UI trees."""

import argparse
import collections
import concurrent.futures
import contextlib
import contextvars
import fcntl
import json
import os
import pathlib
import signal
import socket
import subprocess
import sys
import threading
import time
import types

from control_a11y_data import (
    BASELINE, CONFIG, EPISODES, LEVELS, OUT, ROOT, STEPS, TREE_HEADER, key, pairs, read, save, sha,
)
from gpu_policy import apply_gpu_policy, docker_gpu_args

apply_gpu_policy()

import matrix_client
import reference_control_policy

SCRIPT = pathlib.Path(__file__).resolve()
RUNTIME = OUT.parent / 'cf-ac-1024'
CUDA_PORTS = {6: '18616', 7: '18619'}
BASELINE_GEMMA_CONTAINER = 'causality-matrix-litert-7'
GEMMA_CONTAINER = 'causality-a11y-litert-7'
TEXT_BUDGET = 6500
TREE_BUDGET = 1800
STOP = threading.Event()
ADAPTER_LANE = contextvars.ContextVar('adapter_lane', default='')


def socket_path(model_id, lane=''):
    suffix = '-' + lane if lane else ''
    return RUNTIME / (model_id + suffix + '.sock')


def cuda_binding(gpu):
    """Resolve an explicitly assigned host CUDA card for this evaluation."""
    if gpu not in CUDA_PORTS or pathlib.Path('/.dockerenv').exists():
        raise RuntimeError('Expected an assigned physical CUDA GPU on the host')
    row = subprocess.check_output(
        ['nvidia-smi', '-i', str(gpu), '--query-gpu=index,uuid', '--format=csv,noheader'],
        text=True).strip()
    index, uuid = (value.strip() for value in row.split(','))
    if index != str(gpu) or not uuid.startswith('GPU-'):
        raise RuntimeError(f'CUDA GPU identity mismatch: {row}')
    return {'physical_devices': index, 'cuda_visible_devices': uuid, 'container': False}


def tree_text(nodes, count):
    return TREE_HEADER + '\n'.join(
        json.dumps([n[0], n[1] if n[1] < count else -1, *n[2:]], ensure_ascii=False, separators=(',', ':'))
        for n in nodes[:count]
    )


def augmented_compiler(base_compile, text_budget=TEXT_BUDGET):
    def compile_request(request, tokenize):
        compiled = base_compile(request, None)
        nodes = request['observation']['accessibility_nodes']
        system, user = compiled['system'], compiled['user']
        prefix = system + '\n' + user
        base_tokens = len(tokenize(prefix))
        if base_tokens > text_budget:
            raise ValueError('Full reference prompt exceeds context reserve; no history truncation is allowed')
        cap = min(text_budget, base_tokens + TREE_BUDGET)
        left, right, admitted = 1, len(nodes), 0
        while left <= right:
            mid = (left + right) // 2
            if len(tokenize(prefix + tree_text(nodes, mid))) <= cap:
                admitted = mid
                left = mid + 1
            else:
                right = mid - 1
        compiled['omitted_elements'] = len(nodes) - admitted
        if admitted:
            compiled['user'] = user + tree_text(nodes, admitted)
        return compiled
    return compile_request


def serve(model_id, gpu, lane):
    # The active reference run verifies the upstream file hash. Adapt only its
    # isolation and device binding in this process, using that verified source.
    verify_sources()
    path = ROOT / 'benchmarks/serve_matrix.py'
    source = path.read_text()
    replacements = {
        "if GPU['physical_devices']!='6':raise RuntimeError('CUDA model launcher must select physical GPU 6 only')":
            "if GPU['physical_devices'] != str(ASSIGNED_GPU):raise RuntimeError('Assigned CUDA GPU does not match')",
        "'physical_gpu':7 if is_gemma else 6": "'physical_gpu':int(GPU['physical_devices'])",
        "(out/'inference-server.json')": "(out/INFO_FILENAME)",
    }
    for original, replacement in replacements.items():
        if source.count(original) != 1:
            raise RuntimeError(f'Reference adapter layout changed: {original}')
        source = source.replace(original, replacement)
    adapter = types.ModuleType('a11y_reference_adapter')
    adapter.__file__ = str(path)
    adapter.ASSIGNED_GPU = gpu
    adapter.INFO_FILENAME = f'inference-server-{lane}.json' if lane else 'inference-server.json'
    exec(compile(source, str(path), 'exec'), vars(adapter))
    # The CUDA adapter forwards requests to its assigned native child.
    # Vulkan still validates the devices exposed inside its dedicated container.
    if not lane:
        adapter.GPU = cuda_binding(gpu)
    if adapter.GPU['physical_devices'] != str(gpu):
        raise RuntimeError('Adapter physical GPU differs from assigned GPU')

    reference_control_policy.compile_request = augmented_compiler(reference_control_policy.compile_request)
    adapter.ROOT = RUNTIME / lane if lane else RUNTIME
    adapter.socket_path = lambda name: socket_path(name, lane)
    save(OUT / model_id / (f'adapter-pid-{lane}.json' if lane else 'adapter-pid.json'),
         {'pid': os.getpid(), 'physical_gpu': gpu, 'runtime_ordinal': 0})
    sys.argv = [str(SCRIPT), '--model-id', model_id,
                '--http-url', f'http://127.0.0.1:{CUDA_PORTS[gpu]}']
    adapter.main()


def verify_sources():
    pinned = read(BASELINE / 'frozen-sources.json')
    required = (
        'benchmarks/serve_matrix.py', 'benchmarks/reference_control_policy.py',
        'benchmarks/reference_control_metrics.py', 'benchmarks/matrix_images.py',
        'benchmarks/matrix_client.py', 'benchmarks/vendor/infigui_r1/android_control.py',
        'benchmarks/vendor/infigui_r1/evaluate_android_control.py',
        'config/gui-benchmark-standard.json', 'config/gui-benchmark-matrix.json',
    )
    for name in required:
        if sha(ROOT / name) != pinned[name]:
            raise RuntimeError(f'Baseline source changed: {name}')
    return {name: pinned[name] for name in required}


def prepare_runtime(gemma_lanes):
    sources = verify_sources()
    config = read(ROOT / 'config/gui-benchmark-matrix.json')
    if config != CONFIG or len(config['models']) != 10:
        raise RuntimeError('Model or generation settings differ from baseline')
    config['storage'] = str(OUT)
    config['input_mode'] = 'AndroidControl screenshot+current accessibility tree'
    for runtime in (RUNTIME, *(RUNTIME / lane for lane in gemma_lanes)):
        save(runtime / 'config/gui-benchmark-matrix.json', config)
        (runtime / 'benchmarks/runtime/litert-nvidia-cache').mkdir(parents=True, exist_ok=True)
        for name in ('matrix_policy.py', 'matrix_images.py', 'serve_matrix.py'):
            path = runtime / 'benchmarks' / name
            path.parent.mkdir(exist_ok=True)
            if not path.exists():
                path.symlink_to(ROOT / 'benchmarks' / name)
    save(OUT / 'experiment.json', {
        'baseline': str(BASELINE), 'conditions': [m['id'] for m in CONFIG['models']],
        'episodes_per_condition': EPISODES, 'steps_per_level': STEPS, 'levels': LEVELS,
        'input': 'same PNG, goal and full prior actions, plus projected current accessibility tree',
        'same_reference_metric': True, 'max_tree_tokens': TREE_BUDGET, 'max_text_tokens': TEXT_BUDGET,
        'baseline_sources': sources, 'addon_sources': {p.name: sha(p) for p in (SCRIPT, ROOT / 'benchmarks/control_a11y_data.py')},
    })


def run_process(command, log, env=None):
    with log.open('ab') as stream:
        return subprocess.Popen(command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=stream,
                                stderr=subprocess.STDOUT)


def cuda_command(model, gpu):
    launch_path = BASELINE / model['id'] / 'cuda-launch.json'
    if launch_path.exists():
        launch = read(launch_path)
        if launch['physical_gpu'] != 6 or launch['cuda_runtime_ordinal'] != 0:
            raise RuntimeError('Baseline CUDA device mapping differs')
        command = list(launch['command'])
        if command[command.index('--alias') + 1] != model['id']:
            raise RuntimeError('Baseline CUDA launch model mismatch')
    else:
        # Same fixed arguments as the standard coordinator for models whose
        # baseline launcher did not reach backend initialization.
        cache = OUT.parent / 'model-cache'
        projector = next(f for f in model['auxiliary_files'] if 'mmproj' in f['id'])
        projector_path = cache / projector.get('cache_filename', projector['filename'])
        receipt = read(cache / f"{projector['id']}.verified.json")
        if receipt['sha256'] != projector['sha256'] or projector_path.stat().st_size != projector['bytes']:
            raise RuntimeError('Pinned vision projector is not verified')
        vision = CONFIG['vision']
        command = [
            str(OUT.parent / 'llama-cuda/bin/llama-server'),
            '--model', str(cache / model['filename']), '--alias', model['id'],
            '--host', '127.0.0.1', '--port', '18606',
            '--ctx-size', str(CONFIG['generation']['context_tokens'] * 8),
            '--parallel', '8', '--n-gpu-layers', '99', '--threads', '8', '--threads-batch', '8',
            '--batch-size', '2048', '--ubatch-size', '512', '--flash-attn', 'on',
            '--cache-type-k', 'f16', '--cache-type-v', 'f16', '--fit', 'off', '--jinja', '--no-webui',
            '--mmproj', str(projector_path),
            '--image-min-tokens', str(vision['qwen_min_image_tokens']),
            '--image-max-tokens', str(vision['qwen_max_image_tokens']),
        ]
    command[command.index('--port') + 1] = CUDA_PORTS[gpu]
    return command


def check_container():
    item = json.loads(subprocess.check_output(['docker', 'inspect', GEMMA_CONTAINER], text=True))[0]
    requests = item['HostConfig'].get('DeviceRequests') or []
    if (item['Config']['Labels'].get('causalityflinger.role') != 'a11y-litert'
            or not item['State']['Running']
            or [device for r in requests for device in r.get('DeviceIDs', [])] != ['7']
            or any(r.get('Count', 0) != 0 for r in requests)):
        raise RuntimeError('The project Vulkan container must expose physical GPU 7 only')


def prepare_gemma_container():
    running = subprocess.check_output(['docker', 'ps', '-a', '--filter', f'name=^{GEMMA_CONTAINER}$',
                                       '--format', '{{.Names}}'], text=True).splitlines()
    if GEMMA_CONTAINER not in running:
        baseline = json.loads(subprocess.check_output(['docker', 'inspect', BASELINE_GEMMA_CONTAINER], text=True))[0]
        command = ['docker', 'run', '--detach', '--name', GEMMA_CONTAINER,
                   '--label', 'causalityflinger.role=a11y-litert', *docker_gpu_args('7')]
        for binding in baseline['HostConfig']['Binds']:
            command.extend(['--volume', binding])
        command.extend(['--entrypoint', 'sleep', baseline['Image'], 'infinity'])
        subprocess.run(command, check=True, timeout=60, stdout=subprocess.DEVNULL)
    check_container()


@contextlib.contextmanager
def backend(model, gpu, lane):
    from serve_matrix import http

    model_id = model['id']
    folder = OUT / model_id
    gemma = model['backend'] == 'litert-vulkan'
    cuda_port = CUDA_PORTS[gpu]
    env = {**os.environ, 'CAUSALITY_GPU_DEVICES': str(gpu)}
    arguments = ['serve', '--model-id', model_id, '--gpu', str(gpu)]
    if lane:
        arguments.extend(['--lane', lane])
    command = [sys.executable, '-u', str(SCRIPT), *arguments]
    sock = socket_path(model_id, lane)
    children = []
    adapter = None
    adapter_log = folder / (f'adapter-{lane}.log' if lane else 'adapter.log')
    if gemma:
        check_container()
        command = [
            'docker', 'exec', '--user', f'{os.getuid()}:{os.getgid()}',
            '-e', 'CAUSALITY_GPU_DEVICES=7',
            '-e', '__EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/10_nvidia.json',
            '-w', str(ROOT), GEMMA_CONTAINER, str(ROOT / 'benchmarks/.venv-litert/bin/python'),
            *command[1:],
        ]
    if sock.exists():
        with socket.socket(socket.AF_UNIX) as probe:
            try:
                probe.connect(str(sock))
            except ConnectionRefusedError:
                sock.unlink()
            else:
                raise RuntimeError('An augmented adapter already owns the socket')
    try:
        if not gemma:
            cuda = cuda_command(model, gpu)
            binding = cuda_binding(gpu)
            uuid = binding['cuda_visible_devices']
            gpu_env = dict(env, CUDA_VISIBLE_DEVICES=uuid, NVIDIA_VISIBLE_DEVICES=uuid,
                           CAUSALITY_PHYSICAL_GPU_DEVICES=str(gpu))
            server = run_process(cuda, folder / 'cuda-server.log', gpu_env)
            save(folder / 'cuda-launch.json', {'command': cuda, 'pid': server.pid, 'physical_gpu': gpu,
                                               'physical_gpu_uuid': uuid, 'cuda_runtime_ordinal': 0,
                                               'port': cuda_port})
            children.append(server)
            for _ in range(300):
                if STOP.is_set() or server.poll() is not None:
                    raise RuntimeError('Augmented CUDA backend exited or was stopped')
                try:
                    if http(f'http://127.0.0.1:{cuda_port}/health').get('status') == 'ok':
                        break
                except (OSError, ValueError):
                    pass
                STOP.wait(1)
            else:
                raise RuntimeError('Augmented CUDA backend startup timeout')
        offset = adapter_log.stat().st_size if adapter_log.exists() else 0
        adapter = run_process(command, adapter_log, env)
        children.append(adapter)
        with adapter_log.open('rb') as log:
            log.seek(offset)
            def check():
                if STOP.is_set():
                    raise RuntimeError('Augmented evaluation stopped')
                if any(process.poll() is not None for process in children):
                    raise RuntimeError('Augmented inference process exited')
                if gemma and b'[Device] is lost.' in log.read():
                    raise RuntimeError('Augmented Vulkan device lost')
            for _ in range(300):
                check()
                if sock.is_socket():
                    break
                STOP.wait(1)
            else:
                raise RuntimeError('Augmented model adapter startup timeout')
            yield check
    finally:
        if gemma and adapter is not None and adapter.poll() is None:
            subprocess.run(['docker', 'exec', GEMMA_CONTAINER, 'pkill', '-TERM', '-f',
                            str(SCRIPT) + ' ' + ' '.join(arguments) + '$'], capture_output=True)
        for process in reversed(children):
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=35)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def make_summary(counts, steps):
    clicks = counts['reference_click_counted']
    return dict(
        counts, steps=steps,
        step_accuracy=counts['step_success'] / steps if steps else None,
        type_match_accuracy=counts['type_match'] / steps if steps else None,
        grounding_accuracy=counts['correct_click'] / clicks if clicks else None,
    )


def gemma_partition(lane, trees, partitions):
    level, _, index = lane.partition('-')
    return level, {identity for identity in trees if not index or sum(identity) % partitions == int(index)}


def run_model(model, trees, gpu, lane='', cuda_workers=8, gemma_partitions=1):
    from reference_control_metrics import score

    verify_sources()
    folder = OUT / model['id']
    folder.mkdir(exist_ok=True)
    shard_level, targets = gemma_partition(lane, trees, gemma_partitions)
    with backend(model, gpu, lane) as check:
        for level in (shard_level,) if lane else LEVELS:
            dest = folder / level
            seen = set()
            counts = collections.Counter()
            def account(row):
                identity = key(row)
                if identity in seen or identity not in targets:
                    raise RuntimeError('Duplicate or unknown prediction')
                seen.add(identity)
                for field, value in row['score'].items():
                    if isinstance(value, bool):
                        counts[field] += value
                counts['tree_attached'] += row['tree_nodes_in_prompt'] > 0
                counts['tree_nodes_in_prompt'] += row['tree_nodes_in_prompt']
            def progress():
                summary = make_summary(counts, len(seen))
                save(folder / f'summary-{lane or level}.json', summary)
            for saved in dest.glob('*/[0-9][0-9][0-9].json'):
                identity = int(saved.parent.name), int(saved.stem)
                if identity in targets:
                    row = read(saved)
                    if key(row) != identity:
                        raise RuntimeError('Checkpoint identity differs from its path')
                    account(row)
            progress()

            def predict(pair):
                feature, label = pair
                obs = {'width': feature['width'], 'height': feature['height'],
                       'elements': [], 'accessibility_nodes': trees[key(feature)]}
                token = ADAPTER_LANE.set(lane)
                try:
                    reply = matrix_client.infer(model['id'], obs, feature[level],
                                                screenshot=feature['screenshot'], purpose='reference_control')
                finally:
                    ADAPTER_LANE.reset(token)
                if reply.get('image_input', {}).get('count') != 1:
                    raise RuntimeError('Actual screenshot attachment is mandatory')
                user = reply.get('prompt', {}).get('user', '')
                if not user or (reply.get('status') == 'error' and 'raw_response' not in reply):
                    raise matrix_client.BackendUnavailable(reply.get('error', 'Model response missing'))
                if not user.startswith(feature[level]):
                    raise RuntimeError('Reference goal or full supplied action history changed')
                return {'episode_id': feature['episode_id'], 'step': feature['step'],
                        'reply': reply, 'tree_nodes_in_prompt': len(user.split(TREE_HEADER, 1)[1].splitlines())
                            if TREE_HEADER in user else 0,
                        'score': score(reply, label, feature['width'], feature['height'])}

            remaining = (pair for pair in pairs() if key(pair[0]) in targets and key(pair[0]) not in seen)
            workers = 1 if lane else cuda_workers
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                pending = set()
                while True:
                    check()
                    while len(pending) < workers and (pair := next(remaining, None)) is not None:
                        pending.add(pool.submit(predict, pair))
                    if not pending:
                        break
                    finished, pending = concurrent.futures.wait(
                        pending, timeout=2, return_when=concurrent.futures.FIRST_COMPLETED)
                    for future in finished:
                        row = future.result()
                        episode, step = key(row)
                        save(dest / str(episode) / f'{step:03d}.json', row)
                        account(row)
                        if len(seen) % 50 == 0:
                            progress()
            if seen != targets:
                raise RuntimeError('Full partition coverage required')
            progress()


def lock_active(path):
    if not path.exists():
        return False
    with path.open() as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


def merge_gemma_partitions(model, partitions):
    folder = OUT / model['id']
    for level in LEVELS:
        counts = collections.Counter()
        states = []
        for index in range(partitions):
            state = folder / f'state-{level}-{index}.json'
            summary = folder / f'summary-{level}-{index}.json'
            states.append(read(state)['stage'] if state.is_file() else 'queued')
            if summary.is_file():
                counts.update({name: value for name, value in read(summary).items()
                               if isinstance(value, int)})
        steps = counts.pop('steps', 0)
        if all(stage == 'completed' for stage in states):
            if steps != STEPS:
                raise RuntimeError(f'Gemma {level} has incomplete partition coverage')
            stage = 'completed'
        elif 'failed' in states:
            stage = 'failed'
        elif 'running' in states or 'restarting_backend' in states:
            stage = 'running'
        elif 'paused' in states:
            stage = 'paused'
        else:
            stage = 'queued'
        save(folder / f'state-{level}.json',
             {'stage': stage, 'physical_gpu': 7, 'runtime_ordinal': 0, 'partitions': states})
        save(folder / f'summary-{level}.json', make_summary(counts, steps))


def write_report():
    rows = []
    lines = [
        '# AndroidControl 스크린샷 + 접근성 비교', '',
        '스크린샷, 지시문과 이전 행동, 모델 설정, 채점 함수가 동일합니다. 추가 조건에 현재 화면의 접근성 트리를 제공합니다.',
        'Full Step SR은 각각 8,444단계에 도달한 후 표시합니다.', '',
        '| 모델 | 단계 | 기준 SR | 접근성 조건 진행 | 접근성 조건 SR | 차이 (%p) | 상태 |',
        '| --- | --- | ---: | ---: | ---: | ---: | --- |',
    ]
    def rate(value):
        return '—' if value is None else f'{100 * value:.2f}%'
    for model in CONFIG['models']:
        name = model['id']
        base = BASELINE / name / 'androidcontrol/summary.json'
        result = OUT / name / 'summary.json'
        state = OUT / name / 'state.json'
        base = read(base)['levels'] if base.is_file() else {}
        result = read(result)['levels'] if result.is_file() else {}
        for level in LEVELS:
            level_result = OUT / name / f'summary-{level}.json'
            level_state = OUT / name / f'state-{level}.json'
            current_state = level_state if level_state.is_file() else state
            status = read(current_state) if current_state.is_file() else {'stage': 'queued'}
            stage = status['stage']
            reference, new = base.get(level, {}), result.get(level, {})
            if level_result.is_file():
                new = read(level_result)
            first = reference.get('step_accuracy') if reference.get('steps') == STEPS else None
            second = new.get('step_success', 0) / STEPS if new.get('steps') == STEPS else None
            delta = 100 * (second - first) if None not in (first, second) else None
            steps = new.get('steps', 0)
            lines.append(f'| {name} | {level} | {rate(first)} | {steps}/{STEPS} | {rate(second)} | {delta:+.2f} | {stage} |'
                         if delta is not None else
                         f'| {name} | {level} | {rate(first)} | {steps}/{STEPS} | {rate(second)} | — | {stage} |')
            rows.append({'model': name, 'level': level, **status, 'baseline': reference,
                         'screenshot_a11y': new, 'full_step_sr_delta_pp': delta})
    save(OUT / 'comparison.json', {'rows': rows})
    destination = OUT / 'comparison.md'
    temporary = destination.with_suffix('.part')
    temporary.write_text('\n'.join(lines) + '\n')
    temporary.replace(destination)


def matrix(cuda_workers, gemma_parallelism, share_gpu7, cuda_gpus, gemma_partitions):
    if not set(cuda_gpus) <= set(CUDA_PORTS):
        raise RuntimeError('Only physical GPUs 6 and 7 may run the benchmark')
    lock = (OUT / 'matrix.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    gemma_lanes = (list(LEVELS) if gemma_partitions == 1 else
                   [f'{level}-{index}' for level in LEVELS for index in range(gemma_partitions)])
    prepare_runtime(gemma_lanes)
    signal.signal(signal.SIGTERM, lambda *_: STOP.set())
    signal.signal(signal.SIGINT, lambda *_: STOP.set())
    write_report()
    while not (OUT / 'dataset.json').is_file():
        if (OUT / 'preparation-failed.json').is_file():
            raise RuntimeError('Full dataset preparation failed; see prepare.log')
        if STOP.wait(5):
            return
    data = read(OUT / 'dataset.json')
    if data['pixel_matches'] != STEPS or sha(OUT / 'accessibility.jsonl') != data['tree_sha256']:
        raise RuntimeError('Verified full tree cache required')
    for kind in ('features', 'labels'):
        if sha(BASELINE / 'common' / f'reference-{kind}.jsonl') != data[f'reference_{kind}_sha256']:
            raise RuntimeError('Reference input or scoring labels changed')
    with (OUT / 'accessibility.jsonl').open() as stream:
        trees = {key(row): row['nodes'] for row in map(json.loads, stream)}
    if len(trees) != STEPS:
        raise RuntimeError('Duplicate or missing accessibility observations')
    matrix_client.socket_path = lambda model_id: socket_path(model_id, ADAPTER_LANE.get())
    prepare_gemma_container()
    save(OUT / 'parallel-layout.json', {
        'cuda': {'physical_gpu_6_workers': cuda_workers, 'physical_gpu_7_workers_with_baseline': 4,
                 'physical_gpu_7_workers_after_baseline': cuda_workers, 'overlap_on_gpu_7': share_gpu7,
                 'physical_gpus': list(cuda_gpus),
                 'dedicated_gpu_workers': cuda_workers},
        'gemma': {'physical_gpu': 7, 'workers': gemma_parallelism * gemma_partitions,
                  'partitions_per_level': gemma_partitions, 'container': GEMMA_CONTAINER},
        'cuda_runtime_ordinal_per_process': 0,
    })
    gemma_baseline_lock = BASELINE / 'world-recovery/gemma-resume.lock'

    def evaluate(model, gpu, level=''):
        if STOP.is_set():
            return
        folder = OUT / model['id']
        folder.mkdir(exist_ok=True)
        state = folder / (f'state-{level}.json' if level else 'state.json')
        if state.is_file() and read(state)['stage'] == 'completed':
            return
        placement = {'physical_gpu': gpu, 'runtime_ordinal': 0}
        for attempt in range(1, 4):
            workers = min(4, cuda_workers) if gpu == 7 and lock_active(gemma_baseline_lock) else cuda_workers
            save(state, {'stage': 'running', 'attempt': attempt, **placement})
            try:
                run_model(model, trees, gpu, level, workers, gemma_partitions)
            except Exception as error:
                transient = isinstance(error, matrix_client.BackendUnavailable) or str(error) in (
                    'Augmented Vulkan device lost', 'Augmented inference process exited',
                    'Augmented CUDA backend exited or was stopped',
                )
                if attempt < 3 and transient and not STOP.is_set():
                    save(state, {'stage': 'restarting_backend', 'error': str(error), **placement})
                    if not STOP.wait(10):
                        continue
                stage = 'paused' if STOP.is_set() else 'failed'
                save(state, {'stage': stage, 'error': str(error), **placement})
                print(model['id'], level, placement, stage.upper(), repr(error), flush=True)
            else:
                save(state, {'stage': 'completed', **placement})
                print(model['id'], level, placement, 'COMPLETE', flush=True)
            break

    gemma = next(m for m in CONFIG['models'] if m['backend'] == 'litert-vulkan')
    qwen_models = collections.deque()
    resume = {}
    for model in CONFIG['models']:
        if model['backend'] != 'llama-cpp-cuda':
            continue
        folder = OUT / model['id']
        state_path = folder / 'state.json'
        state = read(state_path) if state_path.is_file() else {}
        if state.get('stage') == 'completed':
            continue
        gpu = state.get('physical_gpu')
        if gpu in cuda_gpus and gpu not in resume and any(folder.glob('*/*/[0-9][0-9][0-9].json')):
            resume[gpu] = model
        else:
            qwen_models.append(model)
    queue_lock = threading.Lock()

    def qwen_lane(gpu):
        if gpu == 7 and not share_gpu7:
            while lock_active(gemma_baseline_lock):
                if STOP.wait(30):
                    return
        if gpu in resume:
            evaluate(resume[gpu], gpu)
        while not STOP.is_set():
            with queue_lock:
                if not qwen_models:
                    return
                # Run slow conditions first on available dedicated cards.
                model = qwen_models.popleft() if gpu == 6 else qwen_models.pop()
            evaluate(model, gpu)

    def gemma_lane(levels):
        for level in levels:
            evaluate(gemma, 7, level)

    def report():
        if gemma_partitions > 1:
            merge_gemma_partitions(gemma, gemma_partitions)
        write_report()

    gemma_groups = [(lane,) for lane in gemma_lanes] if gemma_parallelism == 2 else [gemma_lanes]
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(cuda_gpus) + len(gemma_groups)) as pool:
        futures = [pool.submit(qwen_lane, gpu) for gpu in cuda_gpus]
        futures.extend(pool.submit(gemma_lane, levels) for levels in gemma_groups)
        while not all(future.done() for future in futures):
            report()
            time.sleep(15)
        for future in futures:
            future.result()
    report()
    if STOP.is_set():
        return
    if not all(row['stage'] == 'completed' for row in read(OUT / 'comparison.json')['rows']):
        raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['matrix', 'serve'])
    parser.add_argument('--model-id')
    parser.add_argument('--gpu', type=int, choices=CUDA_PORTS)
    parser.add_argument('--lane', choices=('', *LEVELS, *(f'{level}-{i}' for level in LEVELS for i in (0, 1))),
                        default='')
    parser.add_argument('--cuda-workers', type=int, choices=range(1, 9), default=8)
    parser.add_argument('--gemma-parallelism', type=int, choices=(1, 2), default=2)
    parser.add_argument('--gemma-partitions', type=int, choices=(1, 2), default=1)
    parser.add_argument('--share-gpu7', action='store_true')
    parser.add_argument('--qwen-gpus', nargs='+', type=int, choices=sorted(CUDA_PORTS), default=(6, 7),
                        help='Explicit physical host GPUs for this AndroidControl CUDA evaluation')
    args = parser.parse_args()
    if len(set(args.qwen_gpus)) != len(args.qwen_gpus):
        parser.error('duplicate physical GPU in --qwen-gpus')
    if args.gemma_partitions > 1 and args.gemma_parallelism != 2:
        parser.error('partitioned Gemma requires both levels in parallel')
    if args.command == 'serve':
        model = next((m for m in CONFIG['models'] if m['id'] == args.model_id), None)
        if not model or args.gpu is None:
            parser.error('a configured model and GPU are required')
        vulkan = model['backend'] == 'litert-vulkan'
        if vulkan != bool(args.lane) or (vulkan and args.gpu != 7):
            parser.error('Gemma requires a level lane and physical GPU 7')
        serve(args.model_id, args.gpu, args.lane)
    else:
        matrix(args.cuda_workers, args.gemma_parallelism, args.share_gpu7, args.qwen_gpus,
               args.gemma_partitions)
