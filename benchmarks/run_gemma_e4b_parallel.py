"""Run the pinned E4B reference on multiple dedicated GPU containers."""

import argparse
import contextlib
import fcntl
import json
import os
import pathlib
import queue
import shutil
import signal
import socket
import socketserver
import subprocess
import sys
import threading
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
from gpu_policy import apply_gpu_policy, docker_gpu_args, require_gpu_container

GPU = apply_gpu_policy()
import run_gemma_e4b_reference as reference

SCRIPT = pathlib.Path(__file__).resolve()
ROOT = reference.ROOT
OUT = reference.OUT
STORE = reference.STORE
PROTOCOL = reference.PROTOCOL
MODEL = reference.MODEL_ID
SOCKET_NAME = f'matrix-{MODEL}.sock'
WORLD_SLOT = '5'
WORLD_CONTAINER = f'causality-thinking-world-{WORLD_SLOT}'


def backend_protocol(gpu):
    return STORE / f'e4b-g{gpu}'


def runtime(protocol):
    return protocol / 'benchmarks/runtime'


def adapter_socket(protocol):
    return runtime(protocol) / SOCKET_NAME


def prepare_backend(gpu, image):
    protocol = backend_protocol(gpu)
    shutil.copytree(PROTOCOL, protocol, dirs_exist_ok=True, ignore=shutil.ignore_patterns('runtime'))
    (runtime(protocol) / 'litert-nvidia-cache').mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / 'scripts/gpu_policy.py', protocol / 'scripts/gpu_policy.py')
    config_path = protocol / 'config/gui-benchmark-matrix.json'
    config = reference.read(config_path)
    storage = OUT / f'backend-gpu-{gpu}'
    storage.mkdir(exist_ok=True)
    config['storage'] = str(storage)
    reference.write(config_path, config)
    source_path = protocol / 'benchmarks/serve_matrix.py'
    source = source_path.read_text()
    substitutions = {
        "if state['physical_devices']!='7':": f"if state['physical_devices']!='{gpu}':",
        "'physical_gpu':7 if is_gemma else 6": f"'physical_gpu':{gpu} if is_gemma else 6",
    }
    for old, new in substitutions.items():
        if source.count(old) != 1:
            raise RuntimeError(f'Unexpected archived device binding at {source_path}')
        source = source.replace(old, new)
    source_path.write_text(source)
    return {'physical_gpu': gpu, 'runtime_ordinal': 0, 'container': f'causality-e4b-litert-{gpu}',
            'image': image, 'socket': str(adapter_socket(protocol)), 'adapter_sha256': reference.sha(source_path)}


def prepare_world():
    info, = json.loads(subprocess.check_output(['docker', 'inspect', WORLD_CONTAINER]))
    config = info['HostConfig']
    if (info['Config']['Labels'].get('causalityflinger.role') != 'thinking-world'
            or config['Privileged'] or config['DeviceRequests']
            or any(device['PathInContainer'] != '/dev/kvm' for device in config['Devices'])):
        raise RuntimeError(f'Invalid isolated AndroidWorld emulator: {WORLD_CONTAINER}')
    path = PROTOCOL / 'benchmarks/run_world_reference.py'
    source = path.read_text()
    original = "slot not in ('0','1','2','3')"
    if source.count(original) != 1:
        raise RuntimeError('Unexpected archived AndroidWorld slot check')
    path.write_text(source.replace(original, f'slot != {WORLD_SLOT!r}'))
    lock = f'full-world-slot-{WORLD_SLOT}.lock'
    reference.link(runtime(PROTOCOL) / lock, ROOT / 'benchmarks/runtime' / lock)
    return reference.sha(path)


def serve():
    gpu = require_gpu_container()['physical_devices']
    nodes = [path.name for path in pathlib.Path('/dev').glob('nvidia[0-9]*') if path.name[6:].isdigit()]
    if nodes != [f'nvidia{gpu}']:
        raise RuntimeError(f'E4B service requires one physical GPU device, got {nodes}')
    reference.PROTOCOL = backend_protocol(gpu)
    reference.use_archived_modules()
    import reference_control_policy
    from run_control_a11y import augmented_compiler
    import serve_matrix

    screenshot = reference_control_policy.compile_request
    with_tree = augmented_compiler(screenshot)

    def compile_control(request, tokenize):
        compiler = with_tree if 'accessibility_nodes' in request['observation'] else screenshot
        return compiler(request, tokenize)

    reference_control_policy.compile_request = compile_control
    sys.argv = [str(SCRIPT), '--model-id', MODEL]
    serve_matrix.main()


