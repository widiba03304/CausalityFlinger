"""Replay only the audited AndroidWorld zeroes with no model inference."""

import argparse
import contextlib
import copy
import fcntl
import hashlib
import json
import os
import pathlib
import pickle
import shutil
import socket
import subprocess
import sys
import time

from retry_osmand_marker import BASE, CONFIG, ROOT, digest, ensure_marker_db, read
from gpu_policy import apply_gpu_policy

apply_gpu_policy()

from world_parallel import save

SCRIPT = pathlib.Path(__file__).resolve()
OUT = BASE / 'accessibility-zero-recovery'
RUNTIME = BASE.parent / 'cf-wr-1024'
SOCKET = RUNTIME / 'world.sock'
PORT = '18618'
URL = 'http://127.0.0.1:' + PORT
SLOT = '3'
GEMMA = 'gemma-4-e2b-vision'
ADB = '/opt/android-sdk/platform-tools/adb'


def audit_targets():
    audit = BASE / 'result-integrity-audit'
    reconnect = read(audit / 'world-reconnect-evidence.json')
    targets = {}
    for model, details in read(audit / 'world-completed.json').items():
        for task, row in details['zero_without_model_reply'].items():
            if not reconnect.get(f'{model}/{task}') or row['errors'] != {'NO_FRESH_ACCESSIBILITY_EMISSION': row['steps']}:
                raise RuntimeError('Unexpected audit evidence')
            targets.setdefault(model, []).append(task)
    if sum(map(len, targets.values())) != 10:
        raise RuntimeError('Expected exactly ten audited episodes')
    return {model: targets[model] for model in sorted(
        targets, key=lambda name: (name == GEMMA, not name.startswith('qwen3.5-4b-'), name))}


def check_pending(world, task):
    data = read(world / task / 'official-metadata.json')
    rows = [read(path) for path in (world / task).glob('[0-9][0-9][0-9].json')]
    if (data['task_template'] != task or data['is_successful'] != 0 or data.get('exception_info')
            or not rows or len(rows) != data['episode_length']
            or any('reply' in row or row.get('error') != 'NO_FRESH_ACCESSIBILITY_EMISSION' for row in rows)):
        raise RuntimeError(f'Refusing to overwrite a result outside the audited scope: {task}')


def snapshot(model, excluded):
    manifest = OUT / model / 'preserved-sha256.json'
    if manifest.exists():
        return read(manifest)
    folder = BASE / model
    world = folder / 'androidworld'
    paths = list((folder / 'androidcontrol').glob('*/*/[0-9][0-9][0-9].json'))
    for f in world.glob('*/official-metadata.json'):
        if f.parent.name not in excluded:
            paths.extend(path for path in f.parent.rglob('*') if path.is_file())
            paths.extend((world / 'official-checkpoints' / f.parent.name).glob('*.pkl.gz'))
    files = {str(p.relative_to(BASE)): digest(p) for p in paths}
    print('PRESERVATION_BASELINE', model, len(files), flush=True)
    save(manifest, files)
    return files


def verify_preserved(model, files):
    changed = [p for p, sha in files.items() if not (BASE / p).is_file() or digest(BASE / p) != sha]
    save(OUT / model / 'preservation.json', {'unchanged_files': len(files) - len(changed), 'changed_files': changed})
    if changed:
        raise RuntimeError(f'Result preservation failed for {model}')


