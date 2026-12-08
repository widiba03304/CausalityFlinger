"""Queue Gemma 4 E4B on the archived E2B reference protocol."""

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import pathlib
import shutil
import signal
import socket
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from gpu_policy import apply_gpu_policy, docker_gpu_args, require_gpu_container

GPU = apply_gpu_policy()
STORE = pathlib.Path('/var/tmp/causalityflinger-benchmarks-1024')
BASELINE = STORE / 'reference-protocol-20261203'
TREE_BASELINE = STORE / 'androidcontrol-a11y-20261204'
FROZEN = BASELINE / 'provenance'
OUT = STORE / 'gemma-e4b-reference-20261206'
PROTOCOL = STORE / 'cf-e4b26'
MODEL_ID = 'gemma-4-e4b-vision'
MODEL = {
    'id': MODEL_ID,
    'family': 'Gemma4',
    'size_class': 'E4B',
    'repository': 'litert-community/gemma-4-E4B-it-litert-lm',
    'revision': '9695417f248178c63a9f318c6e0c56cb917cb837',
    'filename': 'gemma-4-E4B-it.litertlm',
    'bytes': 3654467584,
    'sha256': 'f335f2bfd1b758dc6476db16c0f41854bd6237e2658d604cbe566bcefd00a7bc',
    'backend': 'litert-vulkan',
    'vision': True,
    'vision_encoder_backend': 'gpu',
    'quantization': 'published LiteRT mixed quantization; unchanged artifact',
    'existing_path': str(ROOT / 'downloads/models/gemma-4-E4B-it.litertlm'),
}
REPAIR = ROOT / 'artifacts/androidworld-accessibility-and-answer-repair'
DEPENDENCIES = (STORE / 'thinking-on-20261206/matrix.lock',
                REPAIR / 'queue.lock', REPAIR / 'reset-queue.lock')
CONTAINER = 'causality-e4b-litert-7'
SCRIPT = pathlib.Path(__file__).resolve()


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix('.part')
    part.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
    part.replace(path)


def sha(path):
    with path.open('rb') as stream:
        value = hashlib.sha256()
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            value.update(block)
        return value.hexdigest()


def link(path, target):
    if path.is_symlink() and path.resolve() == target.resolve():
        return
    path.symlink_to(target)


def verified_inputs():
    pinned = read(BASELINE / 'frozen-sources.json')
    for name, expected in pinned.items():
        if sha(FROZEN / name) != expected:
            raise RuntimeError(f'Archived E2B source differs from its receipt: {name}')
    baseline = read(BASELINE / 'gemma-4-e2b-vision/inference-server.json')
    common = BASELINE / 'common'
    tree = read(TREE_BASELINE / 'dataset.json')
    if (tree['episodes'], tree['steps_per_level'], tree['pixel_matches']) != (1543, 8444, 8444):
        raise RuntimeError('Incomplete AndroidControl dataset')
    for name in ('features', 'labels'):
        if sha(common / f'reference-{name}.jsonl') != tree[f'reference_{name}_sha256']:
            raise RuntimeError('Reference AndroidControl dataset changed')
    if sha(TREE_BASELINE / 'accessibility.jsonl') != tree['tree_sha256']:
        raise RuntimeError('Reference accessibility dataset changed')
    task_params = read(common / 'androidworld-selection.json')
    if (task_params['seed'] != 30 or len(task_params['tasks']) != 116
            or sha(common / 'androidworld-params.pkl') != task_params['native_params_sha256']):
        raise RuntimeError('Reference AndroidWorld parameters changed')
    weights = pathlib.Path(MODEL['existing_path'])
    if weights.stat().st_size != MODEL['bytes'] or sha(weights) != MODEL['sha256']:
        raise RuntimeError('E4B weights failed verification')
    return pinned, baseline, tree, task_params


