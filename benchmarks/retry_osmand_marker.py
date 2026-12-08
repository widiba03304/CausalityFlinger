"""Retry the failed reference OsmAndMarker episode on an idle emulator."""

import argparse
import copy
import datetime
import fcntl
import hashlib
import json
import os
import pathlib
import pickle
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from gpu_policy import apply_gpu_policy

apply_gpu_policy()

from world_parallel import save

MODEL = 'qwen3.5-4b-q4_k_m'
TASK = 'OsmAndMarker'
SLOT = '3'
CONFIG = json.loads((ROOT / 'config/gui-benchmark-standard.json').read_text())
BASE = pathlib.Path(CONFIG['storage'])
MODEL_DIR = BASE / MODEL
WORLD = MODEL_DIR / 'androidworld'
AUDIT = BASE / 'osmand-marker-recovery'
RUNTIME = BASE.parent / 'cf-om-1024'
SOCKET = RUNTIME / 'adapter.sock'
PORT = '18617'
URL = 'http://127.0.0.1:' + PORT
ADB = ('/opt/android-sdk/platform-tools/adb', '-s', 'emulator-5554')
MARKER_DB = '/data/data/net.osmand/databases/map_markers_db'
SCRIPT = pathlib.Path(__file__).resolve()


def read(path):
    return json.loads(path.read_text())


def digest(path):
    with path.open('rb') as stream:
        sha = hashlib.sha256()
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            sha.update(block)
        return sha.hexdigest()


def inventory(paths):
    return {str(p.relative_to(MODEL_DIR)): digest(p) for path in paths for p in path.rglob('*') if p.is_file()}


def check_original():
    prior = read(WORLD / TASK / 'official-metadata.json')
    exc = prior.get('exception_info') or ''
    if (prior.get('is_successful') is not None or 'initialize_task' not in exc
            or not exc.rstrip().endswith('sqlite3.OperationalError: no such table: map_markers')):
        raise RuntimeError('Only the known failed initialization can be retried')
    current = read(WORLD / 'summary.json')
    control = read(MODEL_DIR / 'androidcontrol/summary.json')
    if current['valid_official_trials'] != 115 or current['evaluator_errors'] != 1 or control['status'] != 'completed':
        raise RuntimeError('Unexpected reference coverage')
    return current


def marker_table_on_disk():
    # The evaluator pulls the main DB file by itself. Inspect a copy the same way.
    with tempfile.TemporaryDirectory() as temp:
        db = pathlib.Path(temp) / 'marker.db'
        pull = subprocess.run([*ADB, 'pull', MARKER_DB, str(db)], capture_output=True, timeout=8)
        if pull.returncode or not db.is_file():
            return False
        try:
            with sqlite3.connect(db.as_uri() + '?mode=ro', uri=True) as conn:
                return conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='map_markers'"
                ).fetchone() is not None
        except sqlite3.DatabaseError:
            return False


def ensure_marker_db():
    if marker_table_on_disk():
        return False
    # The official snapshot predates the app's lazy creation of this DB.
    # Start the app and wait for its own schema, with no fabricated tables or rows.
    subprocess.run([*ADB, 'shell', 'am', 'start', '-W', '-n', 'net.osmand/.plus.activities.MapActivity'],
                   check=True, timeout=35, stdout=subprocess.DEVNULL)
    deadline = time.monotonic() + 50
    while time.monotonic() < deadline:
        if marker_table_on_disk():
            return True
        time.sleep(1)
    raise RuntimeError('OsmAnd did not create its marker table after startup')


