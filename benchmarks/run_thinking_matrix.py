"""Run and checkpoint thinking-on AndroidWorld and both AndroidControl conditions."""

import argparse
import collections
import concurrent.futures
import contextlib
import datetime
import fcntl
import functools
import hashlib
import json
import os
import pathlib
import queue
import signal
import socket
import subprocess
import sys
import threading
import time

from control_a11y_data import BASELINE, CONFIG, LEVELS, OUT as OLD_A11Y, ROOT, STEPS, TREE_HEADER, key, pairs, read, save, sha
from gpu_policy import ALLOWED, apply_gpu_policy, docker_gpu_args

apply_gpu_policy()

import matrix_client
import matrix_images
import context_history
from reference_control_metrics import score
from run_control_a11y import make_summary, verify_sources
from serve_thinking_matrix import (ACTION_TOKENS, HOST_CUDA_GPUS, SOCKETS, STORE, THINKING,
                                   bound_cuda_uuid, http, model_socket)

SCRIPT = pathlib.Path(__file__).resolve()
SERVER = SCRIPT.with_name('serve_thinking_matrix.py')
HISTORY_RUNNER = SCRIPT.with_name('run_context_history.py')
GEMMA = 'gemma-4-e2b-vision'
GEMMA_CONTAINERS = {6: 'causality-thinking-litert-6', 7: 'causality-a11y-litert-7'}
GEMMA_DEVICES = (7,) * 6
CUDA_WORKERS = 12
CUDA_SLOTS = CUDA_WORKERS + 4
STOP = threading.Event()
ROUTE = threading.local()


def cache_control_images():
    encode = matrix_images.encode_screenshot
    locks = [threading.Lock() for _ in range(256)]

    @functools.lru_cache(maxsize=STEPS)
    def cached(path, width, height, max_long_edge):
        return encode(path, {'width': width, 'height': height}, max_long_edge)

    def shared(path, observation, max_long_edge=1280):
        path = str(path)
        with locks[hash(path) % len(locks)]:
            return cached(path, observation['width'], observation['height'], max_long_edge)

    matrix_images.encode_screenshot = shared


def link_outputs():
    STORE.mkdir(exist_ok=True)
    SOCKETS.mkdir(exist_ok=True)
    link = ROOT / 'artifacts' / STORE.name
    if not link.exists():
        link.symlink_to(STORE, target_is_directory=True)
    if link.resolve() != STORE:
        raise RuntimeError('Thinking-on result link points at another experiment')


def spawn(command, log, env=None):
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open('ab') as stream:
        return subprocess.Popen(command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                stdout=stream, stderr=subprocess.STDOUT)


def stop_container_worker(container, expected):
    listing = subprocess.check_output(['docker', 'top', container, '-eo', 'pid,args'], text=True)
    for row in listing.splitlines()[1:]:
        pid, command = row.strip().split(None, 1)
        if not command.endswith(expected):
            continue
        try:
            fields = (pathlib.Path('/proc') / pid / 'status').read_text().splitlines()
            namespace_pid = next(line.split()[-1] for line in fields if line.startswith('NSpid:'))
        except FileNotFoundError:
            continue
        subprocess.run(['docker', 'exec', container, 'kill', '-TERM', namespace_pid],
                       capture_output=True, timeout=15)


def verify_weights(model, command):
    cache = BASELINE.parent / 'model-cache'
    for item, flag in [(model, '--model'), *((m, '--mmproj') for m in model['auxiliary_files'])]:
        path = pathlib.Path(command[command.index(flag) + 1])
        receipt = read(cache / (item['id'] + '.verified.json'))
        if path.stat().st_size != item['bytes'] or receipt['sha256'] != item['sha256']:
            raise RuntimeError(f'Pinned model dependency mismatch: {item["id"]}')