def prepare():
    pinned, baseline, tree, tasks = verified_inputs()
    image = subprocess.check_output(
        ['docker', 'inspect', '--format', '{{.Image}}', 'causality-matrix-litert-7'],
        text=True).strip()
    shutil.copytree(FROZEN, PROTOCOL, dirs_exist_ok=True)
    for name in ('run_gemma_benchmarks.py', 'gemma_policy.py', 'run_control_a11y.py', 'control_a11y_data.py'):
        shutil.copyfile(ROOT / 'benchmarks' / name, PROTOCOL / 'benchmarks' / name)
    # The archived backend expects a verified receipt next to the shared model cache.
    write(STORE / 'model-cache' / (MODEL_ID + '.verified.json'), MODEL)
    for filename in ('gui-benchmark-matrix.json', 'gui-benchmark-standard.json'):
        config = read(FROZEN / 'config' / filename)
        config.update(storage=str(OUT), models=[MODEL], generation=baseline['generation'])
        write(PROTOCOL / 'config' / filename, config)
        if filename == 'gui-benchmark-standard.json':
            write(PROTOCOL / 'a11y/config' / filename, {**config, 'storage': str(OUT / 'a11y')})
    for base in (OUT, OUT / 'a11y'):
        (base / MODEL_ID).mkdir(parents=True, exist_ok=True)
        link(base / 'common', BASELINE / 'common')
    link(OUT / 'androidcontrol', STORE / 'androidcontrol')
    runtime = PROTOCOL / 'benchmarks/runtime'
    (runtime / 'litert-nvidia-cache').mkdir(parents=True, exist_ok=True)
    link(runtime / 'full-world-slot-3.lock', ROOT / 'benchmarks/runtime/full-world-slot-3.lock')
    if len(os.fsencode(runtime / ('matrix-' + MODEL_ID + '.sock'))) > 107:
        raise RuntimeError('Adapter socket path is too long')
    write(OUT / 'experiment.json', {
        'model': MODEL, 'comparison': str(BASELINE / 'gemma-4-e2b-vision'),
        'generation': baseline['generation'], 'screenshots_per_request': 1,
        'androidworld': {'tasks': 116, 'seed': 30, 'candidate_input': 'screenshot+accessibility',
                         'params_sha256': tasks['native_params_sha256']},
        'androidcontrol': {'episodes': 1543, 'steps_per_level': 8444, 'levels': ['high', 'low'],
                           'inputs': ['screenshot', 'screenshot+accessibility'], 'dataset': tree},
        'archived_source_sha256': pinned,
        'accessibility_extension_sha256': sha(PROTOCOL / 'benchmarks/run_control_a11y.py'),
        'launcher_sha256': sha(SCRIPT),
        'gpu': {'physical': 7, 'runtime_ordinal': 0, 'container': CONTAINER, 'image': image},
    })


def use_archived_modules():
    sys.path.insert(0, str(PROTOCOL / 'benchmarks'))


def serve():
    if require_gpu_container()['physical_devices'] != '7':
        raise RuntimeError('E4B requires an isolated physical GPU 7 container')
    use_archived_modules()
    import reference_control_policy
    from run_control_a11y import augmented_compiler
    import serve_matrix

    base_compile = reference_control_policy.compile_request
    with_tree = augmented_compiler(base_compile)

    def compile_control(request, tokenize):
        compiler = with_tree if 'accessibility_nodes' in request['observation'] else base_compile
        return compiler(request, tokenize)

    reference_control_policy.compile_request = compile_control
    sys.argv = [str(SCRIPT), '--model-id', MODEL_ID]
    serve_matrix.main()


def accessibility_by_screenshot():
    from control_a11y_data import key, pairs

    with (TREE_BASELINE / 'accessibility.jsonl').open() as stream:
        trees = {key(row): row['nodes'] for row in map(json.loads, stream)}
    by_path = {feature['screenshot']: trees[key(feature)] for feature, _ in pairs()}
    if len(by_path) != 8444 or len(trees) != 8444:
        raise RuntimeError('Incomplete screenshot to accessibility join')
    return by_path


def control_tree():
    use_archived_modules()
    import run_control_reference

    by_path = accessibility_by_screenshot()
    infer = run_control_reference.infer

    def infer_with_tree(model, observation, goal, *, screenshot, purpose):
        reply = infer(model, {**observation, 'accessibility_nodes': by_path[screenshot]},
                      goal, screenshot=screenshot, purpose=purpose)
        if not reply.get('prompt') or 'raw_response' not in reply:
            raise RuntimeError(f"Missing reference tree inference: {reply.get('error')}")
        return reply

    run_control_reference.ROOT = PROTOCOL / 'a11y'
    run_control_reference.infer = infer_with_tree
    sys.argv = [str(SCRIPT), '--model-id', MODEL_ID, '--workers', '1']
    run_control_reference.main()


def gpu_idle():
    from xml.etree import ElementTree

    gpu = ElementTree.fromstring(subprocess.check_output(['nvidia-smi', '-i', '7', '-q', '-x']))
    utilization = gpu.findtext('./gpu/utilization/gpu_util', '100 %')
    free_mib = gpu.findtext('./gpu/fb_memory_usage/free', '0 MiB')
    if utilization != '0 %' or int(free_mib.split()[0]) < 16 * 1024:
        return False
    # The completed December 2 run retains an idle 1 GiB context on GPU 7.
    legacy = 'artifacts/gemma-world-v3-final-20261202'
    for process in gpu.findall('./gpu/processes/process_info'):
        try:
            args = pathlib.Path('/proc', process.findtext('pid', ''), 'cmdline').read_bytes().split(b'\0')
        except FileNotFoundError:
            continue
        except PermissionError:
            return False
        if args[1:] != [b'-u', b'benchmarks/serve_gemma_nvidia.py', b'--output', legacy.encode(), b'']:
            return False
        if read(ROOT / legacy / 'execution-status.json')['runner_wrapper_exit_code'] != 0:
            return False
    return True