@contextlib.contextmanager
def start_backend(receipt):
    gpu = receipt['physical_gpu']
    name = receipt['container']
    command = ['docker', 'run', '--rm', '--name', name, *docker_gpu_args(str(gpu)),
               '--user', f'{os.getuid()}:{os.getgid()}', '--memory=16g', '--cpus=8',
               '-v', f'{ROOT}:{ROOT}', '-v', f'{STORE}:{STORE}', '-w', str(ROOT),
               '-v', '/etc/vulkan/icd.d/nvidia_icd.json:/etc/vulkan/icd.d/nvidia_icd.json:ro',
               '-v', '/usr/share/glvnd/egl_vendor.d/10_nvidia.json:/usr/share/glvnd/egl_vendor.d/10_nvidia.json:ro',
               '--entrypoint', str(ROOT / 'benchmarks/.venv-litert/bin/python'),
               receipt['image'], '-u', str(SCRIPT), 'serve']
    with (OUT / f'adapter-gpu-{gpu}.log').open('a') as log:
        process = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        try:
            yield process
        finally:
            if process.poll() is None:
                subprocess.run(['docker', 'stop', '--time', '30', name], check=False, timeout=40,
                               stdout=log, stderr=subprocess.STDOUT)
                process.wait(timeout=45)


def await_backends(receipts, processes):
    remaining = list(zip(receipts, processes))
    deadline = time.monotonic() + 600
    while remaining and time.monotonic() < deadline:
        for receipt, process in remaining[:]:
            if process.poll() is not None:
                raise RuntimeError(f"E4B GPU {receipt['physical_gpu']} exited during startup")
            with socket.socket(socket.AF_UNIX) as probe:
                if probe.connect_ex(receipt['socket']) == 0:
                    remaining.remove((receipt, process))
        if remaining:
            time.sleep(0.5)
    if remaining:
        raise RuntimeError(f'E4B adapters failed readiness checks: {remaining}')


@contextlib.contextmanager
def route_requests(receipts):
    control = queue.Queue()
    for receipt in receipts[:-1]:
        control.put(receipt)
    world = receipts[-1]
    path = adapter_socket(PROTOCOL)
    with socket.socket(socket.AF_UNIX) as probe:
        if probe.connect_ex(str(path)) == 0:
            raise RuntimeError(f'Another E4B router owns {path}')
    path.unlink(missing_ok=True)

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            request = self.rfile.readline(8 * 1024 * 1024)
            if not request:
                return
            for_control = json.loads(request).get('purpose') == 'reference_control'
            receipt = control.get(timeout=600) if for_control else world
            try:
                with socket.socket(socket.AF_UNIX) as upstream:
                    upstream.settimeout(600)
                    upstream.connect(receipt['socket'])
                    upstream.sendall(request)
                    with upstream.makefile('rb') as stream:
                        reply = json.loads(stream.readline(16 * 1024 * 1024))
                reply.update(physical_gpu=receipt['physical_gpu'], cuda_runtime_ordinal=0)
                self.wfile.write(json.dumps(reply, ensure_ascii=False).encode() + b'\n')
            finally:
                if for_control:
                    control.put(receipt)

    class Router(socketserver.ThreadingUnixStreamServer):
        daemon_threads = True

    try:
        with Router(str(path), Handler) as router:
            path.chmod(0o600)
            service = threading.Thread(target=router.serve_forever, daemon=True)
            service.start()
            try:
                yield
            finally:
                router.shutdown()
                service.join()
    finally:
        path.unlink(missing_ok=True)


def run_control(with_tree, workers):
    reference.use_archived_modules()
    import run_control_reference

    trees = reference.accessibility_by_screenshot() if with_tree else None
    original = run_control_reference.infer

    def checked(model, observation, goal, *, screenshot, purpose):
        if trees is not None:
            observation = {**observation, 'accessibility_nodes': trees[screenshot]}
        reply = original(model, observation, goal, screenshot=screenshot, purpose=purpose)
        if not reply.get('prompt') or 'raw_response' not in reply:
            raise RuntimeError(f"Missing E4B inference: {reply.get('error')}")
        return reply

    if with_tree:
        run_control_reference.ROOT = PROTOCOL / 'a11y'
    run_control_reference.infer = checked
    sys.argv = [str(SCRIPT), '--model-id', MODEL, '--workers', str(workers)]
    run_control_reference.main()