def ensure_gemma_container(gpu):
    name = GEMMA_CONTAINERS[gpu]
    role = 'a11y-litert' if gpu == 7 else 'thinking-litert'
    result = subprocess.run(['docker', 'inspect', name], capture_output=True, text=True)
    if result.returncode and gpu == 6:
        source = json.loads(subprocess.check_output(['docker', 'inspect', GEMMA_CONTAINERS[7]], text=True))[0]
        command = ['docker', 'run', '-d', '--name', name, '--label', f'causalityflinger.role={role}',
                   *docker_gpu_args('6')]
        for binding in source['HostConfig']['Binds']:
            command.extend(['--volume', binding])
        subprocess.run([*command, '--entrypoint', 'sleep', source['Image'], 'infinity'],
                       check=True, stdout=subprocess.DEVNULL, timeout=45)
        result = subprocess.run(['docker', 'inspect', name], check=True, capture_output=True, text=True)
    info = json.loads(result.stdout)[0]
    requests = info['HostConfig']['DeviceRequests'] or []
    if (not info['State']['Running'] or info['Config']['Labels'].get('causalityflinger.role') != role
            or [d for r in requests for d in r.get('DeviceIDs', [])] != [str(gpu)]
            or any(r.get('Count', 0) != 0 for r in requests)):
        raise RuntimeError(f'Gemma container must expose only physical GPU {gpu}')
    return name


@contextlib.contextmanager
def inference(model, gpu, lane=0, host_cuda_fanout=False, with_history=False,
              *, cuda_launch=None, adapter_entry=None):
    name = model['id']
    store = context_history.OUT if with_history else STORE
    folder = store / name / 'inference'
    gemma = name == GEMMA
    port = 18710 + gpu
    arguments = [*(adapter_entry or [str(SERVER)]), '--model', name, '--gpu', str(gpu), '--lane', str(lane)]
    selected = str(gpu) if gpu in ALLOWED else os.environ['CAUSALITY_GPU_DEVICES']
    environment = {**os.environ, 'PYTHONPATH': f'{ROOT}/scripts:{ROOT}/benchmarks',
                   'CAUSALITY_GPU_DEVICES': selected}
    sock = model_socket(name, lane)
    if with_history:
        if (gemma or not host_cuda_fanout) and gpu not in ALLOWED:
            raise ValueError('Additional context devices require explicit host CUDA authorization')
        port += 40
        arguments.append('--context-history')
        sock = context_history.SOCKETS / sock.name
    if sock.exists():
        with socket.socket(socket.AF_UNIX) as probe:
            try:
                probe.connect(str(sock))
            except ConnectionRefusedError:
                sock.unlink()
            else:
                raise RuntimeError(f'Another process owns {sock}')
    children = []
    adapter = None
    container = None
    try:
        if gemma:
            container = ensure_gemma_container(gpu)
            command = ['docker', 'exec', '--user', f'{os.getuid()}:{os.getgid()}',
                       '-e', f'CAUSALITY_GPU_DEVICES={gpu}', '-e', 'PYTHONPATH=' + environment['PYTHONPATH'],
                       '-e', '__EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/10_nvidia.json',
                       '-w', str(ROOT), container, str(ROOT / 'benchmarks/.venv-litert/bin/python'), '-u', *arguments]
        else:
            uuid = bound_cuda_uuid(gpu, host_cuda_fanout)
            launch = cuda_launch if cuda_launch is not None else read(BASELINE / name / 'cuda-launch.json')
            cuda = list(launch['command'])
            if cuda[cuda.index('--alias') + 1] != name or launch['cuda_runtime_ordinal'] != 0:
                raise RuntimeError('Pinned CUDA launch identity mismatch')
            verify_weights(model, cuda)
            cuda[cuda.index('--port') + 1] = str(port)
            cuda[cuda.index('--parallel') + 1] = str(CUDA_SLOTS)
            cuda[cuda.index('--ctx-size') + 1] = str(CONFIG['generation']['context_tokens'] * CUDA_SLOTS)
            cuda.extend(['--cache-ram', '0'])
            if with_history:
                cuda.extend(['--reasoning', 'off'])
            else:
                cuda.extend(['--reasoning', 'on', '--reasoning-format', 'deepseek',
                             '--reasoning-budget', str(THINKING)])
            env = dict(environment, CUDA_VISIBLE_DEVICES=uuid, NVIDIA_VISIBLE_DEVICES=uuid,
                       CAUSALITY_PHYSICAL_GPU_DEVICES=str(gpu), CUDA_DEVICE_ORDER='PCI_BUS_ID')
            server = spawn(cuda, folder / 'cuda.log', env)
            children.append(server)
            save(folder / 'cuda-launch.json', {'pid': server.pid, 'physical_gpu': gpu,
                                               'gpu_uuid': uuid, 'runtime_ordinal': 0, 'command': cuda})
            for _ in range(180):
                if server.poll() is not None or STOP.is_set():
                    raise RuntimeError('CUDA inference server exited')
                try:
                    if http(f'http://127.0.0.1:{port}/health').get('status') == 'ok':
                        break
                except OSError:
                    pass
                STOP.wait(1)
            else:
                raise RuntimeError('CUDA inference server did not become ready')
            command = [sys.executable, '-u', *arguments, '--port', str(port), '--uuid', uuid]
            if host_cuda_fanout:
                command.append('--authorize-benchmark-host-cuda')
        log = folder / f'adapter-{lane}.log'
        offset = log.stat().st_size if log.exists() else 0
        adapter = spawn(command, log, environment)
        children.append(adapter)
        with log.open('rb') as stream:
            stream.seek(offset)
            failure = threading.Event()
            log_lock = threading.Lock()

            def check():
                if STOP.is_set() or any(proc.poll() is not None for proc in children):
                    raise matrix_client.BackendUnavailable('Thinking-on backend stopped')
                if gemma:
                    with log_lock:
                        if b'[Device] is lost.' in stream.read():
                            failure.set()
                if failure.is_set():
                    raise matrix_client.BackendUnavailable('LiteRT Vulkan device lost')

            for _ in range(180):
                check()
                if sock.is_socket():
                    break
                STOP.wait(1)
            else:
                raise RuntimeError(f'Thinking-on adapter did not become ready: {log}')
            yield check
    finally:
        if gemma and container and adapter:
            stop_container_worker(container, ' '.join(arguments))
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=25)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