def worker(out):
    import matrix_client
    from absl import flags, logging
    from android_world import checkpointer, registry, suite_utils
    from android_world.agents import base_agent
    from android_world.env import env_launcher
    from androidworld_runtime import FreshObserver, app_catalog
    from recover_world_transport import ensure_reference_network
    from run_world_full import NativeActor
    from run_world_reference import aggregate, clean

    if os.environ.get('CAUSALITY_WORLD_SLOT') != SLOT:
        raise RuntimeError('Expected the isolated idle emulator slot')
    with (ROOT / f'benchmarks/runtime/full-world-slot-{SLOT}.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check_original()
        manifest = read(BASE / 'common/androidworld-selection.json')
        payload = (BASE / 'common/androidworld-params.pkl').read_bytes()
        if hashlib.sha256(payload).hexdigest() != manifest['native_params_sha256']:
            raise RuntimeError('Official parameters changed')
        params = pickle.loads(payload)
        if not flags.FLAGS.is_parsed():
            flags.FLAGS(['osmand_marker_retry'])
        logging.set_verbosity(logging.WARNING)
        matrix_client.socket_path = lambda model_id: SOCKET if model_id == MODEL else None
        ensure_reference_network()
        env = env_launcher.load_and_setup_env(adb_path=ADB[0], emulator_setup=False)
        try:
            tasks = registry.TaskRegistry().get_registry(registry.TaskRegistry.ANDROID_WORLD_FAMILY)
            task = tasks[TASK](copy.deepcopy(params[TASK]))
            task.set_device_time(env)
            before_init = ensure_marker_db()
            original_initialize_apps = task._initialize_apps
            fixture = {'recreated_before_first_cleanup': before_init, 'snapshot_restores': []}

            def prepare_after_restore(env):
                phase = 'teardown' if task.initialized else 'initialization'
                original_initialize_apps(env)
                missing = not marker_table_on_disk()
                recreated = ensure_marker_db()
                fixture['snapshot_restores'].append({'phase': phase, 'missing': missing, 'recreated': recreated})
                save(out / 'fixture.json', fixture)

            task._initialize_apps = prepare_after_restore
            actor = NativeActor(env, MODEL, out / 'attempt', app_catalog(env))

            class Agent(base_agent.EnvironmentInteractingAgent):
                def reset(self, go_home=False):
                    super().reset(go_home=go_home)
                    # Upstream reset can reconnect and replace the gRPC
                    # servicer. Bind to the active one before the first step.
                    actor.observer = FreshObserver(env)

                def step(self, goal):
                    done, row = actor.step(goal)
                    return base_agent.AgentInteractionResult(done=done, data={'control_status': row['control_status']})

            suite = suite_utils.Suite({TASK: [task]})
            suite.suite_family = registry.TaskRegistry.ANDROID_WORLD_FAMILY
            checkpoint = checkpointer.IncrementalCheckpointer(str(out / 'checkpoint'))
            rows = suite_utils.run(suite, Agent(env, MODEL, transition_pause=None),
                                   checkpointer=checkpoint, process_episodes_fn=lambda *a, **k: None)
            if len(rows) != 1 or rows[0].get('exception_info') or rows[0].get('is_successful') is None:
                save(out / 'attempt-error.json', clean(rows))
                raise RuntimeError('Single official retry did not reach valid scoring')
            responses = (read(path).get('reply', {}) for path in (out / 'attempt').glob('[0-9][0-9][0-9].json'))
            if not any(reply.get('image_input', {}).get('count') == 1 for reply in responses):
                save(out / 'attempt-error.json', {'reason': 'No model call with a fresh observation'})
                raise RuntimeError('No model inference; refusing to commit the episode')
            metadata = {**clean(rows[0]), 'emulator_slot': int(SLOT)}
            save(out / 'attempt/official-metadata.json', metadata)
            save(out / 'attempt/result.json', {
                'task': TASK, 'status': 'completed', 'official_agent_success': metadata['is_successful'],
                'steps': metadata['episode_length'], 'emulator_slot': int(SLOT),
                'official_metadata_file': 'official-metadata.json',
            })
        finally:
            env.close()

        # Commit only the retried task after native scoring. Keep the source
        # exception and its native checkpoint for provenance.
        with (WORLD / 'task-locks' / f'{TASK}.lock').open('a') as task_lock:
            fcntl.flock(task_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            check_original()
            previous = out / 'original'
            previous.mkdir()
            for source in (WORLD / 'summary.json', WORLD / 'official-per-task.json', MODEL_DIR / 'state.json'):
                shutil.copyfile(source, previous / source.name)
            (WORLD / TASK).rename(previous / TASK)
            (WORLD / 'official-checkpoints' / TASK).rename(previous / 'checkpoint')
            (out / 'attempt').rename(WORLD / TASK)
            (out / 'checkpoint').rename(WORLD / 'official-checkpoints' / TASK)
            aggregate(WORLD, list(params))
            summary = read(WORLD / 'summary.json')
            if summary['valid_official_trials'] != 116 or summary['evaluator_errors']:
                raise RuntimeError('Full AndroidWorld coverage did not validate')
            save(MODEL_DIR / 'state.json', {
                'model_id': MODEL, 'stage': 'completed', 'completed': True,
                'single_task_recovery': str(out.relative_to(BASE)),
            })
            save(out / 'outcome.json', {
                'task': TASK, 'official_agent_success': metadata['is_successful'],
                'steps': metadata['episode_length'], 'world_valid': 116, 'world_errors': 0,
                'world_success_sum': summary['official_success_sum'],
                'world_success_rate': summary['official_success_rate'],
            })


def serve():
    import serve_matrix

    serve_matrix.ROOT = RUNTIME
    serve_matrix.socket_path = lambda model: SOCKET if model == MODEL else None
    sys.argv = [str(SCRIPT), '--model-id', MODEL, '--http-url', URL]
    serve_matrix.main()


def run():
    from serve_matrix import http

    AUDIT.mkdir(exist_ok=True)
    with (AUDIT / 'recovery.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        current = check_original()
        out = AUDIT / datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        out.mkdir()
        frozen = read(BASE / 'frozen-sources.json')
        if any(digest(ROOT / name) != sha for name, sha in frozen.items()):
            raise RuntimeError('Frozen benchmark source changed')
        config = copy.deepcopy(CONFIG)
        # The shared weight cache must remain at the parent used by the stock
        # adapter, so the isolated backend state is a separate sibling.
        config['storage'] = str(BASE.parent / 'osmand-marker-retry-inference')
        inference = pathlib.Path(config['storage'])
        inference.mkdir(exist_ok=True)
        save(RUNTIME / 'config/gui-benchmark-matrix.json', config)
        for name in ('serve_matrix.py', 'matrix_policy.py', 'matrix_images.py'):
            target = RUNTIME / 'benchmarks' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                target.symlink_to(ROOT / 'benchmarks' / name)
        os.environ['CAUSALITY_GPU_DEVICES'] = '6'
        gpu = apply_gpu_policy()
        launch = read(MODEL_DIR / 'cuda-launch.json')
        command = launch['command'].copy()
        if launch['physical_gpu'] != 6 or command[command.index('--alias') + 1] != MODEL:
            raise RuntimeError('Baseline backend does not match the requested model and GPU')
        command[command.index('--port') + 1] = PORT
        save(out / 'launch.json', {'command': command, 'physical_gpu': 6, 'cuda_runtime_ordinal': 0,
                                  'pre_recovery_successes': current['official_success_sum'], 'gpu_policy': gpu})
        preserved = [MODEL_DIR / 'androidcontrol']
        preserved += [WORLD / row['task_template'] for row in current['rows'] if row['task_template'] != TASK]
        preserved += [WORLD / 'official-checkpoints' / row['task_template']
                      for row in current['rows'] if row['task_template'] != TASK]
        baseline = inventory(preserved)
        save(out / 'preserved-sha256.json', baseline)
        children = []
        try:
            def start(args, log):
                with (out / log).open('ab') as stream:
                    process = subprocess.Popen(args, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=stream,
                                               stderr=subprocess.STDOUT)
                children.append(process)
                return process

            server = start(command, 'cuda-server.log')
            for _ in range(180):
                if server.poll() is not None:
                    raise RuntimeError('Temporary CUDA server exited')
                try:
                    if http(URL + '/health').get('status') == 'ok':
                        break
                except (OSError, ValueError):
                    pass
                time.sleep(1)
            else:
                raise RuntimeError('Temporary CUDA server not ready')
            adapter = start([sys.executable, '-u', str(SCRIPT), 'serve'], 'adapter.log')
            for _ in range(60):
                if adapter.poll() is not None:
                    raise RuntimeError('Temporary adapter exited')
                if SOCKET.is_socket():
                    break
                time.sleep(1)
            else:
                raise RuntimeError('Temporary adapter not ready')
            worker_command = [
                sys.executable, 'scripts/gui-benchmarks.py', 'exec', '--',
                'python', '-u', 'benchmarks/retry_osmand_marker.py', 'worker', '--output', str(out),
            ]
            env = {**os.environ, 'CAUSALITY_WORLD_SLOT': SLOT}
            with (out / 'world.log').open('ab') as stream:
                subprocess.run(worker_command, cwd=ROOT, env=env, check=True, stdout=stream,
                               stderr=subprocess.STDOUT)
        finally:
            for process in reversed(children):
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=25)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
        changed = [name for name, sha in baseline.items()
                   if not (MODEL_DIR / name).is_file() or digest(MODEL_DIR / name) != sha]
        save(out / 'preservation.json', {'unchanged_files': len(baseline) - len(changed), 'changed_files': changed})
        if changed:
            raise RuntimeError('A pre-existing result file changed during the retry')
        save(AUDIT / 'latest.json', {'attempt': str(out), **read(out / 'outcome.json')})
        print(json.dumps(read(AUDIT / 'latest.json'), ensure_ascii=False), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('run', 'serve', 'worker'))
    parser.add_argument('--output', type=pathlib.Path)
    args = parser.parse_args()
    if args.command == 'run':
        run()
    elif args.command == 'serve':
        serve()
    else:
        if args.output is None:
            parser.error('worker needs --output')
        worker(args.output)