def launch_worker(stage, arguments, *, emulator=False):
    command = [str(ROOT / 'benchmarks/.venv/bin/python'), '-u', *map(str, arguments)]
    env = {**os.environ, 'CAUSALITY_WORLD_SLOT': WORLD_SLOT}
    env.pop('CAUSALITY_GPU_SCOPE', None)
    env['CAUSALITY_GPU_DEVICES'] = '6,7'
    if emulator:
        command = ['docker', 'exec',
                   '-e', f'CAUSALITY_WORLD_SLOT={WORLD_SLOT}', '-e', 'CAUSALITY_GPU_DEVICES=6,7',
                   '-e', f'PYTHONPATH={ROOT}/benchmarks:{ROOT}/benchmarks/vendor/android_world',
                   '-e', 'TF_CPP_MIN_LOG_LEVEL=2', '-e', 'TF_NUM_INTEROP_THREADS=2',
                   '-e', 'TF_NUM_INTRAOP_THREADS=2', '-w', str(ROOT), WORLD_CONTAINER, *command]
    with (OUT / f'{stage}.log').open('a') as log:
        return subprocess.Popen(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)


def await_workers(jobs, adapters):
    while jobs:
        if any(process.poll() is not None for process in adapters):
            raise RuntimeError('E4B adapter exited. Check the GPU-specific logs.')
        for stage, process in list(jobs.items()):
            code = process.poll()
            if code is None:
                continue
            if code != 0:
                raise RuntimeError(f'{stage} exited with status {code}')
            jobs.pop(stage)
        if jobs:
            time.sleep(1)


def run_queue():
    devices = [int(device) for device in GPU['physical_devices'].split(',')]
    if GPU['container'] or devices != list(range(6)):
        raise RuntimeError('This E4B launch requires the authorized host GPUs 0–5')
    OUT.mkdir(exist_ok=True)

    def update(stage, **fields):
        status = {'stage': stage, 'pid': os.getpid(), 'physical_gpus': devices,
                  'control_gpus': devices[:-1], 'world_gpu': devices[-1], **fields}
        reference.write(OUT / 'queue.json', status)
        print(json.dumps(status), flush=True)

    def stop(*_):
        raise SystemExit(130)

    signal.signal(signal.SIGTERM, stop)
    with (OUT / 'queue.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            update('validating_inputs')
            reference.prepare()
            reference.link(OUT / 'model-cache', STORE / 'model-cache')
            experiment_path = OUT / 'experiment.json'
            experiment = reference.read(experiment_path)
            receipts = [prepare_backend(gpu, experiment['gpu']['image']) for gpu in devices]
            experiment['gpu'] = {'adapters': receipts, 'androidworld': devices[-1],
                                 'androidcontrol': devices[:-1], 'androidworld_slot': int(WORLD_SLOT)}
            experiment['androidworld']['slot_launcher_sha256'] = prepare_world()
            experiment['parallel_launcher_sha256'] = reference.sha(SCRIPT)
            reference.write(experiment_path, experiment)
            update('starting_backends')
            with contextlib.ExitStack() as stack:
                adapters = [stack.enter_context(start_backend(receipt)) for receipt in receipts]
                await_backends(receipts, adapters)
                stack.enter_context(route_requests(receipts))
                archived = PROTOCOL / 'benchmarks'
                update('vision_preflight')
                preflight = launch_worker('vision_preflight', [
                    archived / 'validate_matrix_vision.py', '--model-id', MODEL])
                await_workers({'vision_preflight': preflight}, adapters)
                update('running')
                world = launch_worker('androidworld', [
                    archived / 'run_world_reference.py', '--model-id', MODEL], emulator=True)
                jobs = {'androidworld': world}
                for mode in ('screenshot', 'screenshot_a11y'):
                    stage = f'androidcontrol_{mode}'
                    jobs[stage] = launch_worker(stage, [
                        SCRIPT, 'control', '--mode', mode, '--workers', str(len(devices) - 1)])
                try:
                    await_workers(dict(jobs), adapters)
                finally:
                    for worker in jobs.values():
                        if worker.poll() is None:
                            worker.terminate()
            world = reference.read(OUT / MODEL / 'androidworld/summary.json')
            controls = {key: reference.read(path / MODEL / 'androidcontrol/summary.json')
                        for key, path in [('screenshot', OUT), ('screenshot_a11y', OUT / 'a11y')]}
            reference.write(OUT / 'report.json', {'androidworld': world, 'androidcontrol': controls})
            complete = world['valid_official_trials'] == 116 and all(
                control['status'] == 'completed' for control in controls.values())
            update('completed' if complete else 'incomplete')
        except Exception as error:
            update('failed', error=str(error))
            raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('queue', 'serve', 'control'))
    parser.add_argument('--mode', choices=('screenshot', 'screenshot_a11y'))
    parser.add_argument('--workers', type=int)
    args = parser.parse_args()
    if args.command == 'queue':
        run_queue()
    elif args.command == 'serve':
        serve()
    elif args.mode is not None and args.workers and args.workers > 0:
        run_control(args.mode == 'screenshot_a11y', args.workers)
    else:
        parser.error('control requires --mode and a positive --workers')