def request(model_id, obs, goal, image, purpose, lane=0):
    ROUTE.lane = lane
    return matrix_client.infer(model_id, obs, goal, screenshot=image, purpose=purpose)


def smoke(model, gpu, lane):
    name = model['id']
    from PIL import Image
    from androidworld_policy import observe
    from androidworld_policy_v3 import decorate

    here = STORE / name / 'inference'
    image = here / f'smoke-{lane}.png'
    Image.new('RGB', (1080, 2400), '#e6f1ff').save(image)
    node = {'unique_id': 1, 'text': 'Confirm', 'class_name': 'android.widget.Button',
            'package_name': 'fixture.test', 'is_visible_to_user': True, 'is_clickable': True,
            'is_enabled': True, 'bounds_in_screen': {'left': 12, 'top': 338, 'right': 700, 'bottom': 466}}
    forest = {'windows': [{'is_active': True, 'window_type': 'TYPE_APPLICATION', 'tree': {'nodes': [node]}}]}
    world = decorate(observe(forest, 1080, 2400, 'thinking-smoke'), forest)
    control = {'width': 1080, 'height': 2400, 'elements': [],
               'accessibility_nodes': [[0, -1, 'Button', [12, 338, 700, 466], 'C', ['Confirm']]]}
    tests = [
        ('act', world, 'Tap Confirm and then wait for the app to finish. Take the next action.'),
        ('reference_control', control, 'The user query: Wait for the app to finish loading.\nCurrent step query: Wait.'),
        ('reference_control_a11y', control, 'The user query: Tap the Confirm button.\nCurrent step query: Tap Confirm.'),
    ]
    responses = []
    for purpose, obs, goal in tests:
        reply = request(name, obs, goal, image, purpose, lane)
        responses.append({'purpose': purpose, 'reply': reply})
    save(here / f'smoke-{lane}.json', {'excluded_from_scores': True, 'gpu': gpu, 'responses': responses})
    if not all(r['reply'].get('status') == 'ok' and r['reply']['image_input']['count'] == 1 for r in responses):
        raise RuntimeError(f'Final action transport probe failed: {name} lane {lane}')
    if not any(r['reply'].get('thinking', {}).get('observed_chars') for r in responses):
        raise RuntimeError(f'No reasoning channel observed: {name} lane {lane}')
    print('THINKING_SMOKE_OK', name, gpu, lane,
          [r['reply']['thinking']['observed_chars'] for r in responses], flush=True)


