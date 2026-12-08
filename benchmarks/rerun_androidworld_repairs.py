"""Run audited AndroidWorld repairs on isolated emulator slots and GPUs 6/7."""

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
import fcntl
import os
import pathlib
import subprocess
import sys
import time

from repair_androidworld import ARTIFACTS, CURRENT, OUT, REFERENCE, ROOT, read, save
from gpu_policy import apply_gpu_policy

apply_gpu_policy()

from control_a11y_data import BASELINE, CONFIG

SCRIPT = pathlib.Path(__file__).resolve()
LANE = os.environ.get('CAUSALITY_REPAIR_LANE', 'primary')
if LANE not in ('primary', 'reset'):
    raise ValueError('Unknown AndroidWorld repair lane')
SOCKETS = BASELINE.parent / ('cf-ar26' if LANE == 'primary' else 'cf-ar26r')
PORT = 18876 if LANE == 'primary' else 18877
SLOTS = (4, 5) if LANE == 'primary' else (6, 7)
GPU = 7 if LANE == 'primary' else 6
LEGACY = 'full-matrix-v2-20261202'


def common_dir(run):
    return ARTIFACTS / (REFERENCE if run in CURRENT else run) / 'common'


def condition_settings(run, condition):
    frames = int(condition.split('/')[0].split('-')[-1]) if '/' in condition else 1
    return frames, run.startswith('thinking-on')


def model_config(model):
    if model.endswith('-bf16'):
        from run_qwen_bf16 import MODELS, launch_receipt

        config = MODELS[model]
        return config, launch_receipt(config)
    match = next((entry for entry in CONFIG['models'] if entry['id'] == model), None)
    if match is None:
        legacy = ARTIFACTS / LEGACY
        config = read(legacy / 'evaluation-config.json')
        match = next((entry for entry in config['models'] if entry['id'] == model), None)
        if match is None or match.get('vision'):
            raise ValueError(f'No compatible pinned backend for {model}')
        launch = None if match['backend'] == 'litert-vulkan' else read(legacy / model / 'cuda-launch.json')
        return {**match, 'text_only': True, 'auxiliary_files': [], 'generation': config['generation']}, launch
    launch = None if match['backend'] == 'litert-vulkan' else read(BASELINE / model / 'cuda-launch.json')
    return match, launch


def backend_socket(model):
    return SOCKETS / f'{model}-0.sock'


def serve(model, gpu, frames, thinking):
    import context_history
    import serve_thinking_matrix as service

    model_entry, _ = model_config(model)
    service.STORE = OUT / 'runtime' / LANE
    service.SOCKETS = SOCKETS
    context_history.OUT = service.STORE
    context_history.SOCKETS = SOCKETS
    context_history.CAPS = (1, 4)
    uuid = None if model_entry['backend'] == 'litert-vulkan' else service.bound_cuda_uuid(gpu)
    visual_context = not thinking and not model_entry.get('text_only')
    service.serve(model_entry, gpu, 0, None if uuid is None else PORT, uuid,
                  context_history=visual_context, single_screen_baseline=frames == 1 and visual_context)


@contextmanager
def process(command, env, log):
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open('ab') as stream:
        child = subprocess.Popen(command, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT)
        try:
            yield child
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


def wait_ready(child, predicate, description):
    for _ in range(180):
        if child.poll() is not None:
            raise RuntimeError(f'{description} exited with code {child.returncode}')
        if predicate():
            return
        time.sleep(1)
    raise RuntimeError(f'{description} did not become ready')