def run_episode(model, task_name, out):
    import matrix_client
    from absl import flags, logging
    from android_world import checkpointer, registry, suite_utils
    from android_world.agents import base_agent
    from android_world.env import env_launcher
    from androidworld_runtime import FreshObserver, app_catalog
    from recover_world_transport import ensure_reference_network
    from run_world_full import NativeActor
    from run_world_reference import aggregate, clean

    if task_name not in audit_targets().get(model, ()) or os.environ.get('CAUSALITY_WORLD_SLOT') != SLOT:
        raise RuntimeError('Unexpected task or emulator for this targeted repair')
    world = BASE / model / 'androidworld'
    with (ROOT / f'benchmarks/runtime/full-world-slot-{SLOT}.lock').open('a') as device_lock:
        fcntl.flock(device_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check_pending(world, task_name)
        manifest = read(BASE / 'common/androidworld-selection.json')
        blob = (BASE / 'common/androidworld-params.pkl').read_bytes()
        if hashlib.sha256(blob).hexdigest() != manifest['native_params_sha256']:
            raise RuntimeError('Fixed official parameters changed')
        params = pickle.loads(blob)
        if model != GEMMA:
            matrix_client.socket_path = lambda model_id: SOCKET
        if not flags.FLAGS.is_parsed():
            flags.FLAGS(['world_accessibility_retry'])
        logging.set_verbosity(logging.WARNING)
        ensure_reference_network()
        env = env_launcher.load_and_setup_env(adb_path=ADB, emulator_setup=False)
        try:
            tasks = registry.TaskRegistry().get_registry(registry.TaskRegistry.ANDROID_WORLD_FAMILY)
            task = tasks[task_name](copy.deepcopy(params[task_name]))
            task.set_device_time(env)
            if task_name == 'OsmAndMarker':
                ensure_marker_db()
                restore = task._initialize_apps

                def initialize_marker_apps(environment):
                    restore(environment)
                    if ensure_marker_db():
                        print('OSMAND_NATIVE_MARKER_DB_READY', flush=True)

                task._initialize_apps = initialize_marker_apps
            actor = NativeActor(env, model, out / 'episode', app_catalog(env))
            calls = []
            requires_wifi_off = task_name in ('SystemWifiTurnOn', 'SystemWifiTurnOffVerify', 'TurnOnWifiAndOpenApp')

            def wifi_status():
                return subprocess.check_output(
                    [ADB, '-s', 'emulator-5554', 'shell', 'settings', 'get', 'global', 'wifi_on'],
                    text=True, timeout=6,
                ).strip()

            class Agent(base_agent.EnvironmentInteractingAgent):
                def reset(self, go_home=False):
                    if requires_wifi_off and wifi_status() != '0':
                        raise RuntimeError('Official Wi-Fi precondition was not met')
                    super().reset(go_home=go_home)
                    if requires_wifi_off and wifi_status() != '0':
                        raise RuntimeError('Accessibility reconnect changed the Wi-Fi task precondition')
                    self.rebind_observer()

                def rebind_observer(self):
                    observer = FreshObserver(env)
                    if observer.servicer is not actor.observer.servicer:
                        observer.sequence = actor.observer.sequence
                        observer.last_action_end = actor.observer.last_action_end
                        actor.observer = observer
                        print('A11Y_SERVICER_REBOUND', flush=True)

                def step(self, goal):
                    self.rebind_observer()
                    done, row = actor.step(goal)
                    reply = row.get('reply', {})
                    if reply.get('error') == 'litert_lm_conversation_send_message failed':
                        raise matrix_client.BackendUnavailable(reply['error'])
                    if reply.get('image_input', {}).get('count') == 1 and 'raw_response' in reply:
                        calls.append(actor.count)
                    return base_agent.AgentInteractionResult(done=done, data={'control_status': row['control_status']})

            suite = suite_utils.Suite({task_name: [task]})
            suite.suite_family = registry.TaskRegistry.ANDROID_WORLD_FAMILY
            checkpoint = checkpointer.IncrementalCheckpointer(str(out / 'checkpoint'))
            rows = suite_utils.run(suite, Agent(env, model, transition_pause=None), checkpointer=checkpoint,
                                   process_episodes_fn=lambda *args, **kwargs: None)
            if len(rows) != 1 or rows[0].get('exception_info') or not calls:
                save(out / 'unscored.json', {'reason': 'Evaluator exception or no image-backed model output',
                                            'metadata': clean(rows), 'model_calls': len(calls)})
                raise RuntimeError('Retry did not produce a valid model-backed score')
            metadata = {**clean(rows[0]), 'emulator_slot': int(SLOT)}
            save(out / 'episode/official-metadata.json', metadata)
            save(out / 'episode/result.json', {
                'task': task_name, 'status': 'completed', 'official_agent_success': metadata['is_successful'],
                'steps': metadata['episode_length'], 'emulator_slot': int(SLOT),
                'official_metadata_file': 'official-metadata.json',
            })
        finally:
            env.close()
        with (world / 'task-locks' / f'{task_name}.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            check_pending(world, task_name)
            previous = out / 'original'
            previous.mkdir()
            shutil.copyfile(world / 'summary.json', previous / 'summary.json')
            (world / task_name).rename(previous / 'episode')
            (world / 'official-checkpoints' / task_name).rename(previous / 'checkpoint')
            (out / 'episode').rename(world / task_name)
            (out / 'checkpoint').rename(world / 'official-checkpoints' / task_name)
            aggregate(world, list(params))
            summary = read(world / 'summary.json')
            result = {
                'model': model, 'task': task_name, 'model_calls_with_image': len(calls),
                'official_agent_success': metadata['is_successful'], 'steps': metadata['episode_length'],
                'world_valid': summary['valid_official_trials'], 'world_errors': summary['evaluator_errors'],
                'world_success_sum': summary['official_success_sum'], 'world_success_rate': summary['official_success_rate'],
                'archive': str(previous),
            }
            save(out / 'outcome.json', result)
            save(OUT / model / f'{task_name}.json', result)
            print('RETRY_SCORED', json.dumps(result), flush=True)


def serve(model):
    import serve_matrix

    serve_matrix.ROOT = RUNTIME
    serve_matrix.socket_path = lambda model_id: SOCKET
    sys.argv = [str(SCRIPT), '--model-id', model, '--http-url', URL]
    serve_matrix.main()


@contextlib.contextmanager
def backend(model):
    from serve_matrix import http

    if model == GEMMA:
        # Reuse the active, pinned GPU 7 engine without restarting it.
        import matrix_client
        with socket.socket(socket.AF_UNIX) as probe:
            probe.settimeout(5)
            probe.connect(str(matrix_client.socket_path(GEMMA)))
        yield
        return
    launch = read(BASE / model / 'cuda-launch.json')
    command = launch['command'].copy()
    if (launch['physical_gpu'] != 6 or launch['cuda_runtime_ordinal'] != 0
            or command[command.index('--alias') + 1] != model):
        raise RuntimeError('Reference backend differs from the requested model')
    command[command.index('--port') + 1] = PORT
    folder = OUT / model
    children = []
    save(folder / 'launch.json', {'command': command, 'physical_gpu': 6, 'cuda_runtime_ordinal': 0})
    try:
        def spawn(args, logfile):
            with (folder / logfile).open('ab') as stream:
                proc = subprocess.Popen(args, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT)
            children.append(proc)
            return proc

        server = spawn(command, 'cuda-server.log')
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
        if SOCKET.exists():
            with socket.socket(socket.AF_UNIX) as probe:
                try:
                    probe.connect(str(SOCKET))
                except ConnectionRefusedError:
                    SOCKET.unlink()
                else:
                    raise RuntimeError('An adapter already owns the retry socket')
        adapter = spawn([sys.executable, '-u', str(SCRIPT), 'serve', '--model', model], 'adapter.log')
        for _ in range(90):
            if adapter.poll() is not None:
                raise RuntimeError('Temporary inference adapter exited')
            if SOCKET.is_socket():
                break
            time.sleep(1)
        else:
            raise RuntimeError('Temporary inference adapter not ready')
        yield
    finally:
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=25)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


def report(targets):
    results = []
    lines = ['# AndroidWorld 접근성 재평가', '', '| 모델 | 태스크 | 상태 | 스크린샷 모델 호출 | 결과 |', '| --- | --- | --- | ---: | ---: |']
    for model, tasks in targets.items():
        for task in tasks:
            path = OUT / model / f'{task}.json'
            row = read(path) if path.exists() else {'model': model, 'task': task}
            stage = row.get('stage', 'scored' if 'official_agent_success' in row else 'queued')
            lines.append(f"| {model} | {task} | {stage} | {row.get('model_calls_with_image', '—')} | {row.get('official_agent_success', '—')} |")
            results.append({**row, 'stage': stage})
    save(OUT / 'report.json', {'total': 10, 'scored': sum(row['stage'] == 'scored' for row in results), 'results': results})
    temp = OUT / 'report.md.part'
    temp.write_text('\n'.join(lines) + '\n')
    temp.replace(OUT / 'report.md')


def run():
    os.environ['CAUSALITY_GPU_DEVICES'] = '6'
    apply_gpu_policy()
    OUT.mkdir(exist_ok=True)
    with (OUT / 'retry.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        targets = audit_targets()
        report(targets)
        frozen = read(BASE / 'frozen-sources.json')
        if any(digest(ROOT / name) != sha for name, sha in frozen.items()):
            raise RuntimeError('Frozen reference input changed')
        config = copy.deepcopy(CONFIG)
        config['storage'] = str(BASE.parent / 'world-accessibility-retry-inference')
        pathlib.Path(config['storage']).mkdir(exist_ok=True)
        save(RUNTIME / 'config/gui-benchmark-matrix.json', config)
        for name in ('serve_matrix.py', 'matrix_policy.py', 'matrix_images.py'):
            dst = RUNTIME / 'benchmarks' / name
            dst.parent.mkdir(exist_ok=True)
            if not dst.exists():
                dst.symlink_to(ROOT / 'benchmarks' / name)
        failures = []
        for model, tasks in targets.items():
            folder = OUT / model
            pending = [task for task in tasks if 'official_agent_success' not in (
                read(folder / f'{task}.json') if (folder / f'{task}.json').exists() else {})]
            if not pending:
                continue
            preserved = snapshot(model, tasks)
            try:
                with backend(model):
                    for task in pending:
                        path = folder / f'{task}.json'
                        for index in range(2):
                            out = folder / task / str(time.time_ns())
                            out.mkdir(parents=True)
                            save(path, {'model': model, 'task': task, 'stage': 'running', 'attempt': str(out)})
                            report(targets)
                            command = [
                                sys.executable, 'scripts/gui-benchmarks.py', 'exec', '--', 'python', '-u',
                                'benchmarks/retry_world_accessibility.py', 'worker', '--model', model,
                                '--task', task, '--output', str(out),
                            ]
                            with (out / 'world.log').open('ab') as stream:
                                proc = subprocess.run(command, cwd=ROOT, env={**os.environ, 'CAUSALITY_WORLD_SLOT': SLOT},
                                                      stdout=stream, stderr=subprocess.STDOUT)
                            if proc.returncode == 0:
                                break
                            if index == 1:
                                save(path, {'model': model, 'task': task, 'stage': 'retry_error', 'attempt': str(out)})
                                failures.append((model, task))
                        report(targets)
            except (OSError, RuntimeError) as exc:
                print('RETRY_BACKEND_FAILED', model, repr(exc), flush=True)
                failures.extend((model, task) for task in pending)
                for task in pending:
                    path = folder / f'{task}.json'
                    if not path.exists():
                        save(path, {'model': model, 'task': task, 'stage': 'retry_error', 'error': str(exc)})
            verify_preserved(model, preserved)
            report(targets)
        if failures:
            raise RuntimeError(f'Targeted repairs still incomplete: {failures}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('run', 'serve', 'worker'))
    parser.add_argument('--model')
    parser.add_argument('--task')
    parser.add_argument('--output', type=pathlib.Path)
    args = parser.parse_args()
    if args.command == 'run':
        run()
    elif args.command == 'serve':
        serve(args.model)
    else:
        run_episode(args.model, args.task, args.output)