def smoke_only():
    picks = [('qwen3.5-4b-q6_k', 6), (GEMMA, 7)]
    models = {m['id']: m for m in CONFIG['models']}

    def probe(model, gpu):
        with inference(model, gpu) as check:
            check()
            smoke(model, gpu, 0)

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(probe, models[name], gpu) for name, gpu in picks]
        for future in futures:
            future.result()


def control_lane(model, lane, lanes, check, features, trees, frame_limit=None, windows=None,
                 *, paired_baseline=None):
    store = STORE if frame_limit is None else context_history.condition(frame_limit)
    for mode in ('screenshot', 'screenshot_a11y'):
        folder = store / model / mode
        for level in LEVELS:
            targets = {key(f) for f, _ in features if sum(key(f)) % lanes == lane}
            seen = set()
            counts = collections.Counter()
            dest = folder / level
            summary = folder / f'{level}-{lane}.json'
            baseline = (BASELINE / model / 'androidcontrol' if mode == 'screenshot' else OLD_A11Y / model) / level
            if paired_baseline is not None:
                baseline = paired_baseline(mode, level)

            def commit(row):
                identity = key(row)
                if identity not in targets or identity in seen:
                    raise RuntimeError('Duplicate or invalid benchmark checkpoint')
                seen.add(identity)
                counts.update({k: int(v) for k, v in row['score'].items() if isinstance(v, bool)})
                counts['observed_thinking'] += int(bool(row['reply']['thinking']['observed_chars']))
                counts['tree_attached'] += int(row['tree_nodes'] > 0)
                if frame_limit is not None and baseline is not None:
                    counts.update(context_history.paired_control(row, baseline))

            for example in dest.glob('*/[0-9][0-9][0-9].json'):
                if (int(example.parent.name), int(example.stem)) in targets:
                    commit(read(example))

            def progress():
                save(summary, make_summary(counts, len(seen)))

            def predict(pair):
                feature, label = pair
                identity = key(feature)
                prior = []
                if frame_limit and frame_limit > 1:
                    prior = windows[identity][-(frame_limit - 1):]
                obs = {'width': feature['width'], 'height': feature['height'], 'elements': []}
                purpose = 'reference_control'
                if mode == 'screenshot_a11y':
                    obs['accessibility_nodes'] = trees[identity]
                    purpose = 'reference_control_a11y'
                if frame_limit is None:
                    reply = request(model, obs, feature[level], feature['screenshot'], purpose, lane)
                else:
                    reply = context_history.infer(
                        model, obs, feature[level], context_history.SOCKETS / model_socket(model, lane).name,
                        feature['screenshot'], prior=prior, purpose=purpose)
                if ('raw_response' not in reply or 'thinking' not in reply
                        or reply.get('image_input', {}).get('count') != 1):
                    raise matrix_client.BackendUnavailable(str(reply.get('error', 'Missing real model output')))
                prompt = reply['prompt']['user']
                if not prompt.startswith(feature[level]) or (mode == 'screenshot' and prompt != feature[level]):
                    raise RuntimeError('Reference prompt drift')
                nodes = len(prompt.split(TREE_HEADER, 1)[1].splitlines()) if TREE_HEADER in prompt else 0
                return {'episode_id': identity[0], 'step': identity[1], 'reply': reply, 'tree_nodes': nodes,
                        'score': score(reply, label, feature['width'], feature['height'])}

            remaining = (p for p in features if key(p[0]) in targets and key(p[0]) not in seen)
            progress()
            width = 1 if model == GEMMA else CUDA_WORKERS
            with concurrent.futures.ThreadPoolExecutor(max_workers=width) as pool:
                pending = set()
                while True:
                    check()
                    while len(pending) < width and (pair := next(remaining, None)) is not None:
                        pending.add(pool.submit(predict, pair))
                    if not pending:
                        break
                    results, pending = concurrent.futures.wait(
                        pending, timeout=2, return_when=concurrent.futures.FIRST_COMPLETED)
                    for task in results:
                        row = task.result()
                        episode, step = key(row)
                        save(dest / str(episode) / f'{step:03d}.json', row)
                        commit(row)
                        if len(seen) % 50 == 0:
                            progress()
            if seen != targets:
                raise RuntimeError('Full control shard coverage required')
            progress()