@contextmanager
def backend(model, frames, thinking):
    from run_thinking_matrix import ensure_gemma_container, verify_weights
    from serve_thinking_matrix import bound_cuda_uuid
    from serve_matrix import http

    entry, launch = model_config(model)
    gpu = GPU
    env = dict(os.environ, CAUSALITY_GPU_DEVICES=str(gpu), PYTHONPATH=f'{ROOT}/scripts:{ROOT}/benchmarks')
    logs = OUT / 'runtime' / LANE / model
    command = [str(SCRIPT), 'serve', '--model', model, '--gpu', str(gpu), '--frames', str(frames)]
    if thinking:
        command.append('--thinking')
    if backend_socket(model).exists():
        import socket

        with socket.socket(socket.AF_UNIX) as probe:
            if probe.connect_ex(str(backend_socket(model))) == 0:
                raise RuntimeError('Repair backend socket already in use')
        backend_socket(model).unlink()
    with ExitStack() as stack:
        if launch is None:
            container = ensure_gemma_container(gpu)
            adapter = ['docker', 'exec', '--user', f'{os.getuid()}:{os.getgid()}',
                       '-e', f'CAUSALITY_GPU_DEVICES={gpu}', '-e', f'PYTHONPATH={env["PYTHONPATH"]}',
                       '-e', f'CAUSALITY_REPAIR_LANE={LANE}',
                       '-e', '__EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/10_nvidia.json',
                       '-w', str(ROOT), container, str(ROOT / 'benchmarks/.venv-litert/bin/python'), '-u', *command]
        else:
            cuda = list(launch['command'])
            for flag, value in {'--port': PORT, '--parallel': len(SLOTS),
                                '--ctx-size': len(SLOTS)*entry.get('generation', CONFIG['generation'])['context_tokens']}.items():
                cuda[cuda.index(flag) + 1] = str(value)
            verify_weights(entry, cuda)
            cuda += ['--cache-ram', '0', '--reasoning', 'on' if thinking else 'off']
            if thinking:
                cuda += ['--reasoning-format', 'deepseek', '--reasoning-budget', '256']
            uuid = bound_cuda_uuid(gpu)
            server = stack.enter_context(process(cuda, dict(env, CUDA_VISIBLE_DEVICES=uuid,
                                                           NVIDIA_VISIBLE_DEVICES=uuid), logs / 'cuda.log'))
            save(logs / 'binding.json', {'physical_gpu': gpu, 'cuda_runtime_ordinal': 0, 'gpu_uuid': uuid,
                                        'frames': frames, 'thinking': thinking})

            def healthy():
                try:
                    return http(f'http://127.0.0.1:{PORT}/health').get('status') == 'ok'
                except OSError:
                    return False

            wait_ready(server, healthy, 'CUDA repair backend')
            adapter = [sys.executable, '-u', *command]
        child = stack.enter_context(process(adapter, env, logs / 'adapter.log'))
        try:
            wait_ready(child, backend_socket(model).is_socket, 'Repair inference adapter')
            yield
        finally:
            if launch is None and child.poll() is None:
                from run_thinking_matrix import stop_container_worker

                stop_container_worker(container, ' '.join(command))


def worker(run, condition, slot, tasks):
    import context_history
    import matrix_client
    import run_world_full
    from world_thinking_worker import run as evaluate

    model = condition.split('/')[-1]
    entry, _ = model_config(model)
    frames, thinking = condition_settings(run, condition)
    store = OUT / 'reruns' / run / pathlib.Path(condition).parent

    if entry.get('text_only'):
        matrix_client.socket_path = backend_socket

        def predict(model_id, observation, goal, previous, apps, feedback, *, screenshot):
            return matrix_client.infer(model_id, observation, goal, previous, apps, feedback)

        run_world_full.infer = predict
    elif thinking:
        matrix_client.socket_path = backend_socket
    else:
        context_history.CAPS = (1, 4)

        def predict(name, observation, goal, previous, apps, feedback, *, screenshot):
            turns, prior = (previous, ()) if frames == 1 else context_history.world_context(screenshot, frames)
            return context_history.infer(name, observation, goal, backend_socket(name), screenshot,
                                         prior=prior, history=turns, apps=apps, feedback=feedback)

        run_world_full.infer = predict

    evaluate(model, slot, store, selected_tasks=tasks, common=common_dir(run), answer_terminal=True,
             require_image=not entry.get('text_only', False))