@contextlib.contextmanager
def queued_resources():
    while True:
        with contextlib.ExitStack() as stack:
            try:
                for path in DEPENDENCIES:
                    handle = stack.enter_context(path.open())
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                pass
            else:
                if gpu_idle():
                    yield
                    return
        time.sleep(30)


def update(stage, **detail):
    write(OUT / 'queue.json', {'stage': stage, 'pid': os.getpid(), 'physical_gpu': 7,
                              'waits_for': list(map(str, DEPENDENCIES)), **detail})
    print(stage, detail, flush=True)


def run_worker(stage, args):
    update(stage)
    env = {**os.environ, 'CAUSALITY_WORLD_SLOT': '3'}
    with (OUT / f'{stage}.log').open('a') as log:
        subprocess.run([sys.executable, str(ROOT / 'scripts/gui-benchmarks.py'), 'exec', '--',
                        'python', '-u', *map(str, args)], cwd=ROOT, env=env,
                       stdout=log, stderr=subprocess.STDOUT, check=True)


def evaluate():
    image = read(OUT / 'experiment.json')['gpu']['image']
    container = ['docker', 'run', '--rm', '--name', CONTAINER, *docker_gpu_args('7'),
                 '--user', f'{os.getuid()}:{os.getgid()}', '--memory=16g', '--cpus=8',
                 '-v', f'{ROOT}:{ROOT}', '-v', f'{STORE}:{STORE}', '-w', str(ROOT),
                 '-v', '/etc/vulkan/icd.d/nvidia_icd.json:/etc/vulkan/icd.d/nvidia_icd.json:ro',
                 '-v', '/usr/share/glvnd/egl_vendor.d/10_nvidia.json:/usr/share/glvnd/egl_vendor.d/10_nvidia.json:ro',
                 '--entrypoint', str(ROOT / 'benchmarks/.venv-litert/bin/python'),
                 image, '-u', str(SCRIPT), 'serve']
    socket_path = PROTOCOL / 'benchmarks/runtime' / ('matrix-' + MODEL_ID + '.sock')
    socket_path.unlink(missing_ok=True)
    update('starting_backend', image=image)
    with (OUT / 'adapter.log').open('a') as log:
        backend = subprocess.Popen(container, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(300):
                if backend.poll() is not None:
                    raise RuntimeError('E4B adapter exited during startup')
                with socket.socket(socket.AF_UNIX) as probe:
                    if socket_path.exists() and probe.connect_ex(str(socket_path)) == 0:
                        break
                time.sleep(1)
            else:
                raise RuntimeError('E4B adapter readiness timeout')
            archived = PROTOCOL / 'benchmarks'
            run_worker('vision_preflight', [archived / 'validate_matrix_vision.py', '--model-id', MODEL_ID])
            run_worker('androidworld', [archived / 'run_world_reference.py', '--model-id', MODEL_ID])
            run_worker('androidcontrol_screenshot', [
                archived / 'run_control_reference.py', '--model-id', MODEL_ID, '--workers', '1'])
            run_worker('androidcontrol_screenshot_a11y', [SCRIPT, 'control-tree'])
        finally:
            if backend.poll() is None:
                subprocess.run(['docker', 'stop', '--time', '30', CONTAINER], check=False, timeout=40)
                backend.wait(timeout=45)
    world = read(OUT / MODEL_ID / 'androidworld/summary.json')
    controls = {key: read(path / MODEL_ID / 'androidcontrol/summary.json')
                for key, path in [('screenshot', OUT), ('screenshot_a11y', OUT / 'a11y')]}
    complete = world['valid_official_trials'] == 116 and all(
        value['status'] == 'completed' for value in controls.values())
    write(OUT / 'report.json', {'androidworld': world, 'androidcontrol': controls})
    update('completed' if complete else 'incomplete')


def queue():
    if GPU['container'] or GPU['physical_devices'] != '7':
        raise RuntimeError('Run the host queue with CAUSALITY_GPU_DEVICES=7')
    OUT.mkdir(exist_ok=True)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(130))
    with (OUT / 'queue.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        update('validating_inputs')
        try:
            prepare()
            update('queued')
            with queued_resources():
                evaluate()
        except Exception as error:
            update('failed', error=str(error))
            raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('queue', 'serve', 'control-tree'))
    {'queue': queue, 'serve': serve, 'control-tree': control_tree}[parser.parse_args().command]()