def run_world_worker(model, slot):
    from world_thinking_worker import run

    inference_lane = 1 if model == GEMMA and slot == 5 else 0
    matrix_client.socket_path = lambda name: model_socket(name, inference_lane)
    if os.environ.get('CAUSALITY_WORLD_SLOT') != str(slot):
        raise RuntimeError('AndroidWorld worker launched in the wrong emulator')
    run(model, slot, STORE)


def emulator_container(slot):
    from world_instances import instance

    if slot < 4:
        return instance(slot)['container']
    entry = next(d for d in read(STORE / 'emulators.json')['instances'] if d['id'] == slot)
    name = entry['container']
    info = json.loads(subprocess.check_output(['docker', 'inspect', name], text=True))[0]
    if (name != f'causality-thinking-world-{slot}'
            or info['Config']['Labels'].get('causalityflinger.role') != 'thinking-world'
            or info['HostConfig']['DeviceRequests']
            or any('nvidia' in device['PathInContainer'] for device in info['HostConfig']['Devices'])):
        raise RuntimeError('Unverified expansion emulator')
    return name


def stop_world_worker(container, model, slot):
    stop_container_worker(container, str(SCRIPT) + f' world --model {model} --slot {slot}')


def world_process(model, slots, check, frame_limit=None):
    store = STORE if frame_limit is None else context_history.condition(frame_limit)
    path = store / model / 'androidworld' / 'summary.json'
    while not STOP.is_set():
        check()
        if path.is_file() and read(path)['status'] == 'completed':
            return
        try:
            slot = slots.get(timeout=2)
            break
        except queue.Empty:
            continue
    else:
        return
    try:
        env = dict(os.environ, CAUSALITY_WORLD_SLOT=str(slot), CAUSALITY_GPU_DEVICES='6,7')
        container = emulator_container(slot)
        worker_script = SCRIPT if frame_limit is None else HISTORY_RUNNER
        args = ['python', '-u', str(worker_script), 'world', '--model', model, '--slot', str(slot)]
        if frame_limit is not None:
            args.extend(['--frames', str(frame_limit)])
        if slot < 4:
            cmd = [sys.executable, str(ROOT / 'scripts/gui-benchmarks.py'), 'exec', '--',
                   'env', 'CAUSALITY_GPU_DEVICES=6,7', *args]
        else:
            cmd = ['docker', 'exec', '-e', f'CAUSALITY_WORLD_SLOT={slot}', '-e', 'CAUSALITY_GPU_DEVICES=6,7',
                   '-e', f'PATH={ROOT}/benchmarks/.venv/bin:/opt/android-sdk/platform-tools:/usr/bin:/bin',
                   '-e', f'PYTHONPATH={ROOT}/benchmarks:{ROOT}/benchmarks/vendor/android_world',
                   '-e', 'TF_NUM_INTEROP_THREADS=2', '-e', 'TF_NUM_INTRAOP_THREADS=2',
                   '-w', str(ROOT), container, *args]
        log = store / model / 'androidworld' / f'slot-{slot}.log'
        for attempt in range(1, 3):
            if STOP.is_set():
                return
            worker = spawn(cmd, log, env)

            try:
                while worker.poll() is None and not STOP.wait(2):
                    check()
            finally:
                if worker.poll() is None or STOP.is_set():
                    if frame_limit is None:
                        stop_world_worker(container, model, slot)
                    else:
                        stop_container_worker(container, ' '.join(args[2:]))
                if worker.poll() is None:
                    try:
                        worker.wait(timeout=20)
                    except subprocess.TimeoutExpired:
                        worker.terminate()
                        worker.wait(timeout=10)
            if STOP.is_set():
                return
            if worker.returncode == 0:
                return
            print('WORLD_WORKER_RETRY', model, slot, attempt, worker.returncode, flush=True)
        raise RuntimeError(f'AndroidWorld incomplete: {log}')
    finally:
        slots.put(slot)