def worker_command(run, condition, slot, tasks):
    from run_thinking_matrix import emulator_container

    env = ['-e', f'CAUSALITY_WORLD_SLOT={slot}', '-e', 'CAUSALITY_GPU_DEVICES=6,7',
           '-e', f'CAUSALITY_REPAIR_LANE={LANE}',
           '-e', f'PATH={ROOT}/benchmarks/.venv/bin:/opt/android-sdk/platform-tools:/usr/bin:/bin',
           '-e', f'PYTHONPATH={ROOT}/scripts:{ROOT}/benchmarks:{ROOT}/benchmarks/vendor/android_world',
           '-e', 'TF_NUM_INTEROP_THREADS=2', '-e', 'TF_NUM_INTRAOP_THREADS=2']
    if slot >= 6:
        import json

        item = next(row for row in read(OUT / 'reset-emulators.json')['instances'] if row['id'] == slot)
        container = item['container']
        info = json.loads(subprocess.check_output(['docker', 'inspect', container], text=True))[0]
        if (info['Config']['Labels'].get('causalityflinger.world_slot') != str(slot)
                or info['HostConfig'].get('DeviceRequests')
                or any('nvidia' in device['PathInContainer'] for device in info['HostConfig']['Devices'])):
            raise RuntimeError(f'Unverified repair emulator {slot}')
    else:
        container = emulator_container(slot)
    return ['docker', 'exec', *env, '-w', str(ROOT), container, 'python', '-u', str(SCRIPT),
            'worker', '--slot', str(slot), '--run', run, '--condition', condition, '--tasks', *tasks]


def run_group(run, condition, tasks):
    model = condition.split('/')[-1]
    frames, thinking = condition_settings(run, condition)
    with backend(model, frames, thinking):
        def run_slot(slot, selected):
            if not selected:
                return
            command = worker_command(run, condition, slot, selected)
            log = OUT / 'reruns' / run / condition / f'slot-{slot}.log'
            with process(command, os.environ, log) as child:
                if child.wait() != 0:
                    raise RuntimeError(f'Repair worker failed: {log}')

        active_slots = SLOTS[:len(tasks)]
        with ThreadPoolExecutor(max_workers=len(active_slots)) as pool:
            jobs = [pool.submit(run_slot, slot, tasks) for slot in active_slots]
            for job in jobs:
                job.result()


def queue(wait):
    OUT.mkdir(parents=True, exist_ok=True)
    SOCKETS.mkdir(exist_ok=True)
    lock_path = 'queue.lock' if LANE == 'primary' else 'reset-queue.lock'
    status_path = OUT / ('queue.json' if LANE == 'primary' else 'reset-queue.json')
    with (OUT / lock_path).open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        targets = defaultdict(list)
        for row in read(OUT / 'audit.json')['pending_replays']:
            reset_error = 'Could not get a11y tree.' in row['tree_errors'] and not row['model_calls']
            if reset_error != (LANE == 'reset'):
                continue
            targets[row['run'], row['condition']].append(row['task'])
        status = []
        for (run, condition), cases in targets.items():
            status.append({'run': run, 'condition': condition, 'tasks': cases, 'state': 'queued'})
        for entry in status:
            entry['state'] = 'running'
            save(status_path, status)
            run, condition = entry['run'], entry['condition']
            path = OUT / 'reruns' / run / condition / 'androidworld'
            for attempt in range(2):
                pending = [name for name in entry['tasks'] if not (path / name / 'result.json').is_file()]
                if not pending:
                    break
                try:
                    print('REPAIR_GROUP', run, condition, pending, flush=True)
                    run_group(run, condition, pending)
                except (OSError, ValueError, RuntimeError, StopIteration) as error:
                    print('REPAIR_GROUP_ERROR', repr(error), flush=True)
                    entry['error'] = str(error)
            entry['pending'] = [name for name in entry['tasks'] if not (path / name / 'result.json').is_file()]
            entry['state'] = 'incomplete' if entry['pending'] else 'completed'
            save(status_path, status)
        env = dict(os.environ, PYTHONPATH=f'{ROOT}/benchmarks/vendor/android_world:{ROOT}/scripts:{ROOT}/benchmarks')
        subprocess.run([sys.executable, str(SCRIPT.with_name('repair_androidworld.py'))], cwd=ROOT, env=env, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('queue', 'worker', 'serve'))
    parser.add_argument('--run')
    parser.add_argument('--condition')
    parser.add_argument('--slot', type=int)
    parser.add_argument('--model')
    parser.add_argument('--gpu', type=int, choices=(6, 7))
    parser.add_argument('--frames', type=int, choices=(1, 4))
    parser.add_argument('--thinking', action='store_true')
    parser.add_argument('--wait', action='store_true')
    parser.add_argument('--tasks', nargs='+')
    args = parser.parse_args()
    if args.mode == 'queue':
        queue(args.wait)
    elif args.mode == 'worker':
        worker(args.run, args.condition, args.slot, args.tasks)
    else:
        serve(args.model, args.gpu, args.frames, args.thinking)


if __name__ == '__main__':
    main()