def world_group(model, devices, workers, check, frame_limit=None):
    store = STORE if frame_limit is None else context_history.condition(frame_limit)
    summary = store / model / 'androidworld' / 'summary.json'
    for _ in range(3):
        if STOP.is_set() or (summary.is_file() and read(summary)['status'] == 'completed'):
            return
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            runs = [pool.submit(world_process, model, devices, check, frame_limit) for _ in range(workers)]
            for run in concurrent.futures.as_completed(runs):
                try:
                    run.result()
                except RuntimeError as error:
                    check()
                    print('THINKING_WORLD_SHARD_RETRY', model, repr(error), flush=True)
    if not STOP.is_set() and (not summary.is_file() or read(summary)['status'] != 'completed'):
        raise RuntimeError(f'AndroidWorld is missing valid official trials: {model}')


def report():
    lines = ['# Thinking-on 벤치마크', '', 'AndroidWorld는 116과제, AndroidControl 각 수준은 8,444단계다.', '',
             '| 모델 | GPU | 상태 | World | 화면 High | 화면 Low | 화면+트리 High | 화면+트리 Low |',
             '| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |']
    rows = []
    for m in CONFIG['models']:
        model = m['id']
        folder = STORE / model
        state_file = folder / 'state.json'
        state = read(state_file) if state_file.is_file() else {'stage': 'queued'}
        scores = {}
        path = folder / 'androidworld/summary.json'
        world = read(path) if path.is_file() else {}
        valid = world.get('valid_official_trials', 0)
        cells = [model, str(state.get('gpu', '—')), state['stage'],
                 f"{world['official_success_rate']:.2%}" if valid == 116 else f'{valid}/116']
        for mode in ('screenshot', 'screenshot_a11y'):
            for level in LEVELS:
                stats = collections.Counter()
                for part in (folder / mode).glob(f'{level}-[0-9].json'):
                    stats.update({k: v for k, v in read(part).items() if isinstance(v, int)})
                n = stats.pop('steps', 0)
                if n > STEPS:
                    raise RuntimeError('Control summary exceeds released coverage')
                scores[f'{mode}/{level}'] = make_summary(stats, n)
                cells.append(f"{stats['step_success'] / n:.2%}" if n == STEPS else f'{n}/{STEPS}')
        rows.append({'model': model, **state, 'world_valid': valid,
                     'world_rate': world.get('official_success_rate') if valid == 116 else None, 'control': scores})
        lines.append('| ' + ' | '.join(cells) + ' |')
    save(STORE / 'progress.json', {'updated_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                                   'rows': rows})
    tmp = STORE / 'progress.md.part'
    tmp.write_text('\n'.join(lines) + '\n')
    tmp.replace(STORE / 'progress.md')
    if all(row['stage'] == 'completed' for row in rows):
        comparison(rows)


def comparison(rows):
    baseline = {row['model']: row for row in read(BASELINE / 'report.json')['rows']}
    a11y = {(row['model'], row['level']): row for row in read(OLD_A11Y / 'comparison.json')['rows']}
    lines = ['# Thinking-off → thinking-on', '',
             '| 모델 | AndroidWorld | 화면 High | 화면 Low | 화면+트리 High | 화면+트리 Low |',
             '| --- | ---: | ---: | ---: | ---: | ---: |']

    def delta(before, after):
        return f'{before:.2%} → {after:.2%} ({100 * (after - before):+.2f}%p)'

    for row in rows:
        name = row['model']
        old = baseline[name]
        cells = [name, delta(old['androidworld']['official_success_rate'], row['world_rate'])]
        for mode in ('screenshot', 'screenshot_a11y'):
            for level in LEVELS:
                before = (old['androidcontrol'][level]['accuracy'] if mode == 'screenshot' else
                          a11y[name, level]['screenshot_a11y']['step_accuracy'])
                after = row['control'][f'{mode}/{level}']
                if after['steps'] != STEPS:
                    raise RuntimeError('Result is missing reference coverage')
                cells.append(delta(before, after['step_accuracy']))
        lines.append('| ' + ' | '.join(cells) + ' |')
    tmp = STORE / 'comparison.md.part'
    tmp.write_text('\n'.join(lines) + '\n')
    tmp.replace(STORE / 'comparison.md')


def matrix(gpus, host_cuda_fanout=False):
    lock = (STORE / 'matrix.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    provenance = verify_sources()
    dataset = read(OLD_A11Y / 'dataset.json')
    if dataset['pixel_matches'] != STEPS or sha(OLD_A11Y / 'accessibility.jsonl') != dataset['tree_sha256']:
        raise RuntimeError('Verified accessibility data required')
    for kind in ('features', 'labels'):
        if sha(BASELINE / 'common' / f'reference-{kind}.jsonl') != dataset[f'reference_{kind}_sha256']:
            raise RuntimeError('Reference AndroidControl inputs changed')
    manifest = {'baseline': str(BASELINE), 'accessibility_baseline': str(OLD_A11Y),
                'thinking_budget': THINKING, 'action_token_reserve': ACTION_TOKENS, 'settings': CONFIG,
                'baseline_source_sha256': provenance, 'sources_sha256': {
                    p.name: sha(p) for p in (SCRIPT, SERVER, SCRIPT.with_name('world_thinking_worker.py'))},
                'gpu_policy': {'cuda_physical': gpus, 'vulkan_physical': sorted(set(GEMMA_DEVICES)), 'runtime_ordinal': 0},
                'androidworld_tasks_per_model': 116, 'androidcontrol_steps_per_level': STEPS}
    path = STORE / 'experiment.json'
    if path.exists() and read(path) != manifest:
        raise RuntimeError('Cannot resume a thinking-on experiment with changed sources or settings')
    save(path, manifest)
    features = list(pairs())
    cache_control_images()
    with (OLD_A11Y / 'accessibility.jsonl').open() as stream:
        trees = {key(row): row['nodes'] for row in map(json.loads, stream)}
    if len(features) != STEPS or {key(f) for f, _ in features} != set(trees):
        raise RuntimeError('Reference data coverage mismatch')
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: STOP.set())
    models = {m['id']: m for m in CONFIG['models']}
    active = sorted(set(gpus) | set(GEMMA_DEVICES), key=lambda gpu: (gpu != 6, gpu))
    pending = iter(m for m in reversed(CONFIG['models']) if m['id'] != GEMMA)
    initial = {gpu: next(pending, None) for gpu in active if gpu not in GEMMA_DEVICES}
    compute = queue.Queue()
    for model in pending:
        compute.put(model)
    slots = queue.Queue()
    admitted = {0, 1, 2}
    for slot in sorted(admitted):
        slots.put(slot)
    gemma_slots = queue.Queue()
    gemma_slots.put(3)
    gemma_admitted = {3}

    def admit_ready_emulators():
        extra = STORE / 'emulators.json'
        ids = {entry['id'] for entry in read(extra)['instances']} if extra.is_file() else set()
        if 5 in ids and 5 not in gemma_admitted:
            emulator_container(5)
            gemma_slots.put(5)
            gemma_admitted.add(5)
        for slot in sorted(ids - admitted - gemma_admitted):
            emulator_container(slot)
            slots.put(slot)
            admitted.add(slot)
        summary = STORE / GEMMA / 'androidworld' / 'summary.json'
        if summary.is_file() and read(summary)['status'] == 'completed':
            while not gemma_slots.empty():
                try:
                    slot = gemma_slots.get_nowait()
                except queue.Empty:
                    break
                slots.put(slot)
                admitted.add(slot)
        save(STORE / 'active-layout.json', {
            'cuda_physical_gpus': gpus, 'cuda_slots_per_model': CUDA_SLOTS,
            'cuda_control_in_flight': CUDA_WORKERS,
            'gemma_physical_per_engine': GEMMA_DEVICES,
            'world_qwen_emulators': sorted(admitted),
            'world_gemma_emulators': sorted(gemma_admitted - admitted),
            'control_png_cache': 'shared byte-identical PNG attachments', 'thinking_budget': THINKING,
        })

    def evaluate(model, gpu, lanes, devices):
        name = model['id']
        folder = STORE / name / 'state.json'
        if folder.exists() and read(folder)['stage'] == 'completed':
            return
        label = gpu
        save(folder, {'stage': 'starting', 'gpu': label})
        for attempt in range(1, 4):
            try:
                with contextlib.ExitStack() as stack:
                    placement = GEMMA_DEVICES if name == GEMMA else (gpu,)
                    checks = [stack.enter_context(inference(model, device, lane, host_cuda_fanout))
                              for lane, device in enumerate(placement)]
                    smoke(model, placement[0], 0)
                    save(folder, {'stage': 'running', 'gpu': label, 'attempt': attempt})
                    with concurrent.futures.ThreadPoolExecutor(max_workers=lanes + 1) as work:
                        workers = 2 if name == GEMMA else max(1, 4 // max(1, len(gpus) - 1))
                        futures = [work.submit(world_group, name, devices, workers, checks[0])]
                        futures.extend(work.submit(control_lane, name, lane, lanes, checks[lane], features, trees)
                                       for lane in range(lanes))
                        for future in concurrent.futures.as_completed(futures):
                            future.result()
            except Exception as error:
                stage = 'paused' if STOP.is_set() else 'retrying' if attempt < 3 else 'failed'
                save(folder, {'stage': stage, 'gpu': label, 'error': str(error), 'attempt': attempt})
                print('THINKING_' + stage.upper(), name, repr(error), flush=True)
                if attempt < 3 and not STOP.wait(5):
                    continue
            else:
                save(folder, {'stage': 'completed', 'gpu': label})
            break

    def lane(gpu):
        if gpu == 7:
            evaluate(models[GEMMA], gpu, len(GEMMA_DEVICES), gemma_slots)
        if gpu not in gpus:
            return
        if initial.get(gpu) and not STOP.is_set():
            evaluate(initial[gpu], gpu, 1, slots)
        while not STOP.is_set():
            try:
                model = compute.get_nowait()
            except queue.Empty:
                break
            evaluate(model, gpu, 1, slots)

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(active)) as pool:
        admit_ready_emulators()
        runs = [pool.submit(lane, gpu) for gpu in active]
        report()
        while not all(run.done() for run in runs):
            time.sleep(15)
            admit_ready_emulators()
            report()
        for run in runs:
            run.result()
    report()
    if any(row['stage'] != 'completed' for row in read(STORE / 'progress.json')['rows']):
        raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('smoke', 'matrix', 'world'))
    parser.add_argument('--cuda-gpus', nargs='+', type=int, choices=sorted(HOST_CUDA_GPUS), default=[6, 7])
    parser.add_argument('--authorize-benchmark-host-cuda', action='store_true')
    parser.add_argument('--model', choices=[m['id'] for m in CONFIG['models']])
    parser.add_argument('--slot', type=int, choices=range(6))
    args = parser.parse_args()
    if len(set(args.cuda_gpus)) != len(args.cuda_gpus):
        parser.error('Duplicate physical CUDA GPUs')
    selected = set(map(int, os.environ['CAUSALITY_GPU_DEVICES'].split(',')))
    if args.command in ('matrix', 'smoke'):
        cuda_devices = HOST_CUDA_GPUS if args.authorize_benchmark_host_cuda else selected
        if not set(args.cuda_gpus) <= cuda_devices or not set(GEMMA_DEVICES) <= selected:
            parser.error('Select authorized CUDA GPUs and the dedicated Vulkan device')
        if args.authorize_benchmark_host_cuda and args.command != 'matrix':
            parser.error('Expanded host CUDA selection applies only to the thinking matrix')
    if args.command == 'world':
        if args.model is None or args.slot is None:
            parser.error('World worker requires the model and emulator slot')
        run_world_worker(args.model, args.slot)
    else:
        link_outputs()
        matrix_client.socket_path = lambda model_id: model_socket(model_id, getattr(ROUTE, 'lane', 0))
        if args.command == 'smoke':
            smoke_only()
        else:
            matrix(args.cuda_gpus, args.authorize_benchmark_host_cuda)
